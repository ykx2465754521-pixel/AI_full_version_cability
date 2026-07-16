# 豆瓣电影 Top 250 爬虫 & AI 分析系统 — 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a full-stack web app that crawls Douban Movie Top 250, stores data in SQLite, displays movie cards, and integrates Dify AI for statistical analysis with ECharts visualization.

**Architecture:** FastAPI backend with modular Python files (crawler, database, dify_client, api), serving a vanilla HTML/CSS/JS frontend. Async httpx for crawling and Dify calls. SQLite for persistence.

**Tech Stack:** Python 3.10+, FastAPI, httpx, BeautifulSoup4, SQLite, ECharts (CDN), vanilla JS

## Global Constraints

- FastAPI >= 0.100.0, uvicorn[standard] >= 0.23.0, httpx >= 0.24.0, beautifulsoup4 >= 4.12.0
- SQLite database file `douban.db` at project root, auto-created on startup
- Dify credentials via env vars `DIFY_API_URL` and `DIFY_API_KEY`; AI features degrade gracefully if unset
- Crawl interval 2-3 seconds between requests, User-Agent header required
- API responses < 200ms (excluding Dify calls); Dify timeout 30s
- Modern browser support: Chrome/Firefox/Safari/Edge latest 2 major versions
- All user-facing text in Chinese

---

## File Map

| File | Responsibility |
|------|---------------|
| `requirements.txt` | Python dependencies |
| `database.py` | SQLite schema init, CRUD for movies and analysis_results |
| `crawler.py` | Async Douban Top 250 scraper (list pages + detail pages for reviews) |
| `dify_client.py` | Dify API proxy — send movie data, parse response |
| `api.py` | FastAPI router: 6 endpoints for crawl, movies, analysis |
| `app.py` | FastAPI app entry point, mount router + static files, DB init on startup |
| `static/index.html` | Page structure: header, card grid, dashboard panel |
| `static/style.css` | Warm glassmorphism theme, responsive grid, animations |
| `static/app.js` | Fetch API calls, card rendering, ECharts initialization, filters |

---

### Task 1: Project scaffolding

**Files:**
- Create: `requirements.txt`
- Create: `.gitignore`

**Interfaces:**
- Consumes: nothing
- Produces: `requirements.txt` with pinned deps, `.gitignore` for Python project

- [ ] **Step 1: Write requirements.txt**

```txt
fastapi>=0.100.0
uvicorn[standard]>=0.23.0
httpx>=0.24.0
beautifulsoup4>=4.12.0
```

- [ ] **Step 2: Write .gitignore**

```gitignore
__pycache__/
*.pyc
douban.db
.env
.venv/
venv/
```

- [ ] **Step 3: Install dependencies**

Run: `pip install -r requirements.txt`
Expected: all 4 packages install without error.

- [ ] **Step 4: Commit**

```bash
git add requirements.txt .gitignore
git commit -m "chore: add project scaffolding with dependencies

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 2: Database module

**Files:**
- Create: `database.py`

**Interfaces:**
- Consumes: nothing (standalone module)
- Produces:
  - `init_db()` → None (creates tables if not exist)
  - `insert_movie(movie: dict) -> bool` (True = inserted, False = already exists)
  - `get_all_movies() -> list[dict]` (each dict has keys: id, rank, title, detail_url, rating, rating_count, cast, release_date, genres, short_reviews, poster_url, created_at, has_analysis)
  - `get_movie(movie_id: int) -> dict | None`
  - `save_analysis(movie_id: int, stats: dict, insights: dict) -> None`
  - `get_analysis(movie_id: int) -> dict | None` (keys: id, movie_id, stats, insights, created_at)
  - `get_all_analysis() -> list[dict]`
  - `get_existing_urls() -> set[str]`
  - `get_movie_count() -> int`

- [ ] **Step 1: Write database.py**

```python
import sqlite3
import json
from datetime import datetime

DB_PATH = "douban.db"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS movies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rank INTEGER NOT NULL,
            title TEXT NOT NULL,
            detail_url TEXT NOT NULL UNIQUE,
            rating REAL,
            rating_count INTEGER DEFAULT 0,
            cast TEXT DEFAULT '[]',
            release_date TEXT,
            genres TEXT DEFAULT '[]',
            short_reviews TEXT DEFAULT '[]',
            poster_url TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS analysis_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            movie_id INTEGER NOT NULL UNIQUE,
            stats TEXT DEFAULT '{}',
            insights TEXT DEFAULT '{}',
            created_at TEXT NOT NULL,
            FOREIGN KEY (movie_id) REFERENCES movies(id)
        );
    """)
    conn.commit()
    conn.close()


def insert_movie(movie: dict) -> bool:
    conn = get_db()
    try:
        conn.execute("""
            INSERT OR IGNORE INTO movies
            (rank, title, detail_url, rating, rating_count, cast,
             release_date, genres, short_reviews, poster_url, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            movie["rank"],
            movie["title"],
            movie["detail_url"],
            movie["rating"],
            movie.get("rating_count", 0),
            json.dumps(movie.get("cast", []), ensure_ascii=False),
            movie.get("release_date", ""),
            json.dumps(movie.get("genres", []), ensure_ascii=False),
            json.dumps(movie.get("short_reviews", []), ensure_ascii=False),
            movie.get("poster_url", ""),
            datetime.now().isoformat(),
        ))
        conn.commit()
        inserted = conn.total_changes > 0
        return inserted
    finally:
        conn.close()


def get_all_movies() -> list[dict]:
    conn = get_db()
    rows = conn.execute("""
        SELECT m.*, CASE WHEN a.id IS NOT NULL THEN 1 ELSE 0 END as has_analysis
        FROM movies m
        LEFT JOIN analysis_results a ON m.id = a.movie_id
        ORDER BY m.rank
    """).fetchall()
    conn.close()
    movies = []
    for row in rows:
        movies.append({
            "id": row["id"],
            "rank": row["rank"],
            "title": row["title"],
            "detail_url": row["detail_url"],
            "rating": row["rating"],
            "rating_count": row["rating_count"],
            "cast": json.loads(row["cast"]),
            "release_date": row["release_date"],
            "genres": json.loads(row["genres"]),
            "short_reviews": json.loads(row["short_reviews"]),
            "poster_url": row["poster_url"],
            "created_at": row["created_at"],
            "has_analysis": bool(row["has_analysis"]),
        })
    return movies


def get_movie(movie_id: int) -> dict | None:
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM movies WHERE id = ?", (movie_id,)
    ).fetchone()
    conn.close()
    if not row:
        return None
    return {
        "id": row["id"],
        "rank": row["rank"],
        "title": row["title"],
        "detail_url": row["detail_url"],
        "rating": row["rating"],
        "rating_count": row["rating_count"],
        "cast": json.loads(row["cast"]),
        "release_date": row["release_date"],
        "genres": json.loads(row["genres"]),
        "short_reviews": json.loads(row["short_reviews"]),
        "poster_url": row["poster_url"],
        "created_at": row["created_at"],
    }


