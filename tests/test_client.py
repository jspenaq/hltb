import asyncio
import json
from typing import cast

import pytest
from rnet import Client
from rnet import exceptions as rnet_exceptions

from hltb.client import HLTBClient
from hltb.exceptions import APIScrapingError, GameNotFoundError, HLTBError

INIT_URL = "https://howlongtobeat.com/api/search/site/init"
SEARCH_URL = "https://howlongtobeat.com/api/search/site"
GAME_URL = "https://howlongtobeat.com/game/"


class FakeResponse:
    def __init__(self, status_code: int, payload: object = None, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload
        self._text = text

    async def json(self) -> object:
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload

    async def text(self) -> str:
        return self._text


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, object]]] = []
        self._routes: dict[tuple[str, str], list[FakeResponse | Exception]] = {}

    def add(self, method: str, url: str, *responses: FakeResponse | Exception) -> None:
        self._routes.setdefault((method, url), []).extend(responses)

    async def get(self, url: str, **kwargs: object) -> FakeResponse:
        return self._serve("GET", url, kwargs)

    async def post(self, url: str, **kwargs: object) -> FakeResponse:
        return self._serve("POST", url, kwargs)

    def _serve(self, method: str, url: str, kwargs: dict[str, object]) -> FakeResponse:
        self.calls.append((method, url, kwargs))
        queue = self._routes.get((method, url.split("?", 1)[0]))
        if not queue:
            raise AssertionError(f"Unexpected request: {method} {url}")
        response = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(response, Exception):
            raise response
        return response


def search_hit(game_id: int, name: str, release: int = 2022) -> dict[str, object]:
    return {
        "game_id": game_id,
        "game_name": name,
        "game_alias": "",
        "game_type": "game",
        "game_image": f"{game_id}.jpg",
        "review_score": 82,
        "profile_platform": "PC",
        "release_world": release,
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


def game_page_html(record: dict[str, object]) -> str:
    payload = {"props": {"pageProps": {"game": {"count": 1, "data": {"game": [record]}}}}}
    return f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(payload)}</script></html>'


def make_client() -> tuple[HLTBClient, FakeClient]:
    fake = FakeClient()
    return HLTBClient(async_client=cast("Client", fake)), fake


def call_headers(fake: FakeClient, index: int) -> dict[str, str]:
    return cast("dict[str, str]", fake.calls[index][2]["headers"])


def call_payload(fake: FakeClient, index: int) -> dict[str, object]:
    return cast("dict[str, object]", fake.calls[index][2]["json"])


def test_search_async_handshake_and_sorts_results():
    client, fake = make_client()
    fake.add("GET", INIT_URL, FakeResponse(200, {"token": "token-1"}))
    fake.add(
        "POST",
        SEARCH_URL,
        FakeResponse(
            200,
            {
                "data": [
                    search_hit(130017, "Citizen Sleeper 2: Starward Vector"),
                    search_hit(94117, "Citizen Sleeper"),
                ],
            },
        ),
    )

    results = asyncio.run(client.search_async("Citizen Sleeper"))

    assert [entry.game_id for entry in results] == [94117, 130017]
    assert results[0].similarity == pytest.approx(1.0)
    assert results[1].similarity < results[0].similarity
    assert results[0].main_story == 6.92

    assert fake.calls[0][0] == "GET"
    assert fake.calls[0][1].startswith(f"{INIT_URL}?t=")
    assert fake.calls[1][0] == "POST"
    assert fake.calls[1][1] == SEARCH_URL
    assert call_headers(fake, 1)["x-auth-token"] == "token-1"
    payload = call_payload(fake, 1)
    assert payload["searchType"] == "games"
    assert payload["searchTerms"] == ["Citizen", "Sleeper"]


def test_search_async_reuses_cached_token():
    client, fake = make_client()
    fake.add("GET", INIT_URL, FakeResponse(200, {"token": "token-1"}))
    fake.add(
        "POST",
        SEARCH_URL,
        FakeResponse(200, {"data": [search_hit(94117, "Citizen Sleeper")]}),
        FakeResponse(200, {"data": [search_hit(94117, "Citizen Sleeper")]}),
    )

    asyncio.run(client.search_async("Citizen Sleeper"))
    asyncio.run(client.search_async("Citizen Sleeper"))

    assert [method for method, _, _ in fake.calls].count("GET") == 1
    assert [method for method, _, _ in fake.calls].count("POST") == 2


