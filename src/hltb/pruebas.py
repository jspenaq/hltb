import asyncio

from rnet import Client


async def main() -> None:
    # Build a client
    headers = {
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
    client = Client(default_headers=headers)

    # Use the API you're already familiar with
    resp = await client.get("https://howlongtobeat.com/")

    # Print the response
    print(await resp.text())


if __name__ == "__main__":
    asyncio.run(main())