def save_analysis(movie_id: int, stats: dict, insights: dict):
    conn = get_db()
    conn.execute("""
        INSERT INTO analysis_results (movie_id, stats, insights, created_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(movie_id)
        DO UPDATE SET stats=excluded.stats,
                      insights=excluded.insights,
                      created_at=excluded.created_at
    """, (
        movie_id,
        json.dumps(stats, ensure_ascii=False),
        json.dumps(insights, ensure_ascii=False),
        datetime.now().isoformat(),
    ))
    conn.commit()
    conn.close()


def get_analysis(movie_id: int) -> dict | None:
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM analysis_results WHERE movie_id = ?", (movie_id,)
    ).fetchone()
    conn.close()
    if not row:
        return None
    return {
        "id": row["id"],
        "movie_id": row["movie_id"],
        "stats": json.loads(row["stats"]),
        "insights": json.loads(row["insights"]),
        "created_at": row["created_at"],
    }


def get_all_analysis() -> list[dict]:
    conn = get_db()
    rows = conn.execute("SELECT * FROM analysis_results").fetchall()
    conn.close()
    results = []
    for row in rows:
        results.append({
            "id": row["id"],
            "movie_id": row["movie_id"],
            "stats": json.loads(row["stats"]),
            "insights": json.loads(row["insights"]),
            "created_at": row["created_at"],
        })
    return results


def get_existing_urls() -> set[str]:
    conn = get_db()
    rows = conn.execute("SELECT detail_url FROM movies").fetchall()
    conn.close()
    return {row["detail_url"] for row in rows}


def get_movie_count() -> int:
    conn = get_db()
    count = conn.execute("SELECT COUNT(*) FROM movies").fetchone()[0]
    conn.close()
    return count
```

- [ ] **Step 2: Verify the module imports cleanly**

Run: `python -c "from database import init_db; init_db(); print('DB initialized, movies:', database.get_movie_count())"`
Expected: `DB initialized, movies: 0`

- [ ] **Step 3: Quick smoke test — insert and retrieve**

Run:
```bash
python -c "
from database import init_db, insert_movie, get_all_movies
init_db()
insert_movie({'rank':1,'title':'Test','detail_url':'http://test.com','rating':9.0,'rating_count':1000,'cast':['A','B'],'release_date':'2020','genres':['Drama'],'short_reviews':[{'author':'x','content':'great'}],'poster_url':'http://img.com/1.jpg'})
movies = get_all_movies()
print(f'Count: {len(movies)}, Title: {movies[0][\"title\"]}, Cast: {movies[0][\"cast\"]}')
"
```
Expected: `Count: 1, Title: Test, Cast: ['A', 'B']`

- [ ] **Step 4: Test deduplication**

Run:
```bash
python -c "
from database import init_db, insert_movie, get_movie_count
init_db()
inserted = insert_movie({'rank':2,'title':'Test2','detail_url':'http://test.com','rating':8.0,'rating_count':500,'cast':[],'release_date':'2019','genres':[],'short_reviews':[],'poster_url':''})
print(f'Count: {get_movie_count()}, Inserted: {inserted}')
"
```
Expected: `Count: 1, Inserted: False` (same detail_url, ignored)

- [ ] **Step 5: Test analysis save and retrieve**

Run:
```bash
python -c "
from database import init_db, save_analysis, get_analysis, get_all_analysis
init_db()
save_analysis(1, {'score': 9.0}, {'sentiment': 'positive'})
a = get_analysis(1)
print(f'Stats: {a[\"stats\"]}, Insights: {a[\"insights\"]}')
print(f'Total analyses: {len(get_all_analysis())}')
"
```
Expected: `Stats: {'score': 9.0}, Insights: {'sentiment': 'positive'}` and `Total analyses: 1`

- [ ] **Step 6: Commit**

```bash
git add database.py
git commit -m "feat: add database module with SQLite schema and CRUD

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 3: Crawler module

**Files:**
- Create: `crawler.py`

**Interfaces:**
- Consumes: `database.insert_movie()`, `database.get_existing_urls()`
- Produces:
  - `async def crawl_top250() -> dict` — returns `{"total": int, "new": int, "movies": list[dict]}`; updates a module-level `_progress` dict readable via `get_progress() -> dict`
  - `get_progress() -> dict` — returns `{"page": int, "phase": "list"|"reviews"|"done"|"idle", "detail_done": int, "detail_total": int}`

**Design note:** The crawler runs in two phases:
1. List phase: scrape 10 pages (`?start=0,25,...,225`), 2s between pages. Extract title, rating, rating_count, detail_url, cast, release_date, genres, poster_url from the list HTML.
2. Reviews phase: visit each new movie's detail page to scrape 5 short reviews. Uses `asyncio.Semaphore(5)` for controlled concurrency, 2s delay per batch of 5.

- [ ] **Step 1: Write crawler.py**

```python
import asyncio
import re
import httpx
from bs4 import BeautifulSoup
from database import insert_movie, get_existing_urls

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

            # Rating count
            star = item.select_one(".star span")
            rating_count = 0
            if star:
                count_text = star.text.strip()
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
            genres = []
            parts = info_text.split("\n")
            if parts:
                last_part = parts[-1].strip()
                genre_candidates = [g.strip() for g in last_part.split("/")]
                genres = [
                    g for g in genre_candidates
                    if g and not re.match(r"^\d{4}$", g)
                    and not re.search(r"[一-鿿]{2,}(?:岛|国|亚|洲)", g)
                ]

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
                html = await _fetch(session, movie["detail_url"])
                if html:
                    reviews = _parse_detail_page(html)
                    movie["short_reviews"] = reviews
                    # Update the DB record with reviews
                    insert_movie(movie)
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
```

- [ ] **Step 2: Verify the module imports**

Run: `python -c "from crawler import get_progress; print(get_progress())"`
Expected: `{'page': 0, 'phase': 'idle', 'detail_done': 0, 'detail_total': 0}`

- [ ] **Step 3: Commit**

```bash
git add crawler.py
git commit -m "feat: add Douban Top 250 crawler with async list+detail scraping

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 4: Dify client module

**Files:**
- Create: `dify_client.py`

**Interfaces:**
- Consumes: env vars `DIFY_API_URL`, `DIFY_API_KEY`
- Produces:
  - `async def analyze_movie(movie_data: dict) -> dict` — returns `{"stats": dict, "insights": dict}` or raises `DifyError`
  - `class DifyError(Exception)` — raised on timeout, auth failure, or service unavailable

- [ ] **Step 1: Write dify_client.py**

```python
import os
import httpx


