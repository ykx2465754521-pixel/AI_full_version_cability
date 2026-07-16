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


@router.get("/analysis/{movie_id}")
def api_get_analysis(movie_id: int):
    """Get cached analysis for a movie."""
    result = get_analysis(movie_id)
    if not result:
        raise HTTPException(status_code=404, detail="该电影尚未分析")
    return result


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

    top_actors_list = sorted(actor_count.items(), key=lambda x: x[1], reverse=True)[:20]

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
            "names": [k for k, v in top_actors_list],
            "values": [v for k, v in top_actors_list],
        },
        "rating_vs_reviews": scatter_data,
    }
