import logging
from app.services.openai_service import OpenAIService

logger = logging.getLogger(__name__)


class RouterService:
    """
    Service responsible for deciding if queries require real-time web searches.
    """

    def __init__(self, openai_service: OpenAIService) -> None:
        self.openai_service = openai_service

    async def determine_routing(self, query: str) -> str:
        """
        Classifies query into either 'search' or 'general'.
        Uses fast keyword matching first, falling back to LLM analysis.
        """
        q_lower = query.lower()

        # Step 1: Rule-based fast keywords check (weather, news, stock, price, sports, etc.)
        live_triggers = [
            "latest", "current", "news", "price", "weather", "sports", 
            "score", "today", "yesterday", "recent", "stock", "bitcoin",
            "crypto", "market", "happenings", "who is", "what happened"
        ]
        if any(trigger in q_lower for trigger in live_triggers):
            logger.info(f"Fast routing matched live trigger for query: {query}")
            return "search"

        # Step 2: LLM intent classification fallback
        try:
            prompt = [
                {
                    "role": "system",
                    "content": (
                        "You are an intent routing classifier. Decide if the user's question "
                        "requires up-to-date real-time search information from the web (e.g. current events, recent news, "
                        "live numbers, market indices, or modern data post-2023) or if it's a general question that can "
                        "be answered with static reasoning/knowledge (e.g. coding advice, historical summaries, translations).\n"
                        "Respond with ONLY one word: 'search' or 'general'."
                    ),
                },
                {"role": "user", "content": query},
            ]
            response = await self.openai_service.get_chat_completion(prompt, temperature=0.0)
            decision = response.strip().lower().replace("'", "").replace('"', "")
            if decision in ["search", "general"]:
                logger.info(f"LLM routed query to: {decision}")
                return decision
        except Exception as e:
            logger.error(f"Error during intent classification: {e}")

        # Safe default
        return "general"
