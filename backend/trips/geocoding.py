"""Place search through Photon (OpenStreetMap data)."""

import requests
from django.conf import settings
from django.core.cache import cache

from .errors import UpstreamError
from .http import TIMEOUT, session

NORTH_AMERICA = "-170,14,-50,72"
CACHE_SECONDS = 24 * 3600


def _label(properties: dict) -> str:
    street = " ".join(filter(None, (properties.get("housenumber"), properties.get("street"))))
    region = [properties.get("city") or properties.get("county"), properties.get("state")]
    if properties.get("countrycode") != "US":
        region.append(properties.get("country"))
    parts = [properties.get("name"), street, *region]
    return ", ".join(dict.fromkeys(part for part in parts if part))


def search(query: str, limit: int = 5) -> list[dict]:
    key = "geo:" + query.casefold().encode().hex()[:200]
    if (cached := cache.get(key)) is not None:
        return cached
    try:
        response = session.get(
            f"{settings.PHOTON_URL}/api/",
            params={"q": query, "limit": limit * 2, "lang": "en", "bbox": NORTH_AMERICA},
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        features = response.json()["features"]
    except (requests.RequestException, ValueError, KeyError) as exc:
        raise UpstreamError("Place search is not responding. Please try again.") from exc
    places: dict[str, dict] = {}
    for feature in features:
        lon, lat = feature["geometry"]["coordinates"]
        label = _label(feature["properties"])
        places.setdefault(label, {"label": label, "lat": round(lat, 5), "lon": round(lon, 5)})
    results = list(places.values())[:limit]
    cache.set(key, results, CACHE_SECONDS)
    return results