class DifyError(Exception):
    """Raised when Dify API call fails."""
    pass


async def analyze_movie(movie_data: dict) -> dict:
    """Send movie data to Dify for AI analysis. Returns stats and insights."""
    api_url = os.getenv("DIFY_API_URL")
    api_key = os.getenv("DIFY_API_KEY")

    if not api_url or not api_key:
        raise DifyError("Dify 未配置，请设置 DIFY_API_URL 和 DIFY_API_KEY 环境变量")

    # Build a concise prompt payload for Dify
    payload = {
        "inputs": {
            "title": movie_data.get("title", ""),
            "rating": str(movie_data.get("rating", "")),
            "rating_count": str(movie_data.get("rating_count", "")),
            "release_date": movie_data.get("release_date", ""),
            "genres": ", ".join(movie_data.get("genres", [])),
            "cast": ", ".join(movie_data.get("cast", [])[:5]),
            "short_reviews": "\n".join(
                f"{r['author']}: {r['content']}"
                for r in movie_data.get("short_reviews", [])
            ),
        },
        "response_mode": "blocking",
        "user": "douban-analyzer",
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            resp = await client.post(
                f"{api_url.rstrip('/')}/workflows/run",
                json=payload,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
            )
        except httpx.TimeoutException:
            raise DifyError("AI 分析超时，请稍后重试")
        except httpx.RequestError as e:
            raise DifyError(f"AI 服务连接失败: {e}")

    if resp.status_code == 401:
        raise DifyError("Dify API Key 无效，请检查配置")
    if resp.status_code >= 500:
        raise DifyError("AI 服务暂时不可用，请稍后重试")
    if resp.status_code != 200:
        raise DifyError(f"AI 分析请求失败 (HTTP {resp.status_code})")

    data = resp.json()
    # Dify workflow returns outputs in data.outputs.text or data.data.outputs
    outputs = data.get("data", {}).get("outputs", {}) or data.get("outputs", {})

    # Try to parse the text output as JSON; fall back to wrapping as insights
    raw_text = outputs.get("text", "") or data.get("answer", "")
    try:
        import json
        result = json.loads(raw_text)
        stats = result.get("stats", {})
        insights = result.get("insights", {})
        if not stats and not insights:
            # If the JSON doesn't have expected keys, treat whole thing as insights
            insights = result
    except (json.JSONDecodeError, TypeError):
        # Plain text response — wrap as insights
        stats = {}
        insights = {"analysis": raw_text}

    return {"stats": stats, "insights": insights}
```

- [ ] **Step 2: Verify import**

Run: `python -c "from dify_client import analyze_movie, DifyError; print('Dify client ready')"`
Expected: `Dify client ready`

- [ ] **Step 3: Commit**

```bash
git add dify_client.py
git commit -m "feat: add Dify AI analysis client with error handling

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 5: API routes

**Files:**
- Create: `api.py`

**Interfaces:**
- Consumes: `database.*`, `crawler.crawl_top250()`, `crawler.get_progress()`, `dify_client.analyze_movie()`, `dify_client.DifyError`
- Produces: FastAPI `APIRouter` named `router` with 6 endpoints

- [ ] **Step 1: Write api.py**

```python
import asyncio
from fastapi import APIRouter, HTTPException
from database import (
    get_all_movies, get_movie, get_analysis,
    save_analysis, get_all_analysis, get_movie_count,
)
from crawler import crawl_top250, get_progress
from dify_client import analyze_movie, DifyError

router = APIRouter(prefix="/api")

_crawl_task: asyncio.Task | None = None


@router.get("/movies")
def api_get_movies():
    """Return all movies with has_analysis flag."""
    movies = get_all_movies()
    analyzed_count = sum(1 for m in movies if m["has_analysis"])
    return {
        "movies": movies,
        "total": len(movies),
        "analyzed": analyzed_count,
    }


@router.post("/crawl")
async def api_start_crawl():
    """Trigger a background crawl. Returns immediately with status."""
    global _crawl_task
    existing = get_movie_count()
    if _crawl_task and not _crawl_task.done():
        return {"status": "already_running", "existing": existing}
    _crawl_task = asyncio.create_task(crawl_top250())
    return {"status": "started", "existing": existing}


@router.get("/crawl/status")
def api_crawl_status():
    """Poll crawl progress."""
    global _crawl_task
    progress = get_progress()
    is_running = _crawl_task is not None and not _crawl_task.done()
    return {**progress, "running": is_running}


@router.post("/analyze/{movie_id}")
async def api_analyze_movie(movie_id: int):
    """Run Dify AI analysis for a single movie."""
    # Check cache first
    cached = get_analysis(movie_id)
    if cached:
        return {"cached": True, **cached}

    movie = get_movie(movie_id)
    if not movie:
        raise HTTPException(status_code=404, detail="电影不存在")

    try:
        result = await analyze_movie(movie)
    except DifyError as e:
        raise HTTPException(status_code=503, detail=str(e))

    save_analysis(movie_id, result["stats"], result["insights"])
    return {
        "cached": False,
        "movie_id": movie_id,
        "stats": result["stats"],
        "insights": result["insights"],
    }


@router.get("/analysis/{movie_id}")
def api_get_analysis(movie_id: int):
    """Get cached analysis for a movie."""
    result = get_analysis(movie_id)
    if not result:
        raise HTTPException(status_code=404, detail="该电影尚未分析")
    return result


@router.get("/analysis/summary")
def api_analysis_summary():
    """Return aggregated analysis data for all analyzed movies, ECharts-ready."""
    analyses = get_all_analysis()
    if not analyses:
        return {"analyzed": 0, "charts": {}}

    # Aggregate all stats
    all_stats = [a["stats"] for a in analyses]
    all_insights = [a["insights"] for a in analyses]

    # Build ECharts-ready chart data from aggregated stats
    charts = _build_chart_data(all_stats, all_insights)
    return {"analyzed": len(analyses), "charts": charts}


def _build_chart_data(all_stats: list[dict], all_insights: list[dict]) -> dict:
    """Merge stats from all analyzed movies into chart-friendly format."""
    # If Dify already returns chart-ready data, pass it through.
    # Otherwise build from raw stats.
    rating_dist = {}
    genre_count = {}
    year_count = {}
    actor_count = {}
    scatter_data = []

    for stats in all_stats:
        # Merge rating distribution
        for k, v in stats.get("rating_distribution", {}).items():
            rating_dist[str(k)] = rating_dist.get(str(k), 0) + v
        # Merge genre breakdown
        for k, v in stats.get("genre_breakdown", {}).items():
            genre_count[k] = genre_count.get(k, 0) + v
        # Merge year trend
        for k, v in stats.get("year_trend", {}).items():
            year_count[str(k)] = year_count.get(str(k), 0) + v
        # Merge top actors
        for k, v in stats.get("top_actors", {}).items():
            actor_count[k] = actor_count.get(k, 0) + v
        # Scatter data
        for point in stats.get("rating_vs_reviews", []):
            scatter_data.append(point)

    return {
        "rating_distribution": {
            "categories": sorted(rating_dist.keys()),
            "values": [rating_dist[k] for k in sorted(rating_dist.keys())],
        },
        "genre_breakdown": {
            "names": list(genre_count.keys()),
            "values": list(genre_count.values()),
        },
        "year_trend": {
            "categories": sorted(year_count.keys()),
            "values": [year_count[k] for k in sorted(year_count.keys())],
        },
        "top_actors": {
            "names": sorted(actor_count, key=actor_count.get, reverse=True)[:20],
            "values": sorted(actor_count.values(), reverse=True)[:20],
        },
        "rating_vs_reviews": scatter_data,
    }
```

- [ ] **Step 2: Verify import**

Run: `python -c "from api import router; print(f'Routes: {len(router.routes)}')"`
Expected: `Routes: 6`

- [ ] **Step 3: Commit**

```bash
git add api.py
git commit -m "feat: add FastAPI routes for crawl, movies, and analysis

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 6: App entry point

**Files:**
- Create: `app.py`

**Interfaces:**
- Consumes: `api.router`, `database.init_db()`
- Produces: runnable FastAPI app via `uvicorn app:app`

- [ ] **Step 1: Write app.py**

```python
from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from database import init_db
from api import router

app = FastAPI(title="豆瓣电影 Top 250 · AI 分析")

# Init DB on startup
@app.on_event("startup")
def startup():
    init_db()

# Mount API routes
app.include_router(router)

# Serve static files
static_dir = Path(__file__).parent / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")
```

- [ ] **Step 2: Create placeholder static/index.html for smoke test**

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8"><title>豆瓣电影 Top 250</title></head>
<body><h1>豆瓣电影 Top 250 · AI 分析</h1></body>
</html>
```

Run: `mkdir -p static && cat > static/index.html` with the above content.

- [ ] **Step 3: Start the server and smoke test**

Run: `uvicorn app:app --host 0.0.0.0 --port 8000 &`
Then: `curl -s http://localhost:8000/api/movies | python -m json.tool`
Expected: `{"movies": [], "total": 0, "analyzed": 0}`

Then: `curl -s http://localhost:8000/ | head -1`
Expected: `<!DOCTYPE html>`

Stop server: `kill %1`

- [ ] **Step 4: Commit**

```bash
git add app.py static/index.html
git commit -m "feat: add FastAPI app entry point with static file serving

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 7: Frontend — HTML structure

**Files:**
- Modify: `static/index.html` (replace placeholder)

**Interfaces:**
- Consumes: `/api/movies`, `/api/crawl`, `/api/crawl/status`, `/api/analyze/{id}`, `/api/analysis/summary`
- Produces: complete page structure with header, card grid container, dashboard panel

- [ ] **Step 1: Write static/index.html**

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>豆瓣电影 Top 250 · AI 分析</title>
    <link rel="stylesheet" href="/style.css">
    <script src="https://cdn.jsdelivr.net/npm/echarts@5.5.0/dist/echarts.min.js"></script>
</head>
<body>
    <!-- Header -->
    <header class="header">
        <div class="header-content">
            <h1 class="logo">🎬 豆瓣电影 Top 250 <span class="logo-accent">· AI 分析</span></h1>
            <div class="header-actions">
                <button id="btn-crawl" class="btn btn-primary">
                    <span class="btn-icon">🐛</span> 爬取数据
                </button>
                <button id="btn-dashboard" class="btn btn-secondary">
                    <span class="btn-icon">📊</span> 查看分析仪表盘
                </button>
            </div>
            <div id="status-bar" class="status-bar">
                <span id="status-text">就绪</span>
            </div>
        </div>
        <!-- Progress bar -->
        <div id="progress-container" class="progress-container hidden">
            <div class="progress-bar">
                <div id="progress-fill" class="progress-fill"></div>
            </div>
            <span id="progress-text" class="progress-text"></span>
        </div>
    </header>

    <!-- Filter bar -->
    <section id="filter-bar" class="filter-bar hidden">
        <label>筛选：</label>
        <select id="filter-rating">
            <option value="">全部评分</option>
            <option value="9">9 分以上</option>
            <option value="8">8-9 分</option>
            <option value="0">8 分以下</option>
        </select>
        <select id="filter-year">
            <option value="">全部年份</option>
        </select>
        <select id="filter-genre">
            <option value="">全部类型</option>
        </select>
    </section>

    <!-- Empty state -->
    <div id="empty-state" class="empty-state">
        <div class="empty-icon">🎞️</div>
        <h2>等待探索...</h2>
        <p>点击上方 <strong>"爬取数据"</strong> 按钮，开始获取豆瓣电影 Top 250</p>
    </div>

    <!-- Card grid -->
    <main id="card-grid" class="card-grid hidden"></main>

    <!-- Dashboard panel (collapsible) -->
    <section id="dashboard" class="dashboard hidden">
        <div class="dashboard-header">
            <h2>📊 AI 分析仪表盘</h2>
            <button id="btn-close-dashboard" class="btn-close">✕</button>
        </div>
        <div class="charts-grid">
            <div class="chart-card">
                <h3>评分分布</h3>
                <div id="chart-rating" class="chart-container"></div>
            </div>
            <div class="chart-card">
                <h3>类型占比</h3>
                <div id="chart-genre" class="chart-container"></div>
            </div>
            <div class="chart-card">
                <h3>年份趋势</h3>
                <div id="chart-year" class="chart-container"></div>
            </div>
            <div class="chart-card">
                <h3>主演出镜率 Top 20</h3>
                <div id="chart-actor" class="chart-container"></div>
            </div>
            <div class="chart-card chart-full">
                <h3>评分 vs 评论数</h3>
                <div id="chart-scatter" class="chart-container"></div>
            </div>
        </div>
    </section>

    <!-- Card template (hidden, cloned by JS) -->
    <template id="card-template">
        <div class="movie-card">
            <div class="card-poster">
                <img src="" alt="" loading="lazy" onerror="this.style.display='none';this.nextElementSibling.style.display='flex'">
                <div class="poster-placeholder">🎬</div>
            </div>
            <div class="card-body">
                <span class="card-rank"></span>
                <h3 class="card-title"></h3>
                <div class="card-meta">
                    <span class="card-year"></span>
                    <span class="card-genres"></span>
                </div>
                <div class="card-rating">
                    <span class="star">⭐</span>
                    <span class="rating-num"></span>
                    <span class="rating-count"></span>
                </div>
                <p class="card-cast"></p>
                <button class="btn btn-analyze">
                    <span class="btn-icon">🔍</span> AI 深度分析
                </button>
                <div class="analysis-badge hidden">✨ 已分析</div>
            </div>
            <div class="card-reviews hidden">
                <h4>短评</h4>
                <ul class="review-list"></ul>
            </div>
        </div>
    </template>

    <script src="/app.js"></script>
</body>
</html>
```

- [ ] **Step 2: Commit**

```bash
git add static/index.html
git commit -m "feat: add HTML page structure with header, card grid, and dashboard

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 8: Frontend — CSS styling

**Files:**
- Create: `static/style.css`

- [ ] **Step 1: Write static/style.css**

```css
/* ===== Reset & Base ===== */
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

:root {
    --bg-start: #1a0a2e;
    --bg-mid: #2d1b4e;
    --bg-end: #0f0a1a;
    --card-bg: rgba(255, 255, 255, 0.08);
    --card-border: rgba(255, 255, 255, 0.12);
    --gold: #f5c542;
    --gold-dark: #d4a520;
    --accent: #ff7b54;
    --accent-2: #ffbb5e;
    --text: #e8e0f0;
    --text-dim: #9a8aaa;
    --text-bright: #ffffff;
    --shadow: 0 8px 32px rgba(0, 0, 0, 0.3);
    --radius: 16px;
}

body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
                 "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
    background: linear-gradient(135deg, var(--bg-start), var(--bg-mid), var(--bg-end));
    color: var(--text);
    min-height: 100vh;
    line-height: 1.6;
}

