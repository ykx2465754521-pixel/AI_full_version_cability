import json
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

    # Build a query string from movie data for the Dify workflow
    query_parts = [
        f"电影名称：{movie_data.get('title', '')}",
        f"豆瓣评分：{movie_data.get('rating', '')}",
        f"评分人数：{movie_data.get('rating_count', '')}",
        f"上映日期：{movie_data.get('release_date', '')}",
        f"影片类型：{', '.join(movie_data.get('genres', []))}",
        f"主演：{', '.join(movie_data.get('cast', [])[:5])}",
    ]
    reviews = movie_data.get("short_reviews", [])
    if reviews:
        review_text = "\n".join(
            f"  - {r.get('author', '匿名')}: {r.get('content', '')}"
            for r in reviews[:5]
        )
        query_parts.append(f"短评：\n{review_text}")

    query = "\n".join(query_parts)

    payload = {
        "inputs": {
            "query": query,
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

    try:
        data = resp.json()
    except ValueError:
        raise DifyError("AI 响应格式异常，请检查 Dify 配置")

    # Dify workflow returns result as JSON string in data.outputs.result
    outputs = ((data.get("data") or {}).get("outputs") or {}) or (data.get("outputs") or {})
    raw_result = outputs.get("result", "") or outputs.get("text", "") or data.get("answer", "")

    # LLM may produce invalid JSON — try to parse, then try to repair common issues
    result = _parse_llm_json(raw_result)

    if not isinstance(result, dict):
        return {"stats": {}, "insights": {"analysis": raw_result} if raw_result else {}}

    # Dify returns: rating_distribution, genre_stats, year_trend, insights
    stats = {}
    if "rating_distribution" in result:
        stats["rating_distribution"] = result["rating_distribution"]
    if "genre_stats" in result:
        stats["genre_breakdown"] = {
            g["name"]: g["count"] for g in result["genre_stats"]
            if isinstance(g, dict) and "name" in g and isinstance(g.get("count"), (int, float))
        }
    if "year_trend" in result:
        stats["year_trend"] = {
            str(y["year"]): (int(y["count"]) if isinstance(y.get("count"), (int, float)) else 0)
            for y in result["year_trend"]
            if isinstance(y, dict) and "year" in y
        }

    insights_list = result.get("insights", [])
    insights = {
        "points": insights_list if isinstance(insights_list, list) else [str(insights_list)]
    }
    return {"stats": stats, "insights": insights}


def _parse_llm_json(raw: str):
    """Parse JSON from LLM output, handling common errors like Roman numerals."""
    import re

    if not raw or not raw.strip():
        return {}

    # Fix common LLM JSON mistakes globally
    fixed = raw
    fixed = re.sub(r'\bIII\b', '0', fixed)  # Roman numeral 3
    fixed = re.sub(r'\bII\b', '0', fixed)   # Roman numeral 2
    fixed = re.sub(r'\bIV\b', '0', fixed)   # Roman numeral 4
    fixed = re.sub(r'\bVI\b', '0', fixed)   # Roman numeral 6
    fixed = re.sub(r'\bVII\b', '0', fixed)  # Roman numeral 7
    fixed = re.sub(r'\bVIII\b', '0', fixed) # Roman numeral 8
    fixed = re.sub(r'\bIX\b', '0', fixed)   # Roman numeral 9
    fixed = re.sub(r'\|(?=\s*})', '0', fixed)  # lone pipe before closing brace

    # Try parse after fixing
    try:
        return json.loads(fixed)
    except (json.JSONDecodeError, TypeError):
        pass

    # Try regex extraction for each known field
    result = {}

    # Extract insights array
    try:
        insights_match = re.search(r'"insights"\s*:\s*(\[.*?\])', raw, re.DOTALL)
        if insights_match:
            insights_json = insights_match.group(1)
            insights_json = re.sub(r'\bIII\b', '0', insights_json)
            insights_json = re.sub(r'\bII\b', '0', insights_json)
            insights_json = re.sub(r'\bIV\b', '0', insights_json)
            result["insights"] = json.loads(insights_json)
    except (json.JSONDecodeError, TypeError, AttributeError):
        pass

    # Extract genre_stats array
    try:
        genre_match = re.search(r'"genre_stats"\s*:\s*(\[.*?\])', raw, re.DOTALL)
        if genre_match:
            genre_json = genre_match.group(1)
            genre_json = re.sub(r'\bIII\b', '0', genre_json)
            genre_json = re.sub(r'\bII\b', '0', genre_json)
            result["genre_stats"] = json.loads(genre_json)
    except (json.JSONDecodeError, TypeError, AttributeError):
        pass

    # Extract rating_distribution object
    try:
        rating_match = re.search(r'"rating_distribution"\s*:\s*(\{[^}]+\})', raw, re.DOTALL)
        if rating_match:
            rating_json = rating_match.group(1)
            rating_json = re.sub(r'\bIII\b', '0', rating_json)
            rating_json = re.sub(r'\bII\b', '0', rating_json)
            result["rating_distribution"] = json.loads(rating_json)
    except (json.JSONDecodeError, TypeError, AttributeError):
        pass

    # Extract year_trend array
    try:
        year_match = re.search(r'"year_trend"\s*:\s*(\[.*?\])', raw, re.DOTALL)
        if year_match:
            year_json = year_match.group(1)
            year_json = re.sub(r'\bIII\b', '0', year_json)
            year_json = re.sub(r'\bII\b', '0', year_json)
            year_json = re.sub(r'\bIV\b', '0', year_json)
            result["year_trend"] = json.loads(year_json)
    except (json.JSONDecodeError, TypeError, AttributeError):
        pass

    return result
