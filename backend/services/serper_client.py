"""
SERPER API Client
=================
Fetches web search results via the Serper.dev API.
All logic is deterministic — no LLM involvement.
"""

import httpx
import logging
from typing import List

from ..config import SERPER_API_KEY, SERPER_BASE_URL, MAX_SEARCH_RESULTS
from ..models import SearchResult

logger = logging.getLogger(__name__)


class SerperClient:
    """Thin async wrapper around the Serper.dev /search endpoint."""

    def __init__(self):
        self._headers = {
            "X-API-KEY": SERPER_API_KEY,
            "Content-Type": "application/json",
        }

    async def search(self, query: str, num: int = MAX_SEARCH_RESULTS) -> List[SearchResult]:
        """Execute a single search query. Returns up to `num` results."""
        payload = {"q": query, "gl": "in", "hl": "en", "num": num}

        async with httpx.AsyncClient(timeout=15.0) as client:
            try:
                resp = await client.post(
                    SERPER_BASE_URL,
                    headers=self._headers,
                    json=payload,
                )
                resp.raise_for_status()
                return self._parse(resp.json())
            except httpx.HTTPStatusError as e:
                logger.error("SERPER HTTP error %s: %s", e.response.status_code, e.response.text)
                return []
            except Exception as e:
                logger.error("SERPER request failed: %s", e)
                return []

    async def search_multiple(self, queries: List[str]) -> List[SearchResult]:
        """
        Execute multiple queries and merge results.
        Deduplicates by URL; earlier positions (from first query) win.
        """
        seen_links: set[str] = set()
        merged: List[SearchResult] = []

        for query in queries:
            results = await self.search(query)
            for r in results:
                if r.link not in seen_links:
                    seen_links.add(r.link)
                    merged.append(r)

        return merged

    # ------------------------------------------------------------------
    # Parsing helpers
    # ------------------------------------------------------------------

    def _parse(self, data: dict) -> List[SearchResult]:
        results: List[SearchResult] = []
        position = 1

        # Answer box (often has the best snippet)
        if ab := data.get("answerBox"):
            snippet = ab.get("answer") or ab.get("snippet") or ""
            if snippet:
                results.append(SearchResult(
                    title=ab.get("title", "Answer"),
                    snippet=snippet,
                    link=ab.get("link", ""),
                    position=0,
                    source_type="answer_box",
                ))

        # Shopping results — often contain real prices
        for item in data.get("shopping", []):
            results.append(SearchResult(
                title=item.get("title", ""),
                snippet=self._shopping_snippet(item),
                link=item.get("link", ""),
                position=position,
                source_type="shopping",
            ))
            position += 1

        # Organic results
        for item in data.get("organic", []):
            results.append(SearchResult(
                title=item.get("title", ""),
                snippet=item.get("snippet", ""),
                link=item.get("link", ""),
                position=item.get("position", position),
                source_type="organic",
            ))
            position += 1

        return results

    @staticmethod
    def _shopping_snippet(item: dict) -> str:
        parts = []
        if p := item.get("price"):
            parts.append(f"Price: {p}")
        if r := item.get("rating"):
            parts.append(f"Rating: {r}")
        if rv := item.get("ratingCount"):
            parts.append(f"({rv} reviews)")
        if s := item.get("source"):
            parts.append(f"@ {s}")
        return " | ".join(parts) if parts else item.get("snippet", "")
