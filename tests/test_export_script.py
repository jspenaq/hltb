import csv
import importlib.util
from pathlib import Path
from types import ModuleType

from hltb.models import HowLongToBeatEntry

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "export_steam_library.py"


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("export_steam_library", SCRIPT_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


export = load_script()


def make_entry(**overrides: object) -> HowLongToBeatEntry:
    record: dict[str, object] = {
        "game_id": 94117,
        "game_name": "Citizen Sleeper",
        "game_alias": "",
        "game_type": "game",
        "game_image": "94117_Citizen_Sleeper.jpg",
        "review_score": 82,
        "profile_platform": "PC",
        "release_world": 2022,
        "comp_main": 24916,
        "comp_main_count": 299,
        "comp_main_avg": 24992,
        "comp_main_med": 24840,
        "comp_main_l": 17648,
        "comp_main_h": 35858,
        "comp_plus": 37735,
        "comp_plus_count": 676,
        "comp_100": 49063,
        "comp_100_count": 238,
        "comp_all": 37114,
        "comp_all_count": 1213,
        "comp_lvl_sp": 1,
        "comp_lvl_co": 0,
        "comp_lvl_mp": 0,
        "count_playing": 49,
        "count_backlog": 5598,
        "count_retired": 172,
        "count_comp": 1963,
        "count_review": 841,
    }
    record.update(overrides)
    return HowLongToBeatEntry.model_validate(record)


def page_entry(**overrides: object) -> HowLongToBeatEntry:
    fields: dict[str, object] = {
        "profile_dev": "Jump Over The Age",
        "profile_pub": "Fellow Traveller",
        "profile_genre": "Adventure",
        "profile_summary": "Roleplaying in the ruins of interplanetary capitalism.",
        "profile_steam": 1578650,
        "release_na": "2022-05-05",
        "release_eu": "2022-05-05",
        "release_jp": "2022-05-05",
        "count_replay": 23,
        "count_custom": 0,
        "count_discussion": 1,
        "count_total": 9444,
    }
    fields.update(overrides)
    return make_entry(**fields)


class FakeClient:
    def __init__(
        self,
        search_map: dict[str, list[HowLongToBeatEntry]],
        detail_map: dict[int, HowLongToBeatEntry] | None = None,
    ) -> None:
        self.search_map = search_map
        self.detail_map = detail_map or {}
        self.searches: list[str] = []
        self.details: list[int] = []

    def search(self, game_name: str) -> list[HowLongToBeatEntry]:
        self.searches.append(game_name)
        return self.search_map.get(game_name, [])

    def search_by_id(self, game_id: int) -> HowLongToBeatEntry:
        self.details.append(game_id)
        return self.detail_map[game_id]


def test_normalize_title_strips_trademark_and_collapses_whitespace():
    assert export.normalize_title("Crash Bandicoot™ N. Sane Trilogy") == "Crash Bandicoot N. Sane Trilogy"
    assert export.normalize_title("Darkest Dungeon®") == "Darkest Dungeon"
    assert export.normalize_title("  A   B\tC  ") == "A B C"


def test_read_steam_library(tmp_path: Path):
    csv_path = tmp_path / "library.csv"
    csv_path.write_text(
        "appid;name;acquired;store_url\n1578650;Citizen Sleeper;2024-12-09;https://store.steampowered.com/app/1578650\n;broken;;\n",
        encoding="utf-8",
    )

    games = export.read_steam_library(csv_path)

    assert len(games) == 1
    assert games[0].appid == "1578650"
    assert games[0].name == "Citizen Sleeper"
    assert games[0].acquired == "2024-12-09"


def test_classify_match_states():
    candidate = make_entry()

    assert export.classify_match("1578650", None, None) == "no_match"
    assert export.classify_match("1578650", candidate, None) == "unverified"
    assert export.classify_match("1578650", candidate, page_entry()) == "match"
    assert export.classify_match("1578650", candidate, page_entry(profile_steam=999)) == "mismatch"
    assert export.classify_match("1578650", candidate, make_entry(profile_dev="Developer")) == "unverified"


def test_build_flat_row_flattens_entry_and_nested_blocks():
    record = {
        "appid": "1578650",
        "name": "Citizen Sleeper",
        "queries": ["Citizen Sleeper"],
        "match_status": "match",
        "source": "detail",
        "fetched_at": "2026-12-15T00:00:00+00:00",
        "entry": page_entry().model_dump(),
    }

    row = export.build_flat_row(record)

    assert list(row.keys()) == list(export.CSV_COLUMNS)
    assert row["hltb_id"] == 94117
    assert row["hltb_name"] == "Citizen Sleeper"
    assert row["query"] == "Citizen Sleeper"
    assert row["main_story_hours"] == 6.92
    assert row["main_story_submissions"] == 299
    assert row["main_story_median_hours"] == 6.9
    assert row["main_story_rushed_hours"] == 4.9
    assert row["main_story_leisure_hours"] == 9.96
    assert row["all_styles_submissions"] == 1213
    assert row["review_score"] == 82
    assert row["review_count"] == 841
    assert row["playing"] == 49
    assert row["replay"] == 23
    assert row["developer"] == "Jump Over The Age"
    assert row["publisher"] == "Fellow Traveller"
    assert row["genre"] == "Adventure"
    assert row["steam_appid"] == 1578650


def test_build_flat_row_handles_missing_entry():
    row = export.build_flat_row(
        {
            "appid": "1",
            "name": "Unknown",
            "queries": [],
            "match_status": "no_match",
            "source": "none",
            "fetched_at": "2026-12-15T00:00:00+00:00",
            "entry": None,
        },
    )

    assert row["hltb_id"] is None
    assert row["main_story_hours"] is None
    assert row["query"] == ""


def test_enrich_one_search_only_and_detail():
    candidate = make_entry()
    detail = page_entry()
    fake = FakeClient({"Citizen Sleeper": [candidate]}, {94117: detail})
    game = export.SteamGame(appid="1578650", name="Citizen Sleeper")

    search_only = export.enrich_one(fake, game)
    assert search_only["match_status"] == "unverified"
    assert search_only["source"] == "search"
    assert search_only["queries"] == ["Citizen Sleeper"]
    assert fake.details == []

    with_detail = export.enrich_one(fake, game, fetch_detail=True)
    assert with_detail["match_status"] == "match"
    assert with_detail["source"] == "detail"
    assert with_detail["entry"]["game_id"] == 94117
    assert fake.details == [94117]


def test_enrich_one_uses_steam_english_fallback_after_empty_search():
    candidate = make_entry(game_id=153590, game_name="Staffer Reborn")
    fake = FakeClient({"Staffer Reborn": [candidate]})
    game = export.SteamGame(appid="2658920", name="스테퍼 리본")

    record = export.enrich_one(fake, game, lookup_steam_name=lambda appid: "Staffer Reborn")

    assert record["queries"] == ["스테퍼 리본", "Staffer Reborn"]
    assert record["match_status"] == "unverified"
    assert record["entry"]["game_name"] == "Staffer Reborn"
    assert fake.searches == ["스테퍼 리본", "Staffer Reborn"]


def test_enrich_one_no_match():
    fake = FakeClient({})
    game = export.SteamGame(appid="999", name="Nonexistent Game™")

    record = export.enrich_one(fake, game, lookup_steam_name=lambda appid: None)

    assert record["match_status"] == "no_match"
    assert record["source"] == "none"
    assert record["entry"] is None
    assert record["queries"] == ["Nonexistent Game"]


def test_write_flat_csv_and_resume_loader(tmp_path: Path):
    records = [
        {
            "appid": "1578650",
            "name": "Citizen Sleeper",
            "queries": ["Citizen Sleeper"],
            "match_status": "match",
            "source": "detail",
            "fetched_at": "2026-12-15T00:00:00+00:00",
            "entry": page_entry().model_dump(),
        },
        {
            "appid": "999",
            "name": "Missing",
            "queries": [],
            "match_status": "no_match",
            "source": "none",
            "fetched_at": "2026-12-15T00:00:00+00:00",
            "entry": None,
        },
    ]
    jsonl_path = tmp_path / "out.jsonl"
    jsonl_path.write_text(
        "\n".join(f'{{"appid": "{r["appid"]}"}}' for r in records) + "\nnot json\n",
        encoding="utf-8",
    )
    csv_path = tmp_path / "out.csv"

    export.write_flat_csv(csv_path, records)
    loaded = export.load_jsonl_records(jsonl_path)

    assert set(loaded) == {"1578650", "999"}
    with csv_path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 2
    assert rows[0]["hltb_name"] == "Citizen Sleeper"
    assert rows[0]["main_story_median_hours"] == "6.9"
    assert rows[1]["hltb_id"] == ""
    assert rows[1]["match_status"] == "no_match"
