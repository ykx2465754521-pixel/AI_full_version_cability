import asyncio
import re
import httpx
from bs4 import BeautifulSoup
from database import insert_movie, get_existing_urls, update_movie_reviews

_progress = {"page": 0, "phase": "idle", "detail_done": 0, "detail_total": 0}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

BASE_URL = "https://movie.douban.com/top250"


def get_progress() -> dict:
    return dict(_progress)


def _parse_list_page(html: str) -> list[dict]:
    """Parse a Douban Top 250 list page, return list of movie dicts."""
    soup = BeautifulSoup(html, "html.parser")
    movies = []
    items = soup.select(".grid_view .item")
    for item in items:
        try:
            # Rank
            rank_el = item.select_one(".pic em")
            rank = int(rank_el.text.strip()) if rank_el else 0

            # Poster
            poster_el = item.select_one(".pic img")
            poster_url = poster_el.get("src", "") if poster_el else ""

            # Title and detail URL
            hd = item.select_one(".hd")
            title_el = hd.select_one(".title") if hd else None
            title = title_el.text.strip() if title_el else ""
            link_el = hd.select_one("a") if hd else None
            detail_url = link_el.get("href", "") if link_el else ""

            # Rating
            rating_el = item.select_one(".rating_num")
            rating = float(rating_el.text.strip()) if rating_el else 0.0

            # Rating count: the last span in .star holds "NNN人评价"
            star_spans = item.select(".star span")
            rating_count = 0
            if star_spans:
                count_text = star_spans[-1].text.strip()
                match = re.search(r"(\d+)", count_text)
                if match:
                    rating_count = int(match.group(1))

            # Info line: director, cast, year, country, genres
            bd = item.select_one(".bd")
            info_text = ""
            if bd:
                p_el = bd.select_one("p")
                if p_el:
                    info_text = p_el.get_text("\n", strip=True)

            # Parse cast
            cast = []
            cast_match = re.search(r"主演:\s*(.+?)(?:\n|$)", info_text)
            if cast_match:
                cast = [c.strip() for c in cast_match.group(1).split("/")]

            # Parse release_date (year + optional country)
            release_date = ""
            year_match = re.search(r"(\d{4})", info_text)
            if year_match:
                release_date = year_match.group(1)

            # Parse genres from the last part of info_text
            # Last line format: "1994 / 美国 / 犯罪 剧情" — year / country / genres
            genres = []
            parts = info_text.split("\n")
            if parts:
                last_line = parts[-1].strip()
                segments = [s.strip() for s in last_line.split("/")]
                if len(segments) >= 3:
                    # genres are everything after year and country, split on whitespace
                    genres = [g for seg in segments[2:] for g in seg.split() if g]
                elif segments:
                    genres = [g for g in segments[-1].split() if g]

            movies.append({
                "rank": rank,
                "title": title,
                "detail_url": detail_url,
                "rating": rating,
                "rating_count": rating_count,
                "cast": cast,
                "release_date": release_date,
                "genres": genres,
                "poster_url": poster_url,
                "short_reviews": [],
            })
        except Exception:
            continue
    return movies


def _parse_detail_page(html: str) -> list[dict]:
    """Parse a movie detail page, extract 5 short reviews."""
    soup = BeautifulSoup(html, "html.parser")
    reviews = []
    comment_items = soup.select(".comment-item")
    for item in comment_items[:5]:
        try:
            author_el = item.select_one(".comment-info a")
            author = author_el.text.strip() if author_el else "匿名"
            content_el = item.select_one(".comment-content .short")
            if not content_el:
                content_el = item.select_one(".comment-content")
            content = content_el.text.strip() if content_el else ""
            if content:
                reviews.append({"author": author, "content": content})
        except Exception:
            continue
    return reviews


async def _fetch(session: httpx.AsyncClient, url: str) -> str | None:
    """Fetch a URL with retries, return text or None on failure."""
    for attempt in range(3):
        try:
            resp = await session.get(url, timeout=15.0)
            if resp.status_code == 200:
                return resp.text
            elif resp.status_code in (403, 429):
                await asyncio.sleep(5 * (attempt + 1))
            else:
                return None
        except Exception:
            await asyncio.sleep(2 * (attempt + 1))
    return None


async def crawl_top250() -> dict:
    global _progress
    _progress = {"page": 0, "phase": "list", "detail_done": 0, "detail_total": 0}
    existing_urls = get_existing_urls()

    async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True) as session:
        # Phase 1: scrape list pages
        all_movies = []
        for page in range(10):
            _progress["page"] = page + 1
            url = f"{BASE_URL}?start={page * 25}&filter="
            html = await _fetch(session, url)
            if html:
                page_movies = _parse_list_page(html)
                all_movies.extend(page_movies)
            await asyncio.sleep(2)

        # Insert movies from list pages (without reviews yet)
        new_movies = []
        for m in all_movies:
            if m["detail_url"] not in existing_urls:
                insert_movie(m)
                new_movies.append(m)

        # Phase 2: scrape detail pages for short reviews (only new movies)
        _progress["phase"] = "reviews"
        _progress["detail_total"] = len(new_movies)
        _progress["detail_done"] = 0

        sem = asyncio.Semaphore(5)

        async def fetch_reviews(movie: dict):
            async with sem:
                try:
                    html = await _fetch(session, movie["detail_url"])
                    if html:
                        reviews = _parse_detail_page(html)
                        movie["short_reviews"] = reviews
                        # Update the DB record with reviews
                        update_movie_reviews(movie["detail_url"], reviews)
                except Exception:
                    pass
                _progress["detail_done"] += 1
                await asyncio.sleep(2)

        if new_movies:
            await asyncio.gather(*[fetch_reviews(m) for m in new_movies])

    _progress["phase"] = "done"
    return {
        "total": len(all_movies),
        "new": len(new_movies),
        "movies": all_movies,
    }
