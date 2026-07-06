import logging
import urllib.parse
from typing import Dict, Any, List
from app.services.logging_service import StructuredLogger

logger = StructuredLogger("app.services.source_verification_agent")


class SourceVerificationAgent:
    """
    Agent responsible for evaluating source quality, domain authority, relevance, and reliability scores.
    """

    def evaluate_source(self, query: str, title: str, url: str, content: str) -> int:
        """
        Calculates a reliability score (0-100) for a given web document source.
        """
        score = 50  # Baseline score

        try:
            parsed_url = urllib.parse.urlparse(url)
            domain = parsed_url.netloc.lower()
            scheme = parsed_url.scheme.lower()
        except Exception:
            domain = ""
            scheme = "http"

        # 1. Authority Scoring (Domain Ext)
        if domain.endswith(".gov") or ".gov." in domain:
            score += 35  # Official gov
        elif domain.endswith(".edu") or ".edu." in domain:
            score += 30  # Academic/university
        elif domain.endswith(".org") or ".org." in domain:
            score += 20  # Organization/non-profit
        elif any(keyword in domain for keyword in ["wikipedia", "reuters", "bloomberg", "bbc", "nytimes", "coindesk", "techcrunch", "github", "nature", "thelancet", "sciencedirect", "who.int", "ox.ac.uk", "researchgate", "springer", "wiley", "pubmed", "ncbi.nlm.nih"]):
            score += 25  # Premium/Known scientific/news/academic portals
        elif "blog" in url.lower() or "wordpress" in url.lower() or "blogspot" in url.lower():
            score -= 20  # Lower score for unknown blogs
        else:
            score += 15  # Modest boost for clean standard domains (.com, .net, etc.)
            
        # 2. Scheme/Reliability
        if scheme == "https":
            score += 5

        # 3. Content Relevance (Simple word matching)
        query_words = [w.lower() for w in query.split() if len(w) > 2]
        content_lower = content.lower()
        title_lower = title.lower()

        matches = 0
        for word in query_words:
            if word in title_lower:
                matches += 3
            if word in content_lower:
                matches += 1

        relevance_bonus = min(matches, 20)  # Max 20 relevance points
        score += relevance_bonus

        # Normalize score bounds
        final_score = max(min(score, 100), 10)
        
        logger.info(f"Verified source {domain}: Score={final_score} (Relevance bonus={relevance_bonus})")
        return final_score

    def score_sources(self, query: str, sources: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Evaluates and stamps scores on a list of raw documents.
        """
        scored_list = []
        for src in sources:
            score = self.evaluate_source(
                query=query,
                title=src.get("title", "Web Source"),
                url=src.get("url", ""),
                content=src.get("content", "")
            )
            src_copy = dict(src)
            src_copy["source_score"] = score
            scored_list.append(src_copy)

        # Sort desc by score
        scored_list.sort(key=lambda s: s["source_score"], reverse=True)
        return scored_list
