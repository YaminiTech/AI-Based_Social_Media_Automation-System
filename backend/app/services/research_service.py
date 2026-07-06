import logging
from typing import Dict, Any
from app.services.openai_service import OpenAIService
from app.services.research_coordinator import ResearchCoordinator
from app.services.logging_service import StructuredLogger

logger = StructuredLogger("app.services.research_service")


class ResearchService:
    """
    Orchestration entrypoint coordinating the entire multi-agent research workflow.
    """

    def __init__(self, openai_service: OpenAIService) -> None:
        self.openai_service = openai_service
        self.coordinator = ResearchCoordinator(openai_service)

    async def execute_research_flow(self, query: str, force_deep: bool = False) -> Dict[str, Any]:
        """
        Executes the coordinated multi-agent workflow.
        """
        logger.info(f"Executing multi-agent research flow for query: '{query}', Deep Research={force_deep}")
        return await self.coordinator.coordinate_research(query, force_deep)