/* ===== Header ===== */
.header {
    position: sticky; top: 0; z-index: 100;
    backdrop-filter: blur(20px);
    background: rgba(15, 10, 26, 0.85);
    border-bottom: 1px solid rgba(255,255,255,0.06);
    padding: 16px 24px;
}
.header-content {
    max-width: 1400px; margin: 0 auto;
    display: flex; align-items: center; flex-wrap: wrap; gap: 16px;
}
.logo { font-size: 1.6rem; font-weight: 700; }
.logo-accent { color: var(--accent-2); }

.header-actions { display: flex; gap: 10px; margin-left: auto; }

.status-bar {
    width: 100%; font-size: 0.85rem; color: var(--text-dim);
    padding-top: 4px;
}

/* ===== Buttons ===== */
.btn {
    display: inline-flex; align-items: center; gap: 6px;
    padding: 10px 20px; border: none; border-radius: 12px;
    font-size: 0.95rem; font-weight: 600; cursor: pointer;
    transition: all 0.3s ease; position: relative; overflow: hidden;
    color: var(--text-bright);
}
.btn-primary { background: linear-gradient(135deg, var(--accent), #e56a3f); }
.btn-primary:hover { transform: translateY(-2px); box-shadow: 0 4px 20px rgba(255,123,84,0.4); }
.btn-secondary { background: rgba(255,255,255,0.1); border: 1px solid rgba(255,255,255,0.15); }
.btn-secondary:hover { background: rgba(255,255,255,0.18); }
.btn:disabled { opacity: 0.5; cursor: not-allowed; transform: none; }
.btn-icon { font-size: 1.1rem; }

/* ===== Progress bar ===== */
.progress-container {
    max-width: 1400px; margin: 12px auto 0; display: flex; align-items: center; gap: 12px;
}
.progress-bar {
    flex: 1; height: 6px; background: rgba(255,255,255,0.1); border-radius: 3px; overflow: hidden;
}
.progress-fill {
    height: 100%; background: linear-gradient(90deg, var(--accent), var(--accent-2));
    border-radius: 3px; transition: width 0.3s ease; width: 0%;
}
.progress-text { font-size: 0.85rem; color: var(--text-dim); white-space: nowrap; }

/* ===== Filter bar ===== */
.filter-bar {
    max-width: 1400px; margin: 20px auto 0; padding: 0 24px;
    display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
}
.filter-bar label { color: var(--text-dim); font-size: 0.9rem; }
.filter-bar select {
    padding: 8px 14px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.15);
    background: rgba(255,255,255,0.06); color: var(--text); font-size: 0.9rem; cursor: pointer;
}
.filter-bar select:focus { outline: none; border-color: var(--accent); }

/* ===== Empty state ===== */
.empty-state {
    text-align: center; padding: 120px 24px;
}
.empty-icon { font-size: 5rem; margin-bottom: 16px; }
.empty-state h2 { font-size: 1.8rem; margin-bottom: 8px; color: var(--text-bright); }
.empty-state p { color: var(--text-dim); font-size: 1rem; }

/* ===== Card grid ===== */
.card-grid {
    max-width: 1400px; margin: 24px auto; padding: 0 24px;
    display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
    gap: 20px;
}

/* ===== Movie card ===== */
.movie-card {
    background: var(--card-bg);
    backdrop-filter: blur(12px);
    border: 1px solid var(--card-border);
    border-radius: var(--radius);
    overflow: hidden;
    transition: all 0.35s cubic-bezier(0.4, 0, 0.2, 1);
    position: relative;
}
.movie-card:hover {
    transform: translateY(-6px);
    box-shadow: 0 16px 48px rgba(0,0,0,0.4), 0 0 0 1px rgba(255,255,255,0.1) inset;
    border-color: rgba(255,255,255,0.2);
}
.movie-card.analyzed {
    border-color: var(--gold);
    box-shadow: 0 0 20px rgba(245,197,66,0.15);
}

.card-poster {
    width: 100%; height: 200px; overflow: hidden; position: relative;
    background: linear-gradient(135deg, #2d1b4e, #1a0a2e);
}
.card-poster img {
    width: 100%; height: 100%; object-fit: cover;
    transition: transform 0.4s ease;
}
.movie-card:hover .card-poster img { transform: scale(1.05); }
.poster-placeholder {
    display: none; width: 100%; height: 100%;
    align-items: center; justify-content: center;
    font-size: 3rem; background: linear-gradient(135deg, #2d1b4e, #1a0a2e);
}

.card-body { padding: 16px; position: relative; }
.card-rank {
    position: absolute; top: -28px; right: 12px;
    background: var(--gold-dark); color: #1a0a2e;
    font-weight: 800; font-size: 0.8rem; padding: 4px 10px; border-radius: 8px;
}
.card-title { font-size: 1.15rem; font-weight: 700; color: var(--text-bright); margin-bottom: 6px; }
.card-meta { font-size: 0.82rem; color: var(--text-dim); margin-bottom: 8px; display: flex; gap: 8px; flex-wrap: wrap; }
.card-genres { display: flex; gap: 4px; flex-wrap: wrap; }
.card-genres::before { content: ""; }
.card-rating { margin-bottom: 8px; display: flex; align-items: center; gap: 6px; }
.star { font-size: 1rem; }
.rating-num { font-size: 1.4rem; font-weight: 800; color: var(--gold); }
.rating-count { font-size: 0.78rem; color: var(--text-dim); }
.card-cast { font-size: 0.82rem; color: var(--text-dim); margin-bottom: 12px;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.btn-analyze {
    width: 100%; padding: 10px; border: 1px solid rgba(255,255,255,0.15);
    border-radius: 10px; background: rgba(255,255,255,0.05);
    color: var(--text); font-size: 0.9rem; font-weight: 600; cursor: pointer;
    transition: all 0.3s ease;
}
.btn-analyze:hover { background: rgba(255,255,255,0.12); border-color: var(--accent); color: var(--accent); }

.analysis-badge {
    position: absolute; top: 12px; right: 16px;
    background: linear-gradient(135deg, var(--gold), var(--accent-2));
    color: #1a0a2e; font-size: 0.75rem; font-weight: 700;
    padding: 3px 10px; border-radius: 10px;
}

.card-reviews { padding: 0 16px 16px; border-top: 1px solid rgba(255,255,255,0.06); }
.card-reviews h4 { font-size: 0.85rem; color: var(--text-dim); margin: 12px 0 8px; }
.review-list { list-style: none; }
.review-list li { font-size: 0.8rem; color: var(--text-dim); padding: 4px 0; border-bottom: 1px solid rgba(255,255,255,0.04); }
.review-list li:last-child { border-bottom: none; }
.review-author { color: var(--accent-2); font-weight: 600; }

/* ===== Dashboard ===== */
.dashboard {
    position: fixed; bottom: 0; left: 0; right: 0; z-index: 200;
    max-height: 75vh; overflow-y: auto;
    background: rgba(15, 10, 26, 0.95);
    backdrop-filter: blur(20px);
    border-top: 1px solid rgba(255,255,255,0.1);
    border-radius: 24px 24px 0 0;
    padding: 24px;
    animation: slideUp 0.4s cubic-bezier(0.4, 0, 0.2, 1);
    box-shadow: 0 -8px 40px rgba(0,0,0,0.5);
}
@keyframes slideUp {
    from { transform: translateY(100%); }
    to { transform: translateY(0); }
}
.dashboard-header {
    display: flex; justify-content: space-between; align-items: center;
    margin-bottom: 20px;
}
.dashboard-header h2 { font-size: 1.4rem; }
.btn-close {
    width: 36px; height: 36px; border-radius: 50%; border: 1px solid rgba(255,255,255,0.15);
    background: rgba(255,255,255,0.06); color: var(--text); font-size: 1.1rem;
    cursor: pointer; display: flex; align-items: center; justify-content: center;
    transition: all 0.2s;
}
.btn-close:hover { background: rgba(255,255,255,0.15); }

.charts-grid {
    display: grid; grid-template-columns: 1fr 1fr; gap: 16px;
}
.chart-card {
    background: var(--card-bg); border: 1px solid var(--card-border);
    border-radius: var(--radius); padding: 16px;
}
.chart-card h3 { font-size: 0.95rem; color: var(--text-dim); margin-bottom: 12px; }
.chart-full { grid-column: 1 / -1; }
.chart-container { width: 100%; height: 320px; }

/* ===== Utilities ===== */
.hidden { display: none !important; }

/* ===== Loading spinner ===== */
@keyframes spin { to { transform: rotate(360deg); } }
.loading::after {
    content: ""; display: inline-block; width: 14px; height: 14px;
    border: 2px solid rgba(255,255,255,0.3);
    border-top-color: #fff; border-radius: 50%;
    animation: spin 0.6s linear infinite; margin-left: 8px; vertical-align: middle;
}
```

- [ ] **Step 2: Commit**

```bash
git add static/style.css
git commit -m "feat: add glassmorphism CSS theme with card animations and dashboard

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 9: Frontend — JavaScript logic

**Files:**
- Create: `static/app.js`

- [ ] **Step 1: Write static/app.js**

```javascript
// ===== State =====
let movies = [];
let pollTimer = null;
let charts = {};

// ===== DOM refs =====
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

const emptyState = $("#empty-state");
const cardGrid = $("#card-grid");
const filterBar = $("#filter-bar");
const dashboard = $("#dashboard");
const progressContainer = $("#progress-container");
const progressFill = $("#progress-fill");
const progressText = $("#progress-text");
const statusText = $("#status-text");
const btnCrawl = $("#btn-crawl");
const btnDashboard = $("#btn-dashboard");
const btnCloseDashboard = $("#btn-close-dashboard");
const template = $("#card-template");

// ===== Init =====
document.addEventListener("DOMContentLoaded", async () => {
    await loadMovies();
    btnCrawl.addEventListener("click", startCrawl);
    btnDashboard.addEventListener("click", openDashboard);
    btnCloseDashboard.addEventListener("click", closeDashboard);

    $("#filter-rating").addEventListener("change", applyFilters);
    $("#filter-year").addEventListener("change", applyFilters);
    $("#filter-genre").addEventListener("change", applyFilters);
});

// ===== API calls =====
async function loadMovies() {
    try {
        const resp = await fetch("/api/movies");
        const data = await resp.json();
        movies = data.movies;
        updateStatus(data.total, data.analyzed);
        if (data.total === 0) {
            showEmpty();
        } else {
            showCards();
            populateFilters();
        }
    } catch (e) {
        statusText.textContent = "加载失败: " + e.message;
    }
}

async function startCrawl() {
    btnCrawl.disabled = true;
    btnCrawl.classList.add("loading");
    statusText.textContent = "正在启动爬虫...";

    try {
        const resp = await fetch("/api/crawl", { method: "POST" });
        const data = await resp.json();
        if (data.status === "already_running") {
            statusText.textContent = "爬虫已在运行中";
            btnCrawl.disabled = false;
            btnCrawl.classList.remove("loading");
        } else {
            progressContainer.classList.remove("hidden");
            pollProgress();
        }
    } catch (e) {
        statusText.textContent = "启动失败: " + e.message;
        btnCrawl.disabled = false;
        btnCrawl.classList.remove("loading");
    }
}

async function pollProgress() {
    try {
        const resp = await fetch("/api/crawl/status");
        const p = await resp.json();

        if (p.phase === "list") {
            const pct = (p.page / 10) * 100;
            progressFill.style.width = pct + "%";
            progressText.textContent = `正在爬取列表 ${p.page}/10 页`;
        } else if (p.phase === "reviews") {
            const pct = p.detail_total > 0 ? (p.detail_done / p.detail_total) * 100 : 0;
            progressFill.style.width = pct + "%";
            progressText.textContent = `正在获取短评 ${p.detail_done}/${p.detail_total}`;
        } else if (p.phase === "done") {
            progressFill.style.width = "100%";
            progressText.textContent = "爬取完成！";
            btnCrawl.disabled = false;
            btnCrawl.classList.remove("loading");
            setTimeout(() => progressContainer.classList.add("hidden"), 2000);
            await loadMovies();
            return;
        }

        if (p.running) {
            pollTimer = setTimeout(pollProgress, 1000);
        }
    } catch (e) {
        statusText.textContent = "获取进度失败";
        btnCrawl.disabled = false;
        btnCrawl.classList.remove("loading");
    }
}

async function analyzeMovie(movieId, btn) {
    btn.disabled = true;
    btn.classList.add("loading");
    try {
        const resp = await fetch(`/api/analyze/${movieId}`, { method: "POST" });
        if (!resp.ok) {
            const err = await resp.json();
            alert("分析失败: " + (err.detail || "未知错误"));
            btn.disabled = false;
            btn.classList.remove("loading");
            return;
        }
        const data = await resp.json();
        // Mark card as analyzed
        const card = btn.closest(".movie-card");
        card.classList.add("analyzed");
        card.querySelector(".analysis-badge").classList.remove("hidden");
        btn.textContent = "✅ 已分析";
        btn.disabled = true;
        btn.classList.remove("loading");

        // Update dashboard if open
        if (!dashboard.classList.contains("hidden")) {
            await loadDashboardCharts();
        }
        await loadMovies(); // refresh counts
    } catch (e) {
        alert("分析请求失败: " + e.message);
        btn.disabled = false;
        btn.classList.remove("loading");
    }
}

// ===== Render =====
function showEmpty() {
    emptyState.classList.remove("hidden");
    cardGrid.classList.add("hidden");
    filterBar.classList.add("hidden");
}

function showCards() {
    emptyState.classList.add("hidden");
    cardGrid.classList.remove("hidden");
    filterBar.classList.remove("hidden");
    cardGrid.innerHTML = "";
    movies.forEach((m) => {
        const clone = template.content.cloneNode(true);
        const card = clone.querySelector(".movie-card");
        if (m.has_analysis) card.classList.add("analyzed");

        // Poster
        const img = clone.querySelector(".card-poster img");
        if (m.poster_url) {
            img.src = m.poster_url;
            img.alt = m.title;
        } else {
            img.style.display = "none";
            img.nextElementSibling.style.display = "flex";
        }

        clone.querySelector(".card-rank").textContent = `#${m.rank}`;
        clone.querySelector(".card-title").textContent = m.title;
        clone.querySelector(".card-year").textContent = m.release_date || "";
        clone.querySelector(".card-genres").textContent = (m.genres || []).map(g => `#${g}`).join(" ");
        clone.querySelector(".rating-num").textContent = m.rating;
        clone.querySelector(".rating-count").textContent = m.rating_count ? `${(m.rating_count/10000).toFixed(1)}万人评价` : "";
        clone.querySelector(".card-cast").textContent = "主演: " + (m.cast || []).slice(0, 3).join(" / ");

        if (m.has_analysis) {
            clone.querySelector(".analysis-badge").classList.remove("hidden");
        }

        // Reviews
        if (m.short_reviews && m.short_reviews.length > 0) {
            const reviewsDiv = clone.querySelector(".card-reviews");
            reviewsDiv.classList.remove("hidden");
            const list = reviewsDiv.querySelector(".review-list");
            m.short_reviews.forEach((r) => {
                const li = document.createElement("li");
                li.innerHTML = `<span class="review-author">${escapeHtml(r.author)}</span>: ${escapeHtml(r.content).substring(0, 60)}...`;
                list.appendChild(li);
            });
        }

        // Analyze button
        const btn = clone.querySelector(".btn-analyze");
        if (m.has_analysis) {
            btn.textContent = "✅ 已分析";
            btn.disabled = true;
        } else {
            btn.addEventListener("click", () => analyzeMovie(m.id, btn));
        }

        cardGrid.appendChild(clone);
    });
    updateStatus(movies.length, movies.filter(m => m.has_analysis).length);
}

function populateFilters() {
    const years = new Set();
    const genres = new Set();
    movies.forEach(m => {
        if (m.release_date) years.add(m.release_date);
        (m.genres || []).forEach(g => genres.add(g));
    });
    const yearSelect = $("#filter-year");
    yearSelect.innerHTML = '<option value="">全部年份</option>';
    [...years].sort().forEach(y => {
        yearSelect.innerHTML += `<option value="${y}">${y}</option>`;
    });
    const genreSelect = $("#filter-genre");
    genreSelect.innerHTML = '<option value="">全部类型</option>';
    [...genres].sort().forEach(g => {
        genreSelect.innerHTML += `<option value="${g}">${g}</option>`;
    });
}

function applyFilters() {
    const ratingFilter = $("#filter-rating").value;
    const yearFilter = $("#filter-year").value;
    const genreFilter = $("#filter-genre").value;
    const cards = $$(".movie-card");
    const allMovies = movies;

    cards.forEach((card, i) => {
        const m = allMovies[i];
        if (!m) return;
        let show = true;
        if (ratingFilter === "9" && m.rating < 9) show = false;
        if (ratingFilter === "8" && (m.rating < 8 || m.rating >= 9)) show = false;
        if (ratingFilter === "0" && m.rating >= 8) show = false;
        if (yearFilter && m.release_date !== yearFilter) show = false;
        if (genreFilter && !(m.genres || []).includes(genreFilter)) show = false;
        card.style.display = show ? "" : "none";
    });
}

// ===== Dashboard =====
async function openDashboard() {
    dashboard.classList.remove("hidden");
    document.body.style.overflow = "hidden";
    await loadDashboardCharts();
}

function closeDashboard() {
    dashboard.classList.add("hidden");
    document.body.style.overflow = "";
}

async function loadDashboardCharts() {
    try {
        const resp = await fetch("/api/analysis/summary");
        const data = await resp.json();
        if (data.analyzed === 0) {
            alert("还没有电影被分析，请先点击卡片上的 AI 分析按钮");
            return;
        }
        renderCharts(data.charts);
    } catch (e) {
        console.error("Failed to load dashboard:", e);
    }
}

function renderCharts(chartData) {
    const warmTheme = {
        color: ["#ff7b54", "#f5c542", "#ffbb5e", "#ff9a76", "#ffd56b",
                "#ff6b6b", "#feca57", "#ff9ff3", "#54a0ff", "#5f27cd"]
    };

    // 1. Rating distribution (bar)
    if (!charts.rating) charts.rating = echarts.init($("#chart-rating"));
    charts.rating.setOption({
        ...warmTheme,
        tooltip: { trigger: "axis" },
        xAxis: { type: "category", data: chartData.rating_distribution?.categories || [],
                 axisLabel: { color: "#9a8aaa" } },
        yAxis: { type: "value", axisLabel: { color: "#9a8aaa" } },
        series: [{ type: "bar", data: chartData.rating_distribution?.values || [],
                   itemStyle: { borderRadius: [6, 6, 0, 0] } }],
        grid: { top: 10, right: 20, bottom: 30, left: 40 },
    });

    // 2. Genre breakdown (pie)
    if (!charts.genre) charts.genre = echarts.init($("#chart-genre"));
    const genreData = (chartData.genre_breakdown?.names || []).map((n, i) => ({
        name: n, value: chartData.genre_breakdown?.values?.[i] || 0
    }));
    charts.genre.setOption({
        ...warmTheme,
        tooltip: { trigger: "item", formatter: "{b}: {c} ({d}%)" },
        series: [{
            type: "pie", radius: ["45%", "75%"], center: ["50%", "55%"],
            data: genreData, emphasis: { itemStyle: { shadowBlur: 10, shadowColor: "rgba(0,0,0,0.5)" } },
            label: { color: "#9a8aaa", fontSize: 11 },
        }],
    });

    // 3. Year trend (line)
    if (!charts.year) charts.year = echarts.init($("#chart-year"));
    charts.year.setOption({
        ...warmTheme,
        tooltip: { trigger: "axis" },
        xAxis: { type: "category", data: chartData.year_trend?.categories || [],
                 axisLabel: { color: "#9a8aaa", rotate: 45 } },
        yAxis: { type: "value", axisLabel: { color: "#9a8aaa" } },
        series: [{
            type: "line", data: chartData.year_trend?.values || [],
            smooth: true, areaStyle: { opacity: 0.15 },
            lineStyle: { width: 2 },
        }],
        grid: { top: 10, right: 20, bottom: 40, left: 40 },
    });

    // 4. Top actors (horizontal bar)
    if (!charts.actor) charts.actor = echarts.init($("#chart-actor"));
    const actorNames = chartData.top_actors?.names || [];
    const actorValues = chartData.top_actors?.values || [];
    charts.actor.setOption({
        ...warmTheme,
        tooltip: { trigger: "axis" },
        xAxis: { type: "value", axisLabel: { color: "#9a8aaa" } },
        yAxis: { type: "category", data: actorNames.reverse(),
                 axisLabel: { color: "#9a8aaa", fontSize: 10 },
                 inverse: true },
        series: [{
            type: "bar", data: actorValues.reverse(),
            itemStyle: { borderRadius: [0, 6, 6, 0] },
        }],
        grid: { top: 10, right: 20, bottom: 20, left: 80 },
    });

    // 5. Rating vs reviews (scatter)
    if (!charts.scatter) charts.scatter = echarts.init($("#chart-scatter"));
    const scatterPoints = (chartData.rating_vs_reviews || []).map(p => [p.rating, p.count, p.title]);
    charts.scatter.setOption({
        ...warmTheme,
        tooltip: {
            trigger: "item",
            formatter: (params) => `${params.value[2]}<br/>评分: ${params.value[0]}<br/>评论: ${params.value[1]}`,
        },
        xAxis: { type: "value", name: "评分", axisLabel: { color: "#9a8aaa" } },
        yAxis: { type: "value", name: "评论数", axisLabel: { color: "#9a8aaa" } },
        series: [{
            type: "scatter", data: scatterPoints,
            symbolSize: (val) => Math.sqrt(val[1] / 50000) + 8,
        }],
        grid: { top: 10, right: 20, bottom: 40, left: 60 },
    });
}

// ===== Helpers =====
function updateStatus(total, analyzed) {
    if (total === 0) {
        statusText.textContent = "就绪 — 点击「爬取数据」开始";
    } else {
        statusText.textContent = `已爬取 ${total} 部 | 已分析 ${analyzed} 部`;
    }
}

function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
}

