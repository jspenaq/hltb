import asyncio
import json
import re
from types import TracebackType
from typing import List, Optional, Type

import rnet
from rnet import Client, BlockingClient
from rnet import exceptions as rnet_exceptions
from selectolax.parser import HTMLParser

# Assumes models.py and exceptions.py are in the same directory
from hltb.exceptions import HLTBError, GameNotFoundError, APIScrapingError
from hltb.models import HowLongToBeatEntry


class HLTBClient:
    """
    An unofficial client for HowLongToBeat.com.

    Provides a clean, modern interface for both synchronous and asynchronous
    operations, leveraging httpx, Pydantic, and selectolax for performance
    and reliability.
    """

    BASE_URL = "https://howlongtobeat.com/"
    # A more specific search endpoint that is less likely to change
    SEARCH_ENDPOINT = "api/seek"

    DEFAULT_HEADERS = {
        "accept": "*/*",
        "accept-language": "en-US,en;q=0.9,es;q=0.8,es-419;q=0.7",
        "cache-control": "no-cache",
        "content-type": "application/json",
        "origin": "https://howlongtobeat.com",
        "pragma": "no-cache",
        "priority": "u=1, i",
        "referer": "https://howlongtoBeat.com/",
        "sec-ch-ua": "\"Not)A;Brand\";v=\"8\", \"Chromium\";v=\"138\", \"Microsoft Edge\";v=\"138\"",
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": "\"macOS\"",
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
        "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36 Edg/138.0.0.0"
    }

    def __init__(self, client: Optional[BlockingClient] = None, async_client: Optional[Client] = None):
        """
        Initializes the HLTBClient.

        Args:
            client: An optional pre-configured httpx.Client for sync operations.
            async_client: An optional pre-configured httpx.AsyncClient for async operations.
        """
        self._client = client or BlockingClient(default_headers=self.DEFAULT_HEADERS)
        self._async_client = async_client or Client(default_headers=self.DEFAULT_HEADERS)

        # These will be scraped and cached on the first search call
        # self._api_key: Optional[str] = None
        self._api_key: Optional[str] = "6e17f7a193ef3188"

        # Use a lock to prevent race conditions during the initial API key scrape
        self._scrape_lock = asyncio.Lock()

    def __enter__(self) -> "HLTBClient":
        return self

    def __exit__(
        self,
        exc_type: Optional[Type[BaseException]],
        exc_val: Optional[BaseException],
        exc_tb: Optional[TracebackType],
    ) -> None:
        pass # rnet.BlockingClient does not have a close method

    async def __aenter__(self) -> "HLTBClient":
        return self

    async def __aexit__(
        self,
        exc_type: Optional[Type[BaseException]],
        exc_val: Optional[BaseException],
        exc_tb: Optional[TracebackType],
    ) -> None:
        pass # rnet.Client does not have an aclose method

    def _build_search_payload(self, game_name: str) -> dict:
        """Constructs the JSON payload for a search request."""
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

    async def _scrape_api_key_async(self) -> None:
        """Scrapes the HLTB homepage to find the dynamic API key needed for search."""
        async with self._scrape_lock:
            # Double-check if another coroutine already scraped the key while waiting for the lock
            if self._api_key is not None:
                return

            try:
                response = await self._async_client.get(self.BASE_URL)
                if int(str(response.status_code)) >= 400:
                    raise rnet_exceptions.RequestError(f"HTTP error: {response.status_code}")

                # Find the Next.js build manifest script
                parser = HTMLParser(await response.text())
                build_manifest_node = parser.css_first('script[src^="/_next/static/"][src$="_buildManifest.js"]')
                if not build_manifest_node or not build_manifest_node.attributes.get("src"):
                    raise APIScrapingError("Could not find the build manifest script on HLTB homepage.")

                # Extract the build ID from the script URL
                src_attr = build_manifest_node.attributes.get("src")
                if not src_attr:
                    raise APIScrapingError("Could not extract build ID from script URL (src attribute missing).")
                build_id_match = re.search(r"/_next/static/([^/]+)/", src_attr)
                if not build_id_match:
                    raise APIScrapingError("Could not extract build ID from script URL.")
                build_id = build_id_match.group(1)

                # The API key is the build ID
                self._api_key = build_id
            except rnet_exceptions.RequestError as e:
                raise HLTBError(f"HTTP error while scraping HLTB homepage: {e}") from e
            except Exception as e:
                raise APIScrapingError(f"An unexpected error occurred during API key scraping: {e}") from e

    def _scrape_api_key(self) -> None:
        """Synchronous version of the API key scraper."""
        # This is a simple way to run the async version from sync code.
        # For a library, this is generally acceptable.
        try:
            asyncio.run(self._scrape_api_key_async())
        except RuntimeError:
            # If an event loop is already running, create a new one
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(self._scrape_api_key_async())
            loop.close()

    async def search_async(self, game_name: str) -> List[HowLongToBeatEntry]:
        """
        Asynchronously searches for a game by name.

        Args:
            game_name: The name of the game to search for.

        Returns:
            A list of HowLongToBeatEntry objects, sorted by similarity.

        Raises:
            HLTBError: If the search request fails.
            APIScrapingError: If the API key cannot be scraped.
        """
        if not self._api_key:
            await self._scrape_api_key_async()

        # headers = {"content-type": "application/json"}
        payload = self._build_search_payload(game_name)

        # The search URL is now dynamic using the scraped build ID as a key
        search_url = f"{self.BASE_URL}{self.SEARCH_ENDPOINT}/{self._api_key}"

        try:
            response = await self._async_client.post(search_url, json=payload)
            if int(str(response.status_code)) >= 400:
                raise rnet_exceptions.RequestError(f"HTTP error: {response.status_code}")

            data = await response.json()
            entries = [HowLongToBeatEntry.model_validate(game_data) for game_data in data.get("data", [])]

            # Sort by similarity score, descending
            entries.sort(key=lambda x: x.similarity, reverse=True)
            return entries
        except rnet_exceptions.RequestError as e:
            raise HLTBError(f"HTTP error during search for '{game_name}': {e}") from e
        except (json.JSONDecodeError, TypeError) as e:
            raise HLTBError(f"Failed to parse JSON response for '{game_name}': {e}") from e

    def search(self, game_name: str) -> List[HowLongToBeatEntry]:
        """
        Synchronously searches for a game by name.

        Args:
            game_name: The name of the game to search for.

        Returns:
            A list of HowLongToBeatEntry objects, sorted by similarity.
        """
        # A simple way to run the async version from a sync context
        return asyncio.run(self.search_async(game_name))

    async def search_by_id_async(self, game_id: int) -> Optional[HowLongToBeatEntry]:
        """
        Asynchronously fetches a game by its unique HowLongToBeat ID.
        This is the most efficient way to get a game's data.

        Args:
            game_id: The unique ID of the game.

        Returns:
            A HowLongToBeatEntry object if found, otherwise None.

        Raises:
            GameNotFoundError: If a game with the specified ID does not exist (404).
            HLTBError: For other HTTP errors or parsing failures.
        """
        try:
            response = await self._async_client.get(f"{self.BASE_URL}game/{game_id}")
            if int(str(response.status_code)) >= 400:
                if int(str(response.status_code)) == 404:
                    raise GameNotFoundError(f"No game found with ID {game_id}")
                raise rnet_exceptions.RequestError(f"HTTP error: {int(str(response.status_code))}")

            parser = HTMLParser(await response.text())
            # Find the embedded JSON data within the Next.js page props script
            script_node = parser.css_first("script#__NEXT_DATA__")
            if not script_node:
                raise HLTBError("Could not find __NEXT_DATA__ script tag in the page.")

            json_data = json.loads(script_node.text())
            game_data = json_data.get("props", {}).get("pageProps", {}).get("game", {}).get("data")

            if not game_data:
                raise HLTBError("Game data not found in the expected JSON structure.")

            return HowLongToBeatEntry.model_validate(game_data)

        except rnet_exceptions.RequestError as e:
            raise HLTBError(f"HTTP error while fetching game ID {game_id}: {e}") from e
        except (json.JSONDecodeError, TypeError) as e:
            raise HLTBError(f"Failed to parse JSON for game ID {game_id}: {e}") from e

    def search_by_id(self, game_id: int) -> Optional[HowLongToBeatEntry]:
        """
        Synchronously fetches a game by its unique HowLongToBeat ID.

        Args:
            game_id: The unique ID of the game.

        Returns:
            A HowLongToBeatEntry object if found, otherwise None.
        """
        return asyncio.run(self.search_by_id_async(game_id))


