import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


class SourceRanker:
    """
    Service responsible for scoring and ranking scraped pages.
    """

    def rank_sources(self, query: str, raw_sources: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Filters out low-quality pages and ranks sources by simple text term matching.
        """
        logger.info(f"Ranking {len(raw_sources)} sources for query: {query}")
        
        query_words = [w.lower() for w in query.split() if len(w) > 2]
        scored_sources = []

        for src in raw_sources:
            content = src.get("content", "").lower()
            title = src.get("title", "").lower()
            url = src.get("url", "").lower()

            if not content or len(content) < 15:
                continue  # Filter out trivial/failed pages

            # Score logic: match query tokens against title (weight 5) and content (weight 1)
            score = 0
            for word in query_words:
                if word in title:
                    score += 5
                score += content.count(word)
                if word in url:
                    score += 2

            src_copy = dict(src)
            src_copy["score"] = score
            scored_sources.append(src_copy)

        # Sort desc by score
        scored_sources.sort(key=lambda s: s["score"], reverse=True)

        # Remove scores field from return payloads and return top 4
        final_ranked = []
        seen_urls = set()
        
        for s in scored_sources:
            url = s["url"]
            if url in seen_urls:
                continue
            seen_urls.add(url)
            
            final_ranked.append({
                "title": s["title"],
                "url": s["url"],
                "content": s["content"]
            })

        return final_ranked[:4]