// Resize charts on window resize
window.addEventListener("resize", () => {
    Object.values(charts).forEach(c => c?.resize?.());
});
```

- [ ] **Step 2: Commit**

```bash
git add static/app.js
git commit -m "feat: add frontend JS with API integration, card rendering, ECharts dashboard

Co-Authored-By: Claude <noreply@anthropic.com>"
```

---

### Task 10: Integration test & final polish

**Files:**
- No new files; verify the complete system works end-to-end

- [ ] **Step 1: Start the server**

Run: `uvicorn app:app --host 0.0.0.0 --port 8000 &`
Wait 2 seconds for startup.

- [ ] **Step 2: Test GET /api/movies (empty state)**

Run: `curl -s http://localhost:8000/api/movies | python -m json.tool`
Expected: `{"movies": [], "total": 0, "analyzed": 0}`

- [ ] **Step 3: Test GET /api/crawl/status (idle)**

Run: `curl -s http://localhost:8000/api/crawl/status | python -m json.tool`
Expected: `{"page": 0, "phase": "idle", "detail_done": 0, "detail_total": 0, "running": false}`

- [ ] **Step 4: Test POST /api/crawl (trigger crawl)**

Run: `curl -s -X POST http://localhost:8000/api/crawl | python -m json.tool`
Expected: `{"status": "started", "existing": 0}`

