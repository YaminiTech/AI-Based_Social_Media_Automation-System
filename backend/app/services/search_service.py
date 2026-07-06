import asyncio
import logging
from typing import Any, Dict, List

from app.services.openai_service import OpenAIService
from app.services.search_agent import SearchAgent
from app.services.web_scraper import WebScraper
from app.services.content_extractor import ContentExtractor
from app.services.source_ranker import SourceRanker

logger = logging.getLogger(__name__)


class SearchService:
    """
    Orchestrator class coordinating web search, concurrent page scraping,
    relevance ranking, and synthesis summaries via OpenAI.
    """

    def __init__(self, openai_service: OpenAIService) -> None:
        self.openai_service = openai_service
        self.search_agent = SearchAgent()
        self.web_scraper = WebScraper()
        self.content_extractor = ContentExtractor()
        self.source_ranker = SourceRanker()

    async def execute_search_flow(self, query: str) -> Dict[str, Any]:
        """
        Coordinates the full pipeline: search -> concurrent scraping -> content parsing -> ranking -> synthesis.
        """
        logger.info(f"Initiating search flow for query: {query}")

        # 1. Fetch top URLs via Search Agent
        search_results = await self.search_agent.perform_search(query, self.openai_service)
        if not search_results:
            return {
                "answer": "I performed a search but could not retrieve any relevant web pages. Please try another query.",
                "sources": [],
                "raw_data": {}
            }

        # 2. Concurrently scrape each target URL
        urls = [res["url"] for res in search_results[:5]]
        logger.info(f"Targeting {len(urls)} URLs for concurrent scraping: {urls}")
        
        scrape_tasks = [self.web_scraper.scrape_url(url) for url in urls]
        html_contents = await asyncio.gather(*scrape_tasks)

        # 3. Extract readable text body blocks
        scraped_sources = []
        for i, html in enumerate(html_contents):
            url = urls[i]
            if not html:
                continue
            parsed = self.content_extractor.extract_content(html)
            if parsed["content"]:
                scraped_sources.append({
                    "title": parsed["title"],
                    "url": url,
                    "content": parsed["content"]
                })

        # 4. Rank sources based on matching relevancy scores
        ranked_sources = self.source_ranker.rank_sources(query, scraped_sources)
        if not ranked_sources:
            # Fall back to using search result snippets if actual page scraping returned empty text
            logger.warning("Scraped body texts were empty. Falling back to search snippets for ranking.")
            ranked_sources = self.source_ranker.rank_sources(
                query, 
                [{"title": r["title"], "url": r["url"], "content": r["description"]} for r in search_results]
            )

        # 5. Synthesize summary with inline citations using OpenAI
        # Format sources as reference blocks
        sources_context = ""
        for idx, src in enumerate(ranked_sources):
            sources_context += f"Source [{idx + 1}]:\nTitle: {src['title']}\nURL: {src['url']}\nSnippet: {src['content'][:1500]}\n\n"

        prompt = [
            {
                "role": "system",
                "content": (
                    "You are a Perplexity-style AI research assistant. Your task is to extract exact actual factual data from the web sources context.\n"
                    "CRITICAL RULES:\n"
                    "1. For categories like Weather, Finance, and Real Estate, you MUST locate and extract exact actual factual values (e.g. prices, temperatures). For News, Sports, and General categories, extract all key updates, events, headlines, and detailed findings.\n"
                    "2. For numerical/financial data, cross-reference against at least 2 distinct sources to confirm accuracy. For news, events, and general topics, list all key updates and reports from the context even if they appear in only one source, to ensure comprehensive coverage of what the user asked.\n"
                    "3. NEVER respond with advice or messages telling users to 'Visit CoinDesk', 'Check AccuWeather', or other financial/news sites for updates. Return the exact values directly.\n"
                    "4. You MUST replace all placeholders (like \"<price>\", \"<timestamp>\", \"value\") with the actual extracted factual values and numbers. DO NOT output the word 'value' literally.\n"
                    "5. Your response MUST be a single clean, valid JSON object. Do not include any markdown code fences (like ```json or ```), conversational greeting, summary text, introduction, or explanations outside the JSON structure. The output must parse as valid JSON.\n"
                    "   Format the JSON object to include the following keys:\n"
                    "   - \"search_metadata\": {\n"
                    "       \"query\": \"<the original user query>\",\n"
                    "       \"category\": \"<Weather | Finance | Real Estate | Sports | News | General>\"\n"
                    "     }\n"
                    "   - \"results\": [\n"
                    "       {\n"
                    "         \"title\": \"<the primary name, listing title, news headline, or item name>\",\n"
                    "         \"details\": {\n"
                    "           // dynamic key-value pairs appropriate for the category, e.g.:\n"
                    "           // Weather: \"temperature\", \"humidity\", \"condition\"\n"
                    "           // Finance: \"price_usd\", \"change_24h\", \"market_cap\"\n"
                    "           // Real Estate: \"price\", \"location\", \"area\", \"features\"\n"
                    "           // Sports: \"score\", \"opponent\", \"status\"\n"
                    "           // News/General: relevant key details\n"
                    "         },\n"
                    "         \"description\": \"<detailed description or snippet of the item with citations, e.g., [2]>\",\n"
                    "         \"citations\": [1, 2] // array of integers matching the cited sources indexes\n"
                    "       }\n"
                    "     ]\n"
                    "6. Links should not be written directly in the JSON values; they must be referenced only as supporting sources (e.g. [1]).\n"
                    "7. DO NOT limit the amount of detailed information. Extract and present ALL relevant factual data, statistics, comparative parameters, and listings found in the sources context. Do not summarize/truncate to just 2 or 3 items if more details are available. Provide comprehensive coverage of all compiled findings."
                )
            },
            {
                "role": "user",
                "content": (
                    f"User Query: {query}\n\n"
                    f"Web Sources Context:\n"
                    f"{sources_context}"
                )
            }
        ]

        try:
            summary = await self.openai_service.get_chat_completion(prompt, temperature=0.3, json_mode=True)
            summary = f"```json\n{summary.strip()}\n```"
        except Exception as e:
            logger.error(f"Failed to synthesize search results summary: {e}")
            summary = f"I retrieved information regarding your request, but I encountered an error formulating a summary: {str(e)}"

        # 6. Format sources response list
        sources_response = []
        for idx, src in enumerate(ranked_sources):
            # Extract snippet for citation preview
            desc = src.get("content", "")[:180] + "..." if len(src.get("content", "")) > 180 else src.get("content", "")
            sources_response.append({
                "title": f"[{idx + 1}] {src['title']}",
                "url": src["url"],
                "description": desc
            })

        # 7. Compile complete response payload
        return {
            "answer": summary,
            "sources": sources_response,
            "raw_data": {
                "search_query": query,
                "sources_scraped": len(scraped_sources),
                "sources_ranked": len(ranked_sources),
                "full_ranked_payloads": ranked_sources
            }
        }
