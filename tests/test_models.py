import pytest
from pydantic import ValidationError

from hltb.models import HowLongToBeatEntry, _seconds_to_hours


def search_record(**overrides: object) -> dict[str, object]:
    record: dict[str, object] = {
        "game_id": 94117,
        "game_name": "Citizen Sleeper",
        "game_alias": "",
        "game_type": "game",
        "game_image": "94117_Citizen_Sleeper.jpg",
        "review_score": 82,
        "profile_platform": "Mobile, Nintendo Switch, PC, PlayStation 4",
        "release_world": 2022,
        "comp_main": 24916,
        "comp_plus": 37735,
        "comp_100": 49063,
        "comp_all": 37114,
        "invested_co": 0,
        "invested_mp": 0,
        "comp_lvl_sp": 1,
        "comp_lvl_co": 0,
        "comp_lvl_mp": 0,
    }
    record.update(overrides)
    return record


def test_seconds_to_hours_rounds_to_two_decimals():
    assert _seconds_to_hours(0) == 0.0
    assert _seconds_to_hours(3600) == 1.0
    assert _seconds_to_hours(24916) == 6.92


def test_parses_search_record_without_profile_dev():
    entry = HowLongToBeatEntry.model_validate(search_record())

    assert entry.game_id == 94117
    assert entry.game_name == "Citizen Sleeper"
    assert entry.profile_dev == ""
    assert entry.release_world == "2022"
    assert entry.main_story == 6.92
    assert entry.main_extra == 10.48
    assert entry.completionist == 13.63
    assert entry.all_styles == 10.31
    assert entry.profile_platforms == ["Mobile", "Nintendo Switch", "PC", "PlayStation 4"]
    assert entry.has_sp_data is True
    assert entry.has_co_data is False
    assert entry.has_mp_data is False


def test_parses_game_page_record():
    entry = HowLongToBeatEntry.model_validate(
        search_record(profile_dev="Jump Over The Age", release_world="2022-05-05"),
    )

    assert entry.profile_dev == "Jump Over The Age"
    assert entry.release_world == "2022-05-05"


def test_similarity_uses_search_term_context():
    exact = HowLongToBeatEntry.model_validate(
        search_record(),
        context={"search_term": "Citizen Sleeper"},
    )
    other = HowLongToBeatEntry.model_validate(
        search_record(game_id=130017, game_name="Citizen Sleeper 2: Starward Vector"),
        context={"search_term": "Citizen Sleeper"},
    )

    assert exact.similarity == pytest.approx(1.0)
    assert 0 < other.similarity < 1
    assert HowLongToBeatEntry.model_validate(search_record()).similarity == 0.0


def test_raw_json_preserves_original_payload_without_mutating_it():
    payload = search_record()
    entry = HowLongToBeatEntry.model_validate(payload, context={"search_term": "Citizen Sleeper"})

    assert entry.raw_json == payload
    assert "raw_json" not in payload
    assert "similarity" not in payload


def test_platforms_accept_list_input():
    entry = HowLongToBeatEntry.model_validate(search_record(profile_platform=["PC", "Switch"]))
    assert entry.profile_platforms == ["PC", "Switch"]


def test_platforms_accept_other_types_as_empty_list():
    entry = HowLongToBeatEntry.model_validate(search_record(profile_platform=123))
    assert entry.profile_platforms == []


def test_missing_platforms_defaults_to_empty_list():
    record = search_record()
    record.pop("profile_platform")
    assert HowLongToBeatEntry.model_validate(record).profile_platforms == []


def test_missing_release_world_defaults_to_empty_string():
    record = search_record()
    record.pop("release_world")
    assert HowLongToBeatEntry.model_validate(record).release_world == ""


def test_null_or_zero_release_world_normalizes_to_empty_string():
    assert HowLongToBeatEntry.model_validate(search_record(release_world=None)).release_world == ""
    assert HowLongToBeatEntry.model_validate(search_record(release_world=0)).release_world == ""


def test_float_time_values_pass_through():
    entry = HowLongToBeatEntry.model_validate(search_record(comp_main=6.5))
    assert entry.main_story == 6.5


def test_boolean_time_value_raises_validation_error():
    with pytest.raises(ValidationError):
        HowLongToBeatEntry.model_validate(search_record(comp_main=True))


def test_invalid_time_value_raises_validation_error():
    with pytest.raises(ValidationError):
        HowLongToBeatEntry.model_validate(search_record(comp_main="six hours"))


def test_non_dict_payload_raises_validation_error():
    with pytest.raises(ValidationError):
        HowLongToBeatEntry.model_validate(["not", "a", "dict"])


def test_missing_required_fields_raises_validation_error():
    with pytest.raises(ValidationError):
        HowLongToBeatEntry.model_validate({"game_name": "Missing id"})


def test_computed_links():
    entry = HowLongToBeatEntry.model_validate(search_record())

    assert entry.game_image_url == "https://howlongtobeat.com/games/94117_Citizen_Sleeper.jpg"
    assert entry.game_web_link == "https://howlongtobeat.com/game/94117"
