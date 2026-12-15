from difflib import SequenceMatcher
from typing import Any

from pydantic import BaseModel, Field, ValidationInfo, computed_field, field_validator, model_validator


def _seconds_to_hours(seconds: int) -> float:
    """Convert seconds to hours, rounded to two decimal places."""
    if seconds == 0:
        return 0.0
    return round(seconds / 3600, 2)


def _positive_hours(value: object) -> float | None:
    """Convert non-zero seconds to hours; missing or zero values become None."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if value <= 0:
        return None
    return _seconds_to_hours(int(value))


class PlaytimeStat(BaseModel):
    """Playtime summary for one HLTB category.

    `hours` is HLTB's headline value (`comp_*`) and `submissions` is the polled
    sample size (`comp_*_count`); both come from search results and game pages.
    Average/median/rushed/leisure are only present on game pages (search
    results leave them as None). `rushed`/`leisure` mirror HLTB's `_l`/`_h`
    labels and are not statistical bounds.
    """

    hours: float
    submissions: int = 0
    average_hours: float | None = None
    median_hours: float | None = None
    rushed_hours: float | None = None
    leisure_hours: float | None = None


class PlaytimeStats(BaseModel):
    """Playtime blocks for the four single-player categories."""

    main_story: PlaytimeStat | None = None
    main_extra: PlaytimeStat | None = None
    completionist: PlaytimeStat | None = None
    all_styles: PlaytimeStat | None = None


class GameDetail(BaseModel):
    """Metadata that only appears on HLTB game pages (None on search results)."""

    developer: str = ""
    publisher: str = ""
    genre: str = ""
    summary: str = ""
    steam_appid: int | None = None
    release_na: str = ""
    release_eu: str = ""
    release_jp: str = ""
    rating_esrb: str = ""
    rating_pegi: str = ""
    rating_cero: str = ""


class CommunityStats(BaseModel):
    """Community action counts from HLTB.

    Search results include playing/backlog/retired/beat/review_count; replay,
    custom, discussion and total only appear on game pages. `total` is stored
    as provided (`count_total`); it is NOT the sum of the status counts.
    """

    playing: int | None = None
    backlog: int | None = None
    replay: int | None = None
    retired: int | None = None
    beat: int | None = None  # HLTB count_comp ("Beat")
    custom: int | None = None
    discussion: int | None = None
    review_count: int | None = None  # HLTB count_review
    total: int | None = None  # raw count_total; not a sum of status counts


_COMMUNITY_KEYS = {
    "playing": "count_playing",
    "backlog": "count_backlog",
    "replay": "count_replay",
    "retired": "count_retired",
    "beat": "count_comp",
    "custom": "count_custom",
    "discussion": "count_discussion",
    "review_count": "count_review",
    "total": "count_total",
}


def _int_or_none(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _build_community_stats(data: dict[str, object]) -> dict[str, object] | None:
    """Build the CommunityStats block from whichever community counts are present."""
    stats: dict[str, object] = {name: _int_or_none(data.get(key)) for name, key in _COMMUNITY_KEYS.items()}
    if all(value is None for value in stats.values()):
        return None
    return stats


_DETAIL_KEYS = (
    "profile_dev",
    "profile_pub",
    "profile_genre",
    "profile_summary",
    "profile_steam",
    "release_na",
    "release_eu",
    "release_jp",
    "rating_esrb",
    "rating_pegi",
    "rating_cero",
)


def _str_or_empty(value: object) -> str:
    return "" if value is None else str(value)


def _build_game_detail(data: dict[str, object]) -> dict[str, object] | None:
    """Build the GameDetail block when the payload comes from a game page."""
    if not any(key in data for key in _DETAIL_KEYS):
        return None
    steam = data.get("profile_steam")
    steam_appid = steam if isinstance(steam, int) and not isinstance(steam, bool) and steam > 0 else None
    return {
        "developer": _str_or_empty(data.get("profile_dev")),
        "publisher": _str_or_empty(data.get("profile_pub")),
        "genre": _str_or_empty(data.get("profile_genre")),
        "summary": _str_or_empty(data.get("profile_summary")),
        "steam_appid": steam_appid,
        "release_na": _str_or_empty(data.get("release_na")),
        "release_eu": _str_or_empty(data.get("release_eu")),
        "release_jp": _str_or_empty(data.get("release_jp")),
        "rating_esrb": _str_or_empty(data.get("rating_esrb")),
        "rating_pegi": _str_or_empty(data.get("rating_pegi")),
        "rating_cero": _str_or_empty(data.get("rating_cero")),
    }


_PLAYTIME_KEYS = {
    "main_story": "comp_main",
    "main_extra": "comp_plus",
    "completionist": "comp_100",
    "all_styles": "comp_all",
}


def _build_playtime_stats(data: dict[str, object]) -> dict[str, object] | None:
    """Build the PlaytimeStats block from a raw HLTB payload, if time data exists."""
    if not any(key in data for key in _PLAYTIME_KEYS.values()):
        return None
    stats: dict[str, object] = {}
    for name, key in _PLAYTIME_KEYS.items():
        seconds = data.get(key)
        if isinstance(seconds, bool) or not isinstance(seconds, int | float):
            stats[name] = None
            continue
        count = data.get(f"{key}_count")
        submissions = count if isinstance(count, int) and not isinstance(count, bool) else 0
        stats[name] = {
            "hours": _seconds_to_hours(int(seconds)),
            "submissions": submissions,
            "average_hours": _positive_hours(data.get(f"{key}_avg")),
            "median_hours": _positive_hours(data.get(f"{key}_med")),
            "rushed_hours": _positive_hours(data.get(f"{key}_l")),
            "leisure_hours": _positive_hours(data.get(f"{key}_h")),
        }
    return stats


class HowLongToBeatEntry(BaseModel):
    """A single game entry returned by HowLongToBeat."""

    # --- Core game identification ---
    game_id: int
    game_name: str
    game_alias: str = ""
    game_type: str = ""
    game_image: str = ""
    review_score: int = 0
    profile_dev: str = ""
    profile_platforms: list[str] = Field(default_factory=list, alias="profile_platform")
    release_world: str = ""

    # --- Gameplay time (hours) ---
    main_story: float = Field(alias="comp_main")
    main_extra: float = Field(alias="comp_plus")
    completionist: float = Field(alias="comp_100")
    all_styles: float = Field(alias="comp_all")
    coop_time: float = Field(default=0.0, alias="invested_co")
    multiplayer_time: float = Field(default=0.0, alias="invested_mp")

    # --- Gameplay mode flags ---
    has_sp_data: bool = Field(default=False, alias="comp_lvl_sp")
    has_co_data: bool = Field(default=False, alias="comp_lvl_co")
    has_mp_data: bool = Field(default=False, alias="comp_lvl_mp")

    # --- Similarity score against the search term ---
    similarity: float = 0.0

    # --- Polled playtime summary (headline + sample; distribution on game pages) ---
    playtime: PlaytimeStats | None = None

    # --- Game-page-only metadata (None on search results) ---
    detail: GameDetail | None = None

    # --- Community counts (search subset; page adds replay/custom/discussion/total) ---
    community: CommunityStats | None = None

    raw_json: dict[str, Any] | None = Field(default=None, repr=False)

    @field_validator(  # pyrefly: ignore [bad-argument-type]
        "main_story",
        "main_extra",
        "completionist",
        "all_styles",
        "coop_time",
        "multiplayer_time",
        mode="before",
    )
    @classmethod
    def _convert_seconds_to_hours(cls, value: object) -> float:
        """Convert HLTB's seconds values to hours; floats pass through unchanged."""
        if isinstance(value, bool):
            raise ValueError("Time values must be numeric, not boolean")
        if isinstance(value, int):
            return _seconds_to_hours(value)
        if isinstance(value, float):
            return value
        raise ValueError(f"Time values must be numeric, got {type(value).__name__}")

    @field_validator("profile_platforms", mode="before")  # pyrefly: ignore [bad-argument-type]
    @classmethod
    def _split_platforms(cls, value: object) -> list[str]:
        """Split the comma-separated platform string into a list."""
        if isinstance(value, str):
            return [platform.strip() for platform in value.split(",") if platform.strip()]
        if isinstance(value, list):
            return [str(platform) for platform in value]
        return []

    @field_validator("release_world", mode="before")  # pyrefly: ignore [bad-argument-type]
    @classmethod
    def _normalize_release_world(cls, value: object) -> str:
        """HLTB search results send a year as int; game pages send an ISO date string."""
        if value is None or value == 0:
            return ""
        return str(value)

    @model_validator(mode="before")
    @classmethod
    def _inject_raw_json_and_similarity(cls, data: object, info: ValidationInfo) -> object:
        """Preserve the raw payload and compute similarity when a search term is provided."""
        if not isinstance(data, dict):
            return data
        payload = dict(data)
        payload["raw_json"] = dict(data)
        playtime = _build_playtime_stats(dict(data))
        if playtime is not None:
            payload["playtime"] = playtime
        detail = _build_game_detail(dict(data))
        if detail is not None:
            payload["detail"] = detail
        community = _build_community_stats(dict(data))
        if community is not None:
            payload["community"] = community
        search_term = (info.context or {}).get("search_term")
        if isinstance(search_term, str) and search_term:
            name = str(payload.get("game_name", ""))
            payload["similarity"] = SequenceMatcher(None, search_term.lower(), name.lower()).ratio()
        return payload

    @computed_field
    @property
    def game_image_url(self) -> str:
        """Full URL for the game's cover image."""
        return f"https://howlongtobeat.com/games/{self.game_image}"

    @computed_field
    @property
    def game_web_link(self) -> str:
        """Full URL to the game's page on HowLongToBeat."""
        return f"https://howlongtobeat.com/game/{self.game_id}"
