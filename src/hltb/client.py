import asyncio
import json
import time
from types import TracebackType

from rnet import Client, Response
from rnet import exceptions as rnet_exceptions
from selectolax.parser import HTMLParser

from hltb.exceptions import APIScrapingError, GameNotFoundError, HLTBError
from hltb.models import HowLongToBeatEntry


class HLTBClient:
    """Unofficial synchronous and asynchronous client for HowLongToBeat.com."""

    BASE_URL = "https://howlongtobeat.com/"
    SEARCH_INIT_ENDPOINT = "api/search/site/init"
    SEARCH_ENDPOINT = "api/search/site"

    DEFAULT_HEADERS = {
        "accept": "*/*",
        "accept-language": "en-US,en;q=0.9,es;q=0.8,es-419;q=0.7",
        "cache-control": "no-cache",
        "content-type": "application/json",
        "origin": "https://howlongtobeat.com",
        "pragma": "no-cache",
        "priority": "u=1, i",
        "referer": "https://howlongtobeat.com/",
        "sec-ch-ua": '"Not)A;Brand";v="8", "Chromium";v="138", "Microsoft Edge";v="138"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"macOS"',
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
        "user-agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36 Edg/138.0.0.0"
        ),
    }

    def __init__(self, async_client: Client | None = None) -> None:
        """Initialize the client, optionally injecting a pre-configured rnet Client."""
        self._async_client = async_client or Client(default_headers=self.DEFAULT_HEADERS)
        self._auth_token: str | None = None

    def __enter__(self) -> "HLTBClient":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        return None

    async def __aenter__(self) -> "HLTBClient":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        return None

    def _build_search_payload(self, game_name: str) -> dict[str, object]:
        """Build the JSON payload expected by the HLTB site search endpoint."""
        return {
            "searchType": "games",
            "searchTerms": game_name.split(),
            "searchPage": 1,
            "size": 20,
            "searchOptions": {
                "games": {
                    "userId": 0,
                    "platform": "",
                    "sortCategory": "popular",
                    "rangeCategory": "main",
                    "rangeTime": {"min": 0, "max": 0},
                    "gameplay": {"perspective": "", "flow": "", "genre": ""},
                    "modifier": "",
                },
                "users": {"sortCategory": "postcount"},
                "lists": {"sortCategory": "follows"},
                "filter": "",
                "sort": 0,
                "randomizer": 0,
            },
            "useCache": True,
        }

    async def _fetch_auth_token(self) -> str:
        """Request and cache a fresh HLTB search token."""
        url = f"{self.BASE_URL}{self.SEARCH_INIT_ENDPOINT}?t={int(time.time() * 1000)}"
        try:
            response = await self._async_client.get(url)
        except rnet_exceptions.RequestError as exc:
            raise HLTBError(f"HTTP error while requesting HLTB search token: {exc}") from exc

        status = int(str(response.status_code))
        if status >= 400:
            raise HLTBError(f"HTTP error while requesting HLTB search token: {status}")

        try:
            data = await response.json()
        except (TypeError, ValueError) as exc:
            raise APIScrapingError(f"Failed to parse HLTB search token response: {exc}") from exc

        token = data.get("token") if isinstance(data, dict) else None
        if not isinstance(token, str) or not token:
            raise APIScrapingError("HLTB search token is missing from the init response.")
        self._auth_token = token
        return token

    async def _post_search(self, token: str, payload: dict[str, object]) -> Response:
        headers = {**self.DEFAULT_HEADERS, "x-auth-token": token}
        return await self._async_client.post(
            f"{self.BASE_URL}{self.SEARCH_ENDPOINT}",
            json=payload,
            headers=headers,
        )

    async def search_async(self, game_name: str) -> list[HowLongToBeatEntry]:
        """Search for a game by name; results are sorted by similarity, descending."""
        payload = self._build_search_payload(game_name)
        token = self._auth_token or await self._fetch_auth_token()

        try:
            response = await self._post_search(token, payload)
        except rnet_exceptions.RequestError as exc:
            raise HLTBError(f"HTTP error during search for '{game_name}': {exc}") from exc

        status = int(str(response.status_code))
        if status == 403:
            token = await self._fetch_auth_token()
            try:
                response = await self._post_search(token, payload)
            except rnet_exceptions.RequestError as exc:
                raise HLTBError(f"HTTP error during search for '{game_name}': {exc}") from exc
            status = int(str(response.status_code))

        if status == 429:
            raise HLTBError("HLTB rate limit reached (HTTP 429); wait before retrying.")
        if status >= 400:
            raise HLTBError(f"HTTP error during search for '{game_name}': {status}")

        try:
            data = await response.json()
        except (TypeError, ValueError) as exc:
            raise HLTBError(f"Failed to parse JSON response for '{game_name}': {exc}") from exc

        items = data.get("data", []) if isinstance(data, dict) else []
        entries = [
            HowLongToBeatEntry.model_validate(item, context={"search_term": game_name})
            for item in items
            if isinstance(item, dict)
        ]
        entries.sort(key=lambda entry: entry.similarity, reverse=True)
        return entries

    def search(self, game_name: str) -> list[HowLongToBeatEntry]:
        """Synchronous wrapper for `search_async`."""
        return asyncio.run(self.search_async(game_name))

    async def search_by_id_async(self, game_id: int) -> HowLongToBeatEntry:
        """Fetch a game by its HowLongToBeat ID."""
        try:
            response = await self._async_client.get(f"{self.BASE_URL}game/{game_id}")
        except rnet_exceptions.RequestError as exc:
            raise HLTBError(f"HTTP error while fetching game ID {game_id}: {exc}") from exc

        status = int(str(response.status_code))
        if status == 404:
            raise GameNotFoundError(f"No game found with ID {game_id}")
        if status >= 400:
            raise HLTBError(f"HTTP error while fetching game ID {game_id}: {status}")

        parser = HTMLParser(await response.text())
        script_node = parser.css_first("script#__NEXT_DATA__")
        if not script_node:
            raise HLTBError("Could not find __NEXT_DATA__ script tag in the page.")

        try:
            page_data = json.loads(script_node.text())
        except (TypeError, json.JSONDecodeError) as exc:
            raise HLTBError(f"Failed to parse JSON for game ID {game_id}: {exc}") from exc

        record = self._extract_game_record(page_data)
        if record is None:
            raise HLTBError(f"Game data not found in the page payload for game ID {game_id}.")
        return HowLongToBeatEntry.model_validate(record)

    def search_by_id(self, game_id: int) -> HowLongToBeatEntry:
        """Synchronous wrapper for `search_by_id_async`."""
        return asyncio.run(self.search_by_id_async(game_id))

    @staticmethod
    def _extract_game_record(page_data: object) -> dict[str, object] | None:
        """Extract the game record from Next.js page data (current list or legacy dict shape)."""
        if not isinstance(page_data, dict):
            return None
        props = page_data.get("props")
        page_props = props.get("pageProps") if isinstance(props, dict) else None
        game = page_props.get("game") if isinstance(page_props, dict) else None
        data = game.get("data") if isinstance(game, dict) else None
        records = data.get("game") if isinstance(data, dict) else None
        if isinstance(records, list):
            first = records[0] if records else None
            return first if isinstance(first, dict) else None
        if isinstance(records, dict):
            return records
        if isinstance(data, dict) and "game_id" in data:
            return data
        return None
