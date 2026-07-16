"""Fetch Douban Top 250 movie data from the local JSON API.

Replaces the old BeautifulSoup scraper: the data source is now a single
JSON endpoint that returns all movies (reviews included) in one payload.
"""

import asyncio
import os
from urllib.parse import urljoin

import httpx

from database import insert_movie, get_existing_urls

API_URL = "http://192.168.30.138:8000/api/movies/all"

TIMEOUT = 15.0
RETRIES = 2
RETRY_BACKOFF = 1.0  # seconds, doubled per retry

_progress = {"page": 0, "phase": "idle", "detail_done": 0, "detail_total": 0}


def get_progress() -> dict:
    return dict(_progress)


def _set_progress(page: int, phase: str) -> None:
    _progress["page"] = page
    _progress["phase"] = phase
    _progress["detail_done"] = 0
    _progress["detail_total"] = 0


async def _fetch_items() -> list[dict] | None:
    """Fetch the movie list from the API. Returns None on unrecoverable failure."""
    url = os.getenv("MOVIES_API_URL", API_URL)
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        for attempt in range(RETRIES + 1):
            try:
                resp = await client.get(url)
                resp.raise_for_status()
                data = resp.json()
                items = data.get("items")
                if not isinstance(items, list):
                    raise ValueError("unexpected payload: missing 'items' list")
                return items
            except Exception as exc:
                print(f"[crawler] fetch attempt {attempt + 1} failed: {exc}")
                if attempt < RETRIES:
                    await asyncio.sleep(RETRY_BACKOFF * (2 ** attempt))
    return None


def _map_item(item: dict, api_url: str) -> dict:
    """Map an API item to the movie dict expected by insert_movie."""
    detail_url = item.get("source_url") or f"douban://{item.get('douban_id', '')}"

    cast = [
        name.strip()
        for name in (item.get("actors") or "").split(",")
        if name.strip()
    ]
    # The API mixes separators ("剧情 犯罪" and "剧情,犯罪"); handle both.
    genres = (item.get("genres") or "").replace(",", " ").replace("，", " ").split()

    short_reviews = [
        {"author": r.get("author", ""), "content": r.get("content", "")}
        for r in (item.get("reviews") or [])[:5]
    ]

    # Normalize relative poster paths (e.g. "/static/posters/x.svg") to
    # absolute URLs so a frontend on a different origin can load them.
    poster = item.get("poster") or item.get("cover") or ""
    if poster.startswith("/"):
        poster = urljoin(api_url, poster)

    return {
        "rank": int(item.get("rank", 0)),
        "title": item.get("title", ""),
        "detail_url": detail_url,
        "rating": float(item.get("rate", 0.0)),
        "rating_count": int(item.get("vote_count") or 0),
        "cast": cast,
        "release_date": item.get("release_date") or item.get("year") or "",
        "genres": genres,
        "short_reviews": short_reviews,
        "poster_url": poster,
    }


async def crawl_top250() -> dict:
    """Fetch all movies from the JSON API and insert new ones into the DB.

    Returns {"total": int, "new": int, "movies": list[dict]}.
    Never raises: on unrecoverable fetch failure returns an empty result
    and leaves the progress phase as the status channel.
    """
    _set_progress(page=1, phase="list")

    items = await _fetch_items()
    if items is None:
        _set_progress(page=0, phase="done")
        return {"total": 0, "new": 0, "movies": []}

    existing = get_existing_urls()
    api_url = os.getenv("MOVIES_API_URL", API_URL)
    movies: list[dict] = []
    new_count = 0

    for item in items:
        try:
            movie = _map_item(item, api_url)
            if movie["detail_url"] in existing:
                continue
            if insert_movie(movie):
                new_count += 1
                movies.append(movie)
        except Exception as exc:
            print(f"[crawler] skipping malformed item: {exc}")

    _set_progress(page=1, phase="done")
    return {"total": len(items), "new": new_count, "movies": movies}
