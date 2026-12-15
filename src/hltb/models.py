from difflib import SequenceMatcher
from typing import Any

from pydantic import BaseModel, Field, ValidationInfo, computed_field, field_validator, model_validator


def _seconds_to_hours(seconds: int) -> float:
    """Convert seconds to hours, rounded to two decimal places."""
    if seconds == 0:
        return 0.0
    return round(seconds / 3600, 2)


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
