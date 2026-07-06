import logging
from typing import Dict, Any
from app.services.openai_service import OpenAIService
from app.services.logging_service import StructuredLogger

logger = StructuredLogger("app.services.router_agent")


class RouterAgent:
    """
    Agent responsible for analyzing user queries and routing them to the correct research execution flows.
    Types: 'standard_search', 'deep_research', 'fact_verification', 'comparative_analysis'
    """

    def __init__(self, openai_service: OpenAIService) -> None:
        self.openai_service = openai_service

    async def route_query(self, query: str) -> str:
        """
        Analyses query text and returns task classification.
        """
        query_lower = query.lower()

        # Fast heuristics
        if any(w in query_lower for w in ["compare", "versus", "vs", "difference between", "comparison"]):
            logger.info(f"Fast heuristic classified query as comparative_analysis: {query}")
            return "comparative_analysis"
            
        if any(w in query_lower for w in ["verify", "is it true", "fact check", "myth", "debunk", "claim"]):
            logger.info(f"Fast heuristic classified query as fact_verification: {query}")
            return "fact_verification"
            
        if any(w in query_lower for w in ["deep research", "analyze in detail", "comprehensive analysis", "detailed report"]):
            logger.info(f"Fast heuristic classified query as deep_research: {query}")
            return "deep_research"

        try:
            prompt = [
                {
                    "role": "system",
                    "content": (
                        "You are an expert research query router agent.\n"
                        "Classify the user's research query into one of these exact categories:\n"
                        "- 'standard_search': simple lookup, current events, simple definitions.\n"
                        "- 'deep_research': detailed investigations, market research, open-ended studies.\n"
                        "- 'fact_verification': verifying a specific claim, testing if a statement is true/false.\n"
                        "- 'comparative_analysis': comparing multiple choices, cities, technologies, or parameters.\n"
                        "Respond with ONLY the classification string (no quotes or punctuation)."
                    )
                },
                {"role": "user", "content": query}
            ]
            response = await self.openai_service.get_chat_completion(prompt, temperature=0.0)
            decision = response.strip().lower().replace("'", "").replace('"', "")
            if decision in ["standard_search", "deep_research", "fact_verification", "comparative_analysis"]:
                logger.info(f"LLM routed query as: {decision}")
                return decision
        except Exception as e:
            logger.error(f"Failed to route query via LLM: {e}")

        # Safe fallback
        return "standard_search"
