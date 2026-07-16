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


def update_movie_reviews(detail_url: str, reviews: list[dict]):
    conn = get_db()
    try:
        conn.execute(
            "UPDATE movies SET short_reviews = ? WHERE detail_url = ?",
            (json.dumps(reviews, ensure_ascii=False), detail_url),
        )
        conn.commit()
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