def test_search_async_refreshes_token_on_403():
    client, fake = make_client()
    fake.add(
        "GET",
        INIT_URL,
        FakeResponse(200, {"token": "expired-token"}),
        FakeResponse(200, {"token": "fresh-token"}),
    )
    fake.add(
        "POST",
        SEARCH_URL,
        FakeResponse(403, {"error": "token expired"}),
        FakeResponse(200, {"data": [search_hit(94117, "Citizen Sleeper")]}),
    )

    results = asyncio.run(client.search_async("Citizen Sleeper"))

    assert len(results) == 1
    assert [method for method, _, _ in fake.calls] == ["GET", "POST", "GET", "POST"]
    assert call_headers(fake, 1)["x-auth-token"] == "expired-token"
    assert call_headers(fake, 3)["x-auth-token"] == "fresh-token"


def test_search_async_raises_when_token_refresh_also_fails():
    client, fake = make_client()
    fake.add(
        "GET",
        INIT_URL,
        FakeResponse(200, {"token": "expired-token"}),
        FakeResponse(200, {"token": "still-rejected"}),
    )
    fake.add("POST", SEARCH_URL, FakeResponse(403), FakeResponse(403))

    with pytest.raises(HLTBError):
        asyncio.run(client.search_async("Citizen Sleeper"))


def test_search_async_rate_limit_error():
    client, fake = make_client()
    fake.add("GET", INIT_URL, FakeResponse(200, {"token": "token-1"}))
    fake.add("POST", SEARCH_URL, FakeResponse(429))

    with pytest.raises(HLTBError, match="429"):
        asyncio.run(client.search_async("Citizen Sleeper"))


def test_search_async_http_error():
    client, fake = make_client()
    fake.add("GET", INIT_URL, FakeResponse(200, {"token": "token-1"}))
    fake.add("POST", SEARCH_URL, FakeResponse(500))

    with pytest.raises(HLTBError, match="500"):
        asyncio.run(client.search_async("Citizen Sleeper"))


def test_search_async_invalid_json_response():
    client, fake = make_client()
    fake.add("GET", INIT_URL, FakeResponse(200, {"token": "token-1"}))
    fake.add("POST", SEARCH_URL, FakeResponse(200, ValueError("not json")))

    with pytest.raises(HLTBError):
        asyncio.run(client.search_async("Citizen Sleeper"))


def test_search_async_init_http_error():
    client, fake = make_client()
    fake.add("GET", INIT_URL, FakeResponse(503))

    with pytest.raises(HLTBError, match="503"):
        asyncio.run(client.search_async("Citizen Sleeper"))


def test_search_async_init_invalid_json_response():
    client, fake = make_client()
    fake.add("GET", INIT_URL, FakeResponse(200, ValueError("not json")))

    with pytest.raises(APIScrapingError):
        asyncio.run(client.search_async("Citizen Sleeper"))


def test_search_async_init_request_error():
    client, fake = make_client()
    fake.add("GET", INIT_URL, rnet_exceptions.RequestError("boom"))

    with pytest.raises(HLTBError):
        asyncio.run(client.search_async("Citizen Sleeper"))


def test_search_async_init_missing_token():
    client, fake = make_client()
    fake.add("GET", INIT_URL, FakeResponse(200, {}))

    with pytest.raises(APIScrapingError):
        asyncio.run(client.search_async("Citizen Sleeper"))


def test_search_async_post_request_error():
    client, fake = make_client()
    fake.add("GET", INIT_URL, FakeResponse(200, {"token": "token-1"}))
    fake.add("POST", SEARCH_URL, rnet_exceptions.RequestError("boom"))

    with pytest.raises(HLTBError):
        asyncio.run(client.search_async("Citizen Sleeper"))


def test_search_async_refresh_post_request_error():
    client, fake = make_client()
    fake.add(
        "GET",
        INIT_URL,
        FakeResponse(200, {"token": "expired-token"}),
        FakeResponse(200, {"token": "fresh-token"}),
    )
    fake.add("POST", SEARCH_URL, FakeResponse(403), rnet_exceptions.RequestError("boom"))

    with pytest.raises(HLTBError):
        asyncio.run(client.search_async("Citizen Sleeper"))


def test_search_async_empty_results():
    client, fake = make_client()
    fake.add("GET", INIT_URL, FakeResponse(200, {"token": "token-1"}))
    fake.add("POST", SEARCH_URL, FakeResponse(200, {"data": []}))

    assert asyncio.run(client.search_async("asdfghjkl")) == []


def test_search_sync_wraps_async():
    client, fake = make_client()
    fake.add("GET", INIT_URL, FakeResponse(200, {"token": "token-1"}))
    fake.add("POST", SEARCH_URL, FakeResponse(200, {"data": [search_hit(94117, "Citizen Sleeper")]}))

    results = client.search("Citizen Sleeper")

    assert [entry.game_name for entry in results] == ["Citizen Sleeper"]


