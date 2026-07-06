import logging
from typing import List, Optional, Any
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.search_history import SearchHistory
from app.models.search_result import SearchResult

logger = logging.getLogger(__name__)


class SearchHistoryService:
    """
    Service responsible for reading and writing search histories/results to SQLite.
    """

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def save_search(self, query: str, answer: str, response_json: dict) -> int:
        """
        Saves the query, summary, and raw results to search_results, and logs the query.
        Returns the ID of the saved SearchResult.
        """
        logger.info(f"Saving search log to database for query: {query}")
        
        # Save complete result payload
        result = SearchResult(query=query, answer=answer, response_json=response_json)
        self.db.add(result)
        
        # Log basic metadata history item
        history = SearchHistory(query=query)
        self.db.add(history)
        
        await self.db.commit()
        await self.db.refresh(result)
        return result.id

    async def save_research(self, query: str, report_json: dict, confidence_score: int, sources: List[dict]) -> int:
        """
        Saves the query, report, and confidence score to research_results,
        and saves each source score to source_scores.
        """
        logger.info(f"Saving research logs to database for query: {query}")
        
        from app.models.research_result import ResearchResult
        from app.models.source_score import SourceScore
        
        # Save complete result payload
        result = ResearchResult(query=query, report=report_json, confidence_score=confidence_score)
        self.db.add(result)
        
        # Log each source score evaluation
        for src in sources:
            source_url = src.get("url", "")
            score = src.get("source_score", 60)
            score_entry = SourceScore(source=source_url, score=score, query=query)
            self.db.add(score_entry)
            
        await self.db.commit()
        await self.db.refresh(result)
        return result.id

    async def get_history(self) -> List[SearchHistory]:
        """
        Retrieves full list of past user searches ordered by newest first.
        """
        stmt = select(SearchHistory).order_by(SearchHistory.created_at.desc())
        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def get_result_by_id(self, result_id: int) -> Optional[Any]:
        """
        Locates a specific search result or research result record by primary key.
        Negative result_id indicates a ResearchResult, positive indicates a SearchResult.
        """
        if result_id < 0:
            # Query research_results table
            from app.models.research_result import ResearchResult
            stmt2 = select(ResearchResult).where(ResearchResult.id == -result_id)
            res2 = await self.db.execute(stmt2)
            return res2.scalar_one_or_none()
        else:
            # Query search_results table
            stmt = select(SearchResult).where(SearchResult.id == result_id)
            res = await self.db.execute(stmt)
            return res.scalar_one_or_none()

