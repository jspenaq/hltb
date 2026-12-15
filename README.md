# hltb

Unofficial Python client for [HowLongToBeat](https://howlongtobeat.com/) (HLTB) with synchronous and
asynchronous APIs.

> **Experimental.** HLTB has no public API and its web contract changes without notice. The client
> implements the flow verified in 2026-12: `GET /api/search/site/init?t=<ms>` for a short-lived token,
> then `POST /api/search/site` with `x-auth-token`. It uses `rnet` for TLS impersonation because the
> site serves a JavaScript client challenge to plain `requests`/`httpx` clients.

## Requirements

- Python ≥ 3.12
- [`uv`](https://docs.astral.sh/uv/)

## Setup

```bash
uv sync
```

Run code from the repository through `uv run` (or use the project virtualenv directly).

## Quickstart

Sync:

```python
from hltb.client import HLTBClient

with HLTBClient() as client:
    results = client.search("Citizen Sleeper")
    best = results[0]
    print(best.game_id, best.game_name, best.main_story, best.main_extra)
    # 94117 Citizen Sleeper 6.92 10.48

    detail = client.search_by_id(best.game_id)
    print(detail.profile_dev, detail.release_world)
    print(detail.playtime.main_story.median_hours, detail.playtime.main_story.submissions)
    print(detail.detail.steam_appid, detail.community.review_count)
```

Async:

```python
import asyncio

from hltb.client import HLTBClient


async def main() -> None:
    async with HLTBClient() as client:
        results = await client.search_async("Celeste")
        print(results[0].game_name, results[0].main_story)


asyncio.run(main())
```

## Data model

`HowLongToBeatEntry` (pydantic v2) keeps the original flat headline fields and adds optional nested
blocks:

- **Identity**: `game_id`, `game_name`, `game_alias`, `game_type`, `game_image`, `review_score`,
  `profile_dev`, `profile_platforms`, `release_world`.
- **Headline playtime (hours)**: `main_story` (`comp_main`), `main_extra` (`comp_plus`),
  `completionist` (`comp_100`), `all_styles` (`comp_all`), `coop_time`, `multiplayer_time`; flags
  `has_sp_data`, `has_co_data`, `has_mp_data`.
- **`playtime`** (`PlaytimeStats`): one `PlaytimeStat` per category (`main_story`, `main_extra`,
  `completionist`, `all_styles`) with `hours` (HLTB headline `comp_*`), `submissions` (polled count
  `comp_*_count`) and `average_hours`, `median_hours`, `rushed_hours`, `leisure_hours`. Distribution
  fields are only available from game pages (`None` from search; zero/missing values become `None`).
- **`detail`** (`GameDetail`, game pages only; `None` on search results): `developer`, `publisher`,
  `genre`, `summary`, `steam_appid`, `release_na`, `release_eu`, `release_jp`, `rating_esrb`,
  `rating_pegi`, `rating_cero`.
- **`community`** (`CommunityStats`): `playing`, `backlog`, `replay`, `retired`, `beat`, `custom`,
  `discussion`, `review_count`, `total`. Search results fill `playing`, `backlog`, `retired`, `beat`
  and `review_count`; the rest come from game pages. `total` is raw `count_total` and is **not** the
  sum of the status counts.
- **Auxiliary**: `similarity` (title match against the search term, `0.0` without context),
  `raw_json` (original payload), and computed `game_image_url` / `game_web_link`.

Notes from live probing:

- `comp_*` (headline) is not the same statistic as `average_hours` or `median_hours`.
- `rushed_hours` / `leisure_hours` mirror HLTB's `_l` / `_h` labels, not statistical bounds.
- `community.review_count` (`count_review`) differs from `userReviews.review_count` and the review
  histogram bucket sum.

Condensed example (`entry.model_dump()` for Citizen Sleeper, `raw_json` omitted):

```json
{
  "game_id": 94117,
  "game_name": "Citizen Sleeper",
  "main_story": 6.92,
  "main_extra": 10.48,
  "completionist": 13.63,
  "all_styles": 10.31,
  "similarity": 1.0,
  "playtime": {
    "main_story": {
      "hours": 6.92,
      "submissions": 299,
      "average_hours": 6.94,
      "median_hours": 6.9,
      "rushed_hours": 4.9,
      "leisure_hours": 9.96
    }
  },
  "detail": {
    "developer": "Jump Over The Age",
    "publisher": "Fellow Traveller",
    "genre": "Adventure",
    "steam_appid": 1578650
  },
  "community": {
    "playing": 49,
    "backlog": 5598,
    "replay": 23,
    "retired": 172,
    "beat": 1963,
    "review_count": 841
  }
}
```

## Export a Steam library

`scripts/export_steam_library.py` is a consumer script (not part of the library API):

```bash
uv run python scripts/export_steam_library.py \
  --csv ~/Downloads/steam_library_2026-12-15.csv \
  --out-csv hltb_library.csv \
  --out-jsonl hltb_library.jsonl \
  --detail --delay 0.5
```

- Reads a `;`-delimited Steam CSV (`appid;name;acquired;store_url`).
- Normalizes `™`/`®`/`©` and falls back to Steam's English store title when a search returns nothing
  (e.g. localized or trademarked names).
- Classifies each row as `match` (`profile_steam == appid`), `unverified` (search candidate only or
  no Steam link), `mismatch` or `no_match`.
- Writes a flat 45-column CSV (identity, per-category playtime stats, community and detail columns)
  plus a JSONL file with the full `model_dump()` including `raw_json`.
- Flags: `--detail`, `--delay` (seconds between games), `--limit N`, `--resume` (reuse existing
  JSONL), `--no-steam-lookup`. Keep the delay modest; use `--resume` after a `429`.

## Errors

All exceptions inherit from `HLTBError` (`hltb.exceptions`):

- `GameNotFoundError` — `search_by_id` received HTTP 404.
- `APIScrapingError` — token init response could not be parsed or contained no token.
- HTTP `403` during search triggers a token refresh and one retry; HTTP `429` raises `HLTBError`
  (wait before retrying).

## Development

```bash
uv run ruff check .
uv run ruff format .
uv run pyrefly check src tests scripts
uv run pytest
uv run coverage run -m pytest && uv run coverage report
```

Tests use mocked HTTP clients and make no network calls. `src/hltb/pruebas.py` and
`src/hltb/pruebas_req.py` are scratch probes, not production API.

## Limitations

- Unofficial and unaffiliated with HowLongToBeat; the site contract may break the client at any time.
- Search tokens are short-lived and bound to client IP and User-Agent.
- `rnet` is required for TLS impersonation to pass HLTB's client challenge.
- Package is unpublished and the API is early-stage; expect changes.

## License

MIT — see [LICENSE](LICENSE).
