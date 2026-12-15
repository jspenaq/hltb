"""Export a Steam library CSV enriched with HowLongToBeat data.

Consumer script kept outside the `hltb` package. It searches each game by name
(normalizing trademark symbols and falling back to Steam's English title),
optionally fetches the HLTB game page for distribution stats and metadata, and
writes a flat CSV plus a JSONL file with full model dumps (including raw_json).

Usage:
    uv run python scripts/export_steam_library.py --csv library.csv \
        --out-csv hltb_library.csv --out-jsonl hltb_library.jsonl --detail
"""

import argparse
import csv
import json
import re
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol, cast

from hltb.client import HLTBClient
from hltb.exceptions import GameNotFoundError, HLTBError
from hltb.models import HowLongToBeatEntry

TRADEMARK_RE = re.compile(r"[\u00a9\u00ae\u2122]")
WHITESPACE_RE = re.compile(r"\s+")

PLAYTIME_CATEGORIES = ("main_story", "main_extra", "completionist", "all_styles")
PLAYTIME_STAT_COLUMNS = (
    "hours",
    "submissions",
    "average_hours",
    "median_hours",
    "rushed_hours",
    "leisure_hours",
)
BASE_COLUMNS = (
    "appid",
    "csv_name",
    "query",
    "hltb_id",
    "hltb_name",
    "similarity",
    "match_status",
    "source",
    "fetched_at",
    "review_score",
    "review_count",
    "playing",
    "backlog",
    "replay",
    "retired",
    "beat",
    "developer",
    "publisher",
    "genre",
    "release_world",
    "steam_appid",
)
CSV_COLUMNS = (
    *BASE_COLUMNS,
    *(f"{category}_{column}" for category in PLAYTIME_CATEGORIES for column in PLAYTIME_STAT_COLUMNS),
)


@dataclass(frozen=True)
class SteamGame:
    appid: str
    name: str
    acquired: str = ""
    store_url: str = ""


class SearchClient(Protocol):
    def search(self, game_name: str) -> list[HowLongToBeatEntry]: ...

    def search_by_id(self, game_id: int) -> HowLongToBeatEntry: ...


def normalize_title(name: str) -> str:
    """Strip trademark symbols and collapse whitespace for HLTB queries."""
    cleaned = TRADEMARK_RE.sub(" ", name)
    return WHITESPACE_RE.sub(" ", cleaned).strip()


def read_steam_library(path: Path) -> list[SteamGame]:
    """Read a semicolon-delimited Steam library CSV (appid;name;acquired;store_url)."""
    games: list[SteamGame] = []
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter=";"):
            appid = (row.get("appid") or "").strip()
            name = (row.get("name") or "").strip()
            if not appid or not name:
                continue
            games.append(
                SteamGame(
                    appid=appid,
                    name=name,
                    acquired=(row.get("acquired") or "").strip(),
                    store_url=(row.get("store_url") or "").strip(),
                ),
            )
    return games


def fetch_steam_english_name(appid: str, timeout: float = 15.0) -> str | None:
    """Look up the English store title via Steam's public appdetails endpoint."""
    if not appid.isdigit():
        return None
    url = f"https://store.steampowered.com/api/appdetails?appids={appid}&l=english"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError):
        return None
    app_data = payload.get(appid) if isinstance(payload, dict) else None
    if not isinstance(app_data, dict) or not app_data.get("success"):
        return None
    data = app_data.get("data")
    name = data.get("name") if isinstance(data, dict) else None
    return name if isinstance(name, str) and name else None


def classify_match(
    appid: str,
    candidate: HowLongToBeatEntry | None,
    detail_entry: HowLongToBeatEntry | None,
) -> str:
    """Classify a match as no_match, unverified, mismatch or match."""
    if candidate is None:
        return "no_match"
    if detail_entry is None:
        return "unverified"
    steam_appid = detail_entry.detail.steam_appid if detail_entry.detail else None
    if steam_appid is None:
        return "unverified"
    return "match" if str(steam_appid) == appid else "mismatch"


def _search_first(client: SearchClient, query: str) -> HowLongToBeatEntry | None:
    results = client.search(query)
    return results[0] if results else None


def enrich_one(
    client: SearchClient,
    game: SteamGame,
    *,
    fetch_detail: bool = False,
    lookup_steam_name: Callable[[str], str | None] | None = None,
) -> dict[str, object]:
    """Resolve one Steam game against HLTB and return a JSONL-ready record."""
    queries: list[str] = []
    candidate: HowLongToBeatEntry | None = None

    primary = normalize_title(game.name)
    if primary:
        queries.append(primary)
        candidate = _search_first(client, primary)

    if candidate is None and lookup_steam_name is not None:
        english = lookup_steam_name(game.appid)
        if english:
            fallback = normalize_title(english)
            if fallback and fallback not in queries:
                queries.append(fallback)
                candidate = _search_first(client, fallback)

    detail_entry: HowLongToBeatEntry | None = None
    if candidate is not None and fetch_detail:
        try:
            detail_entry = client.search_by_id(candidate.game_id)
        except GameNotFoundError as exc:
            print(f"  detail not found for {candidate.game_id}: {exc}")

    chosen = detail_entry or candidate
    return {
        "appid": game.appid,
        "name": game.name,
        "queries": queries,
        "match_status": classify_match(game.appid, candidate, detail_entry),
        "source": "detail" if detail_entry is not None else ("search" if candidate is not None else "none"),
        "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "entry": chosen.model_dump() if chosen is not None else None,
    }


