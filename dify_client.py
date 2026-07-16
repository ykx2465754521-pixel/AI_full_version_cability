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

    try:
        data = resp.json()
    except ValueError:
        raise DifyError("AI 响应格式异常，请检查 Dify 配置")
    # Dify workflow returns outputs in data.outputs.text or data.data.outputs
    outputs = ((data.get("data") or {}).get("outputs") or {}) or (data.get("outputs") or {})

    # Try to parse the text output as JSON; fall back to wrapping as insights
    raw_text = outputs.get("text", "") or data.get("answer", "")
    try:
        result = json.loads(raw_text)
        if not isinstance(result, dict):
            # Non-dict JSON (list/number/etc.) — wrap as insights
            stats = {}
            insights = {"analysis": raw_text}
        else:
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
