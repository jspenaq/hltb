from typing import List, Optional, Any
from pydantic import BaseModel, Field, HttpUrl, field_validator, computed_field
from difflib import SequenceMatcher


def _seconds_to_hours(seconds: int) -> float:
    """Helper function to convert seconds to hours, rounded to 2 decimal places."""
    if seconds == 0:
        return 0.0
    return round(seconds / 3600, 2)


class HowLongToBeatEntry(BaseModel):
    """
    Represents a single game entry from HowLongToBeat.

    This Pydantic model validates and parses the JSON data returned from the HLTB API,
    providing a clean, typed interface for accessing game information.
    """

    # --- Core Game Identification ---
    game_id: int
    game_name: str
    game_alias: str
    game_type: str
    game_image: str  # The raw image filename from the API
    review_score: int
    profile_dev: str
    profile_platforms: List[str] = Field(alias="profile_platform")
    release_world: str

    # --- Gameplay Time (in hours) ---
    # These fields are aliased from the API's `comp_` names and validated
    main_story: float = Field(alias="comp_main")
    main_extra: float = Field(alias="comp_plus")
    completionist: float = Field(alias="comp_100")
    all_styles: float = Field(alias="comp_all")
    coop_time: float = Field(alias="invested_co")
    multiplayer_time: float = Field(alias="invested_mp")

    # --- Gameplay Type Flags ---
    # These booleans indicate if a game has a single-player, co-op, or multiplayer component
    has_sp_data: bool = Field(alias="comp_lvl_sp")
    has_co_data: bool = Field(alias="comp_lvl_co")
    has_mp_data: bool = Field(alias="comp_lvl_mp")

    # --- Similarity Score ---
    # This is calculated based on the search query, not part of the HLTB response
    similarity: float = Field(alias="similarity_key")

    # This field captures the entire raw JSON dictionary for debugging or advanced use cases
    # It is excluded from the final model representation by default.
    raw_json: Optional[dict[str, Any]] = Field(None, repr=False)

    @field_validator(
        "main_story",
        "main_extra",
        "completionist",
        "all_styles",
        "coop_time",
        "multiplayer_time",
        mode="before",  # Run this validator before Pydantic's internal validation
    )
    @classmethod
    def _convert_seconds_to_hours(cls, value: Any) -> float:
        """Converts time values from seconds (int) to hours (float)."""
        if isinstance(value, int):
            return _seconds_to_hours(value)
        # If the value is already a float (or something else), return as is
        return float(value)

    @field_validator("profile_platforms", mode="before")
    @classmethod
    def _split_platforms(cls, value: Any) -> List[str]:
        """Splits the comma-separated platform string into a list."""
        if isinstance(value, str):
            return [p.strip() for p in value.split(",") if p.strip()]
        return value

    @computed_field
    @property
    def game_image_url(self) -> HttpUrl:
        """Constructs the full URL for the game's cover image."""
        # Note: Pydantic's HttpUrl will validate that the resulting string is a valid URL
        return f"https://howlongtobeat.com/games/{self.game_image}"

    @computed_field
    @property
    def game_web_link(self) -> HttpUrl:
        """Constructs the full URL to the game's page on HowLongToBeat."""
        return f"https://howlongtobeat.com/game/{self.game_id}"

    # Override model_validate to inject the similarity score before validation
    @classmethod
    def model_validate(
        cls,
        obj: Any,
        *,
        strict: bool = False,
        from_attributes: bool = False,
        context: Optional[dict[str, Any]] = None,
    ) -> "HowLongToBeatEntry":
        """
        Overrides the default `model_validate` to calculate and inject the
        similarity score based on the search term provided in the context.
        """
        if isinstance(obj, dict):
            # Store the raw JSON for reference
            obj["raw_json"] = obj.copy()

            # Calculate similarity if a search term is provided in the context
            search_term = context.get("search_term") if context else None
            if search_term:
                game_name = obj.get("game_name", "")
                similarity_score = SequenceMatcher(None, search_term.lower(), game_name.lower()).ratio()
                obj["similarity_key"] = similarity_score
            else:
                # Default to 1.0 similarity if no search term (e.g., from search_by_id)
                obj["similarity_key"] = 1.0

        return super().model_validate(obj, strict=strict, from_attributes=from_attributes, context=context)