def _mapping(value: object) -> dict[str, object]:
    return cast("dict[str, object]", value) if isinstance(value, dict) else {}


def build_flat_row(record: dict[str, object]) -> dict[str, object]:
    """Flatten a JSONL record and its nested entry dump into CSV columns."""
    entry = _mapping(record.get("entry"))
    playtime = _mapping(entry.get("playtime"))
    community = _mapping(entry.get("community"))
    detail = _mapping(entry.get("detail"))
    queries = record.get("queries")
    query = queries[-1] if isinstance(queries, list) and queries else ""

    row: dict[str, object] = {
        "appid": record.get("appid"),
        "csv_name": record.get("name"),
        "query": query,
        "hltb_id": entry.get("game_id"),
        "hltb_name": entry.get("game_name"),
        "similarity": entry.get("similarity"),
        "match_status": record.get("match_status"),
        "source": record.get("source"),
        "fetched_at": record.get("fetched_at"),
        "review_score": entry.get("review_score"),
        "review_count": community.get("review_count"),
        "playing": community.get("playing"),
        "backlog": community.get("backlog"),
        "replay": community.get("replay"),
        "retired": community.get("retired"),
        "beat": community.get("beat"),
        "developer": detail.get("developer"),
        "publisher": detail.get("publisher"),
        "genre": detail.get("genre"),
        "release_world": entry.get("release_world"),
        "steam_appid": detail.get("steam_appid"),
    }
    for category in PLAYTIME_CATEGORIES:
        stat = _mapping(playtime.get(category))
        for column in PLAYTIME_STAT_COLUMNS:
            row[f"{category}_{column}"] = stat.get(column)
    return row


def load_jsonl_records(path: Path) -> dict[str, dict[str, object]]:
    """Load previously exported JSONL records keyed by appid (skips malformed lines)."""
    records: dict[str, dict[str, object]] = {}
    if not path.exists():
        return records
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(record, dict):
            continue
        appid = record.get("appid")
        if isinstance(appid, str) and appid:
            records[appid] = cast("dict[str, object]", record)
    return records


def write_flat_csv(path: Path, records: list[dict[str, object]]) -> None:
    """Write the flattened catalog CSV with stable column order."""
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(CSV_COLUMNS), extrasaction="ignore")
        writer.writeheader()
        for record in records:
            row = build_flat_row(record)
            writer.writerow({key: ("" if value is None else value) for key, value in row.items()})


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Export a Steam library CSV enriched with HLTB data.")
    parser.add_argument("--csv", type=Path, required=True, help="Steam library CSV (semicolon-delimited)")
    parser.add_argument("--out-csv", type=Path, default=Path("hltb_library.csv"), help="Flat output CSV")
    parser.add_argument("--out-jsonl", type=Path, default=Path("hltb_library.jsonl"), help="Full model JSONL")
    parser.add_argument("--detail", action="store_true", help="Fetch each matched game page (distribution + metadata)")
    parser.add_argument("--delay", type=float, default=0.5, help="Seconds to sleep between games")
    parser.add_argument("--limit", type=int, default=None, help="Process only the first N games")
    parser.add_argument("--resume", action="store_true", help="Reuse records already present in --out-jsonl")
    parser.add_argument("--no-steam-lookup", action="store_true", help="Skip Steam English-name fallback")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    games = read_steam_library(args.csv)
    if args.limit is not None:
        games = games[: args.limit]

    records = load_jsonl_records(args.out_jsonl) if args.resume else {}
    client = HLTBClient()
    lookup = None if args.no_steam_lookup else fetch_steam_english_name
    mode = "a" if args.resume else "w"

    try:
        with args.out_jsonl.open(mode, encoding="utf-8") as jsonl_handle:
            for index, game in enumerate(games, start=1):
                if game.appid in records:
                    continue
                record = enrich_one(client, game, fetch_detail=args.detail, lookup_steam_name=lookup)
                records[game.appid] = record
                jsonl_handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                jsonl_handle.flush()
                print(f"[{index}/{len(games)}] {game.appid} {game.name} -> {record['match_status']}")
                if args.delay > 0 and index < len(games):
                    time.sleep(args.delay)
    except HLTBError as exc:
        print(f"HLTB error, partial progress kept in {args.out_jsonl}: {exc}")
        return 1

    ordered = [records[game.appid] for game in games if game.appid in records]
    write_flat_csv(args.out_csv, ordered)
    print(f"wrote {args.out_csv} ({len(ordered)} rows) and {args.out_jsonl}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