- [ ] **Step 5: Test GET /api/crawl/status (running)**

Run: `curl -s http://localhost:8000/api/crawl/status | python -m json.tool`
Expected: progress object with `"running": true` and either `"phase": "list"` or `"phase": "reviews"`.

- [ ] **Step 6: Wait for crawl to complete, then verify movies endpoint**

Wait 3-5 minutes for the crawl. Check periodically:
```bash
curl -s http://localhost:8000/api/crawl/status | python -c "import sys,json; d=json.load(sys.stdin); print(d['phase'], d.get('page',''), d.get('detail_done',''))"
```

Once phase is "done":
```bash
curl -s http://localhost:8000/api/movies | python -c "import sys,json; d=json.load(sys.stdin); print(f'Total: {d[\"total\"]}, Analyzed: {d[\"analyzed\"]}')"
```
Expected: `Total: 250, Analyzed: 0` (or close to 250 depending on network)

- [ ] **Step 7: Test frontend serves correctly**

Run: `curl -s http://localhost:8000/ | grep -c "豆瓣电影"`
Expected: a number > 0

- [ ] **Step 8: Test analysis endpoint (skip if Dify not configured)**

```bash
curl -s -X POST http://localhost:8000/api/analyze/1 | python -c "import sys,json; d=json.load(sys.stdin); print(d.get('detail','cached' if d.get('cached') else 'ok'))"
```

If Dify not configured: expect 503 error with "Dify 未配置" message.
If configured: expect analysis result.

- [ ] **Step 9: Kill server and commit**

```bash
kill %1
git add -A
git commit -m "chore: integration test verification complete

Co-Authored-By: Claude <noreply@anthropic.com>"
```

- [ ] **Step 10: Final git log review**

Run: `git log --oneline`
Expected: 10 commits showing the full implementation progression.