def test_search_by_id_async_new_page_shape():
    client, fake = make_client()
    record = search_hit(94117, "Citizen Sleeper")
    record.update({"profile_dev": "Jump Over The Age", "release_world": "2022-05-05"})
    fake.add("GET", f"{GAME_URL}94117", FakeResponse(200, text=game_page_html(record)))

    entry = asyncio.run(client.search_by_id_async(94117))

    assert entry.game_id == 94117
    assert entry.game_name == "Citizen Sleeper"
    assert entry.profile_dev == "Jump Over The Age"
    assert entry.release_world == "2022-05-05"
    assert entry.main_story == 6.92
    assert fake.calls[0][1] == f"{GAME_URL}94117"


def test_search_by_id_async_legacy_page_shape():
    client, fake = make_client()
    record = search_hit(94117, "Citizen Sleeper")
    payload = {"props": {"pageProps": {"game": {"data": record}}}}
    html = f'<script id="__NEXT_DATA__">{json.dumps(payload)}</script>'
    fake.add("GET", f"{GAME_URL}94117", FakeResponse(200, text=html))

    entry = asyncio.run(client.search_by_id_async(94117))

    assert entry.game_name == "Citizen Sleeper"


def test_search_by_id_async_404_raises_game_not_found():
    client, fake = make_client()
    fake.add("GET", f"{GAME_URL}999999999", FakeResponse(404, text="not found"))

    with pytest.raises(GameNotFoundError):
        asyncio.run(client.search_by_id_async(999999999))


def test_search_by_id_async_http_error():
    client, fake = make_client()
    fake.add("GET", f"{GAME_URL}94117", FakeResponse(500))

    with pytest.raises(HLTBError, match="500"):
        asyncio.run(client.search_by_id_async(94117))


def test_search_by_id_async_request_error():
    client, fake = make_client()
    fake.add("GET", f"{GAME_URL}94117", rnet_exceptions.RequestError("boom"))

    with pytest.raises(HLTBError):
        asyncio.run(client.search_by_id_async(94117))


def test_search_by_id_async_missing_next_data():
    client, fake = make_client()
    fake.add("GET", f"{GAME_URL}94117", FakeResponse(200, text="<html></html>"))

    with pytest.raises(HLTBError, match="__NEXT_DATA__"):
        asyncio.run(client.search_by_id_async(94117))


def test_search_by_id_async_invalid_next_data_json():
    client, fake = make_client()
    html = '<script id="__NEXT_DATA__">{broken json</script>'
    fake.add("GET", f"{GAME_URL}94117", FakeResponse(200, text=html))

    with pytest.raises(HLTBError):
        asyncio.run(client.search_by_id_async(94117))


def test_search_by_id_async_missing_game_payload():
    client, fake = make_client()
    html = '<script id="__NEXT_DATA__">{"props": {"pageProps": {}}}</script>'
    fake.add("GET", f"{GAME_URL}94117", FakeResponse(200, text=html))

    with pytest.raises(HLTBError):
        asyncio.run(client.search_by_id_async(94117))


def test_search_by_id_sync_wraps_async():
    client, fake = make_client()
    fake.add("GET", f"{GAME_URL}94117", FakeResponse(200, text=game_page_html(search_hit(94117, "Citizen Sleeper"))))

    entry = client.search_by_id(94117)

    assert entry.game_name == "Citizen Sleeper"


def test_extract_game_record_edge_cases():
    assert HLTBClient._extract_game_record(None) is None
    assert HLTBClient._extract_game_record("nope") is None
    assert HLTBClient._extract_game_record({}) is None
    assert HLTBClient._extract_game_record({"props": {"pageProps": {"game": {"data": {"game": []}}}}}) is None
    assert HLTBClient._extract_game_record({"props": {"pageProps": {"game": {"data": {"game": ["x"]}}}}}) is None
    legacy_list = {"props": {"pageProps": {"game": {"data": {"game": {"game_id": 1}}}}}}
    assert HLTBClient._extract_game_record(legacy_list) == {"game_id": 1}
    legacy_dict = {"props": {"pageProps": {"game": {"data": {"game_id": 2}}}}}
    assert HLTBClient._extract_game_record(legacy_dict) == {"game_id": 2}
    other_dict = {"props": {"pageProps": {"game": {"data": {"foo": "bar"}}}}}
    assert HLTBClient._extract_game_record(other_dict) is None


def test_context_managers_return_client():
    client, _ = make_client()

    with client as entered:
        assert entered is client

    async def use_async() -> HLTBClient:
        async with client as entered_async:
            return entered_async

    assert asyncio.run(use_async()) is client
