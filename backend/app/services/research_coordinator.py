import logging
from typing import Dict, Any, List, Optional
from app.services.router_agent import RouterAgent
from app.services.research_agent import ResearchAgent
from app.services.source_verification_agent import SourceVerificationAgent
from app.services.fact_checker_agent import FactCheckerAgent
from app.services.confidence_service import ConfidenceService
from app.services.response_agent import ResponseAgent
from app.services.openai_service import OpenAIService
from app.services.logging_service import StructuredLogger

logger = StructuredLogger("app.services.research_coordinator")


class ResearchCoordinator:
    """
    Coordinator responsible for orchestrating the multi-agent execution pipeline.
    """

    def __init__(self, openai_service: OpenAIService) -> None:
        self.openai_service = openai_service
        self.router = RouterAgent(openai_service)
        self.researcher = ResearchAgent()
        self.verifier = SourceVerificationAgent()
        self.fact_checker = FactCheckerAgent(openai_service)
        self.confidence_service = ConfidenceService()
        self.responder = ResponseAgent(openai_service)

    async def coordinate_research(self, query: str, force_deep: bool = False) -> Dict[str, Any]:
        """
        Coordinates the pipeline: Intent Routing -> Multi-Search -> Verification -> Fact Checking -> Confidence -> Synthesis.
        """
        logger.info(f"Coordinating research pipeline for query: '{query}'")

        # 1. Determine task type
        task_type = await self.router.route_query(query)
        if force_deep and task_type == "standard_search":
            task_type = "deep_research"

        # Determine sub-queries based on task type (e.g. comparative queries run separate searches)
        search_queries = [query]
        if task_type == "comparative_analysis":
            # Formulate sub-queries for comparison
            search_queries = await self._generate_comparative_sub_queries(query)
        elif task_type == "deep_research":
            # Expand into detailed aspects
            search_queries = await self._generate_deep_research_sub_queries(query)

        # 2. Gather information in parallel
        scraped_sources = await self.researcher.execute_multi_search(search_queries)
        if not scraped_sources:
            return {
                "answer": "No sources could be loaded for this query. Please try another query.",
                "confidence": 0,
                "sources": [],
                "supporting_evidence": [],
                "raw_data": {}
            }

        # 3. Source scoring & verification
        scored_sources = self.verifier.score_sources(query, scraped_sources)

        # 4. Fact checking & cross-source validation
        verification_payload = await self.fact_checker.verify_facts(query, scored_sources)
        agreements = verification_payload.get("agreements", [])
        disagreements = verification_payload.get("disagreements", [])
        supporting_evidence = verification_payload.get("supporting_evidence", [])

        # 5. Compute confidence index
        confidence_score = self.confidence_service.calculate_confidence(
            scored_sources=scored_sources,
            agreements=agreements,
            disagreements=disagreements
        )

        # 6. Generate final report summary
        report_text = await self.responder.generate_report(
            query=query,
            scored_sources=scored_sources,
            agreements=agreements,
            disagreements=disagreements,
            supporting_evidence=supporting_evidence,
            confidence_score=confidence_score,
            task_type=task_type
        )

        # 7. Formulate structured response sources format
        sources_response = []
        for idx, src in enumerate(scored_sources):
            desc = src.get("content", "")[:180] + "..." if len(src.get("content", "")) > 180 else src.get("content", "")
            sources_response.append({
                "title": f"[{idx + 1}] {src['title']}",
                "url": src["url"],
                "description": desc,
                "source_score": src.get("source_score", 60)
            })

        return {
            "answer": report_text,
            "confidence": confidence_score,
            "sources": sources_response,
            "supporting_evidence": supporting_evidence,
            "raw_data": {
                "task_type": task_type,
                "search_queries": search_queries,
                "agreements": agreements,
                "disagreements": disagreements,
                "total_sources_scored": len(scored_sources)
            }
        }

    async def _generate_comparative_sub_queries(self, query: str) -> List[str]:
        """
        Formulates sub-queries to query target subjects separately.
        """
        try:
            prompt = [
                {
                    "role": "system",
                    "content": (
                        "You are a search query expansion agent. Formulate exactly two search queries "
                        "designed to gather target information for comparison. "
                        "Respond with ONLY the two queries separated by a newline."
                    )
                },
                {"role": "user", "content": query}
            ]
            response = await self.openai_service.get_chat_completion(prompt, temperature=0.0)
            lines = [line.strip() for line in response.split("\n") if line.strip()]
            if len(lines) >= 2:
                logger.info(f"Expanded comparative sub-queries: {lines[:2]}")
                return lines[:2]
        except Exception as e:
            logger.error(f"Failed to generate comparative sub-queries: {e}")
        return [query]

    async def _generate_deep_research_sub_queries(self, query: str) -> List[str]:
        """
        Formulates sub-queries to drill into different aspects.
        """
        try:
            prompt = [
                {
                    "role": "system",
                    "content": (
                        "You are a search query expansion agent. Formulate exactly three search queries "
                        "designed to investigate different aspects or parameters of the detailed query. "
                        "Respond with ONLY the three queries separated by a newline."
                    )
                },
                {"role": "user", "content": query}
            ]
            response = await self.openai_service.get_chat_completion(prompt, temperature=0.0)
            lines = [line.strip() for line in response.split("\n") if line.strip()]
            if len(lines) >= 2:
                logger.info(f"Expanded deep research sub-queries: {lines[:3]}")
                return lines[:3]
        except Exception as e:
            logger.error(f"Failed to generate deep research sub-queries: {e}")
        return [query]