if __name__ == "__main__":
    # This block will only run when the script is executed directly
    # It serves as a simple demonstration of the client's capabilities.

    print("HLTBClient Example Usage")

    def run_sync_examples():
        """Demonstrates the synchronous functionality of the HLTBClient."""
        print("--- Running Synchronous Examples ---")
        # Using the client as a context manager ensures resources are cleaned up
        with HLTBClient() as client:
            # --- Example 1: Basic Search ---
            print("\n1. Searching for 'Elden Ring'...")
            try:
                results = client.search("Elden Ring")
                if results:
                    # The list is already sorted by similarity, so the first result is the best match
                    best_match = results[0]
                    print(f"   Best Match: {best_match.game_name} (ID: {best_match.game_id})")
                    print(f"   Similarity: {best_match.similarity:.2f}")
                    print(f"   Main Story: {best_match.main_story} hours")
                    print(f"   Web Link: {best_match.game_web_link}")
                else:
                    print("   No results found.")
            except HLTBError as e:
                print(f"   An error occurred: {e}")

            # --- Example 2: Search by ID ---
            print("\n2. Searching for game with ID 10270 (The Witcher 3)...")
            try:
                witcher_3 = client.search_by_id(10270)
                if witcher_3:
                    print(f"   Found: {witcher_3.game_name}")
                    print(f"   Developer: {witcher_3.profile_dev}")
                    print(f"   Completionist: {witcher_3.completionist} hours")
                else:
                    # This case is unlikely with search_by_id unless the ID is invalid
                    print("   Game not found by ID.")
            except GameNotFoundError:
                print("   Game with ID 10270 not found.")
            except HLTBError as e:
                print(f"   An error occurred: {e}")

            # --- Example 3: Handling a Game Not Found by ID ---
            print("\n3. Searching for a non-existent game ID (999999)...")
            try:
                client.search_by_id(999999)
            except GameNotFoundError as e:
                print(f"   Successfully caught expected error: {e}")
            except HLTBError as e:
                print(f"   An unexpected error occurred: {e}")

            # --- Example 4: Searching for a game with no results ---
            print("\n4. Searching for a gibberish game name ('asdfghjkl')...")
            try:
                results = client.search("asdfghjkl")
                if not results:
                    print("   Successfully received an empty list for a non-existent game.")
                else:
                    print(f"   Unexpectedly found {len(results)} results.")
            except HLTBError as e:
                print(f"   An error occurred: {e}")


    async def run_async_examples():
        """Demonstrates the asynchronous functionality of the HLTBClient."""
        print("\n\n--- Running Asynchronous Examples ---")
        # Using the async client as an async context manager
        async with HLTBClient() as client:
            # --- Example 1: Concurrent Searches ---
            print("\n1. Searching for 'Celeste' and 'Hades' concurrently...")
            try:
                # Use asyncio.gather to run multiple awaitables at once
                celeste_results, hades_results = await asyncio.gather(
                    client.search_async("Celeste"),
                    client.search_async("Hades")
                )

                if celeste_results:
                    print(f"   Found 'Celeste': {celeste_results[0].game_name} ({celeste_results[0].main_extra} hours Main+Extra)")
                if hades_results:
                    print(f"   Found 'Hades': {hades_results[0].game_name} ({hades_results[0].all_styles} hours All Styles)")

            except HLTBError as e:
                print(f"   An error occurred during concurrent search: {e}")

            # --- Example 2: Concurrent Search by ID ---
            print("\n2. Searching for multiple game IDs concurrently...")
            try:
                # IDs for 'Cyberpunk 2077' and 'Stardew Valley'
                games = await asyncio.gather(
                    client.search_by_id_async(2127), # Cyberpunk
                    client.search_by_id_async(9335), # Stardew Valley
                    # Also test a non-existent ID within gather
                    client.search_by_id_async(999999),
                    return_exceptions=True  # This prevents one failure from stopping all tasks
                )

                for game in games:
                    if isinstance(game, HowLongToBeatEntry):
                        print(f"   Successfully fetched: {game.game_name}")
                    elif isinstance(game, GameNotFoundError):
                        print(f"   Successfully caught expected error: {game}")
                    elif isinstance(game, Exception):
                        print(f"   An unexpected error occurred: {game}")

            except HLTBError as e:
                print(f"   An error occurred during concurrent ID search: {e}")


    # Run the synchronous examples
    run_sync_examples()

    # Run the asynchronous examples using asyncio.run()
    # This creates and manages the event loop for us.
    # asyncio.run(run_async_examples())
