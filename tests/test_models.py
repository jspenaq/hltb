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


def page_stat_record(**overrides: object) -> dict[str, object]:
    record = search_record(
        comp_main_count=299,
        comp_plus_count=676,
        comp_100_count=238,
        comp_all_count=1213,
        comp_main_avg=24992,
        comp_main_med=24840,
        comp_main_l=17648,
        comp_main_h=35858,
        comp_plus_avg=39469,
        comp_plus_med=36000,
        comp_plus_l=25948,
        comp_plus_h=65308,
        comp_100_avg=51326,
        comp_100_med=46800,
        comp_100_l=36232,
        comp_100_h=82132,
        comp_all_avg=38227,
        comp_all_med=36000,
        comp_all_l=23747,
        comp_all_h=76157,
    )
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


def test_playtime_block_from_search_payload_has_headline_and_counts_only():
    entry = HowLongToBeatEntry.model_validate(
        search_record(
            comp_main_count=299,
            comp_plus_count=676,
            comp_100_count=238,
            comp_all_count=1213,
        ),
    )

    assert entry.playtime is not None
    main = entry.playtime.main_story
    assert main is not None
    assert main.hours == 6.92
    assert main.submissions == 299
    assert main.average_hours is None
    assert main.median_hours is None
    assert main.rushed_hours is None
    assert main.leisure_hours is None
    assert entry.playtime.main_extra is not None
    assert entry.playtime.main_extra.submissions == 676
    assert entry.playtime.completionist is not None
    assert entry.playtime.completionist.submissions == 238
    assert entry.playtime.all_styles is not None
    assert entry.playtime.all_styles.submissions == 1213


def test_playtime_block_from_game_page_has_distribution_in_hours():
    entry = HowLongToBeatEntry.model_validate(page_stat_record())

    assert entry.playtime is not None
    main = entry.playtime.main_story
    plus = entry.playtime.main_extra
    completionist = entry.playtime.completionist
    all_styles = entry.playtime.all_styles
    assert main is not None
    assert plus is not None
    assert completionist is not None
    assert all_styles is not None

    assert (main.average_hours, main.median_hours, main.rushed_hours, main.leisure_hours) == (
        6.94,
        6.9,
        4.9,
        9.96,
    )
    assert (plus.average_hours, plus.median_hours, plus.rushed_hours, plus.leisure_hours) == (
        10.96,
        10.0,
        7.21,
        18.14,
    )
    assert (
        completionist.average_hours,
        completionist.median_hours,
        completionist.rushed_hours,
        completionist.leisure_hours,
    ) == (14.26, 13.0, 10.06, 22.81)
    assert (all_styles.average_hours, all_styles.median_hours, all_styles.rushed_hours, all_styles.leisure_hours) == (
        10.62,
        10.0,
        6.6,
        21.15,
    )
    for stat in (main, plus, completionist, all_styles):
        assert stat.rushed_hours is not None
        assert stat.median_hours is not None
        assert stat.leisure_hours is not None
        assert stat.rushed_hours <= stat.median_hours <= stat.leisure_hours


def test_playtime_zero_or_missing_distribution_becomes_none():
    entry = HowLongToBeatEntry.model_validate(
        page_stat_record(comp_main_avg=0, comp_main_med=None, comp_main_l=0, comp_main_h=0),
    )

    assert entry.playtime is not None
    main = entry.playtime.main_story
    assert main is not None
    assert main.average_hours is None
    assert main.median_hours is None
    assert main.rushed_hours is None
    assert main.leisure_hours is None


def test_playtime_missing_counts_default_to_zero():
    entry = HowLongToBeatEntry.model_validate(search_record())

    assert entry.playtime is not None
    assert entry.playtime.main_story is not None
    assert entry.playtime.main_story.submissions == 0


def test_detail_block_is_none_for_search_payload():
    entry = HowLongToBeatEntry.model_validate(search_record())

    assert entry.detail is None


def test_detail_block_from_game_page_record():
    record = search_record(
        profile_dev="Jump Over The Age",
        profile_pub="Fellow Traveller",
        profile_genre="Adventure",
        profile_summary="Roleplaying in the ruins of interplanetary capitalism.",
        profile_steam=1578650,
        release_na="2022-05-05",
        release_eu="2022-05-05",
        release_jp="2022-05-05",
        rating_esrb="T",
        rating_pegi="12",
        rating_cero="",
    )
    entry = HowLongToBeatEntry.model_validate(record)

    assert entry.detail is not None
    assert entry.detail.developer == "Jump Over The Age"
    assert entry.detail.publisher == "Fellow Traveller"
    assert entry.detail.genre == "Adventure"
    assert entry.detail.summary == "Roleplaying in the ruins of interplanetary capitalism."
    assert entry.detail.steam_appid == 1578650
    assert entry.detail.release_na == "2022-05-05"
    assert entry.detail.release_eu == "2022-05-05"
    assert entry.detail.release_jp == "2022-05-05"
    assert entry.detail.rating_esrb == "T"
    assert entry.detail.rating_pegi == "12"
    assert entry.detail.rating_cero == ""


def test_detail_steam_appid_zero_normalizes_to_none():
    entry = HowLongToBeatEntry.model_validate(search_record(profile_steam=0))

    assert entry.detail is not None
    assert entry.detail.steam_appid is None
    assert entry.detail.publisher == ""
    assert entry.detail.release_na == ""


def test_detail_block_from_minimal_profile_dev_only():
    entry = HowLongToBeatEntry.model_validate(search_record(profile_dev="Jump Over The Age"))

    assert entry.detail is not None
    assert entry.detail.developer == "Jump Over The Age"
    assert entry.detail.steam_appid is None


def test_community_block_from_search_payload_has_search_subset():
    entry = HowLongToBeatEntry.model_validate(
        search_record(
            count_playing=49,
            count_backlog=5598,
            count_retired=172,
            count_comp=1963,
            count_review=841,
        ),
    )

    assert entry.community is not None
    assert entry.community.playing == 49
    assert entry.community.backlog == 5598
    assert entry.community.retired == 172
    assert entry.community.beat == 1963
    assert entry.community.review_count == 841
    assert entry.community.replay is None
    assert entry.community.custom is None
    assert entry.community.discussion is None
    assert entry.community.total is None


def test_community_block_from_game_page_adds_page_only_counts():
    entry = HowLongToBeatEntry.model_validate(
        search_record(
            count_playing=49,
            count_backlog=5598,
            count_retired=172,
            count_comp=1963,
            count_review=841,
            count_replay=23,
            count_custom=0,
            count_discussion=1,
            count_total=9444,
        ),
    )

    assert entry.community is not None
    assert entry.community.replay == 23
    assert entry.community.custom == 0
    assert entry.community.discussion == 1
    assert entry.community.total == 9444
    status_sum = sum(
        value or 0
        for value in (
            entry.community.playing,
            entry.community.backlog,
            entry.community.retired,
            entry.community.beat,
            entry.community.replay,
            entry.community.custom,
        )
    )
    assert entry.community.total != status_sum


def test_community_is_none_when_no_counts_present():
    entry = HowLongToBeatEntry.model_validate(search_record())

    assert entry.community is None


def test_community_ignores_non_numeric_count_values():
    entry = HowLongToBeatEntry.model_validate(search_record(count_playing="49", count_backlog=10))

    assert entry.community is not None
    assert entry.community.playing is None
    assert entry.community.backlog == 10
