import requests

url = "https://howlongtobeat.com/api/seek/6e17f7a193ef3188"

payload = {
    "searchType": "games",
    "searchTerms": ["Elden", "Ring"],
    "searchPage": 1,
    "size": 20,
    "searchOptions": {
        "games": {
            "userId": 0,
            "platform": "",
            "sortCategory": "popular",
            "rangeCategory": "main",
            "rangeTime": {
                "min": None,
                "max": None,
            },
            "gameplay": {
                "perspective": "",
                "flow": "",
                "genre": "",
                "difficulty": "",
            },
            "rangeYear": {
                "min": "",
                "max": "",
            },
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

response = requests.post(url, json=payload, headers=headers, timeout=30)

print(response.json())
