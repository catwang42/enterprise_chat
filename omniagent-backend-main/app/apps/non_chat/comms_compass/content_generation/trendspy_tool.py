from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class TrendSpyTool:
    def __init__(self) -> None:
        self.use_trendspy = False
        self.ddgs: Any = None

        try:
            from trendspy import Trends

            self.trends = Trends(request_delay=3.0)
            self.use_trendspy = True
            logger.info("⚡ [Marketing AI - Energon] TrendSpy initialized (trendspy library)")
        except (ImportError, Exception) as e:
            logger.debug("⚡ [Marketing AI - Energon] TrendSpy: trendspy not available: %s", e)
            try:
                from ddgs import DDGS

                self.ddgs = DDGS()
                logger.info("⚡ [Marketing AI - Energon] TrendSpy: using DDGS fallback")
            except (ImportError, Exception) as e2:
                logger.debug("⚡ [Marketing AI - Energon] TrendSpy: ddgs not available: %s", e2)
                self.ddgs = None

        self.trend_categories = {
            "food": ["viral food trends", "trending restaurants", "popular dishes", "food hashtags"],
            "social_media": ["trending hashtags", "viral memes", "popular phrases", "social media trends"],
            "local_culture": ["local events", "local festivals", "cultural trends", "community topics"],
            "seasonal": ["seasonal trends", "holiday content", "weather related", "time sensitive trends"],
        }

        self.country_mapping = {
            "Singapore": "SG",
            "Malaysia": "MY",
            "Indonesia": "ID",
            "Thailand": "TH",
            "Vietnam": "VN",
            "Philippines": "PH",
            "Cambodia": "KH",
            "Myanmar": "MM",
            "United States": "US",
            "USA": "US",
            "UK": "GB",
            "United Kingdom": "GB",
            "India": "IN",
            "Japan": "JP",
            "South Korea": "KR",
        }

    def get_trending_content(
        self,
        trend_category: str = "food",
        target_audience: str = "general",
        country: str = "Singapore",
    ) -> str:
        base_queries = self.trend_categories.get(trend_category, self.trend_categories["food"])
        country_key = self.country_mapping.get(country, "SG")
        location_context = f"{country.lower()} "
        audience_context = ""
        if target_audience == "gen_z":
            audience_context = "gen z "
        elif target_audience == "millennials":
            audience_context = "millennials "

        trend_results: list[dict[str, str]] = []

        if self.use_trendspy:
            try:
                trends_data = self.trends.trending_now(geo=country_key)
                if trends_data:
                    for item in trends_data[:5]:
                        if isinstance(item, dict) and item.get("title"):
                            trend_results.append({
                                "query": item.get("title", ""),
                                "snippet": item.get("formattedTraffic", ""),
                            })
                        elif isinstance(item, str):
                            trend_results.append({"query": item, "snippet": ""})
            except Exception as e:
                logger.warning("⚡ [Marketing AI - Energon] TrendSpy error: %s", e)
                self.use_trendspy = False

        if not self.use_trendspy and self.ddgs is not None:
            try:
                for query in base_queries[:2]:
                    search_query = f"{location_context}{audience_context}{query}"
                    results = self.ddgs.text(search_query, max_results=3)
                    for r in results:
                        if isinstance(r, dict) and r.get("body"):
                            trend_results.append({
                                "query": r.get("title", query),
                                "snippet": r.get("body", ""),
                            })
            except Exception as e:
                logger.debug("⚡ [Marketing AI - Energon] DDGS trend search failed: %s", e)

        if not trend_results:
            return "No trending content available for this category and region."

        lines = []
        for i, tr in enumerate(trend_results[:8], 1):
            q = tr.get("query", "")
            s = tr.get("snippet", "")
            if q:
                lines.append(f"- **{q}**" + (f": {s[:100]}..." if s else ""))

        return "\n".join(lines) if lines else "No trending content available."
