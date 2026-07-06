import asyncio
import logging
from typing import List, Dict, Any
from app.services.search_agent import SearchAgent
from app.services.web_scraper import WebScraper
from app.services.content_extractor import ContentExtractor
from app.services.logging_service import StructuredLogger

logger = StructuredLogger("app.services.research_agent")


class ResearchAgent:
    """
    Agent responsible for searching multiple sub-queries, scraping web page contents,
    and compiling consolidated datasets.
    """

    def __init__(self) -> None:
        self.search_agent = SearchAgent()
        self.web_scraper = WebScraper()
        self.content_extractor = ContentExtractor()

    async def execute_multi_search(self, queries: List[str]) -> List[Dict[str, Any]]:
        """
        Runs multiple searches in parallel, gathers URLs, scrapes contents, and compiles a clean research dataset.
        """
        logger.info(f"Initiating multi-search for queries: {queries}")
        
        # 1. Fetch search links in parallel
        search_tasks = [self.search_agent.perform_search(q) for q in queries]
        search_results_list = await asyncio.gather(*search_tasks)

        # Merge and deduplicate target URLs (keep top 3 URLs from each search query)
        seen_urls = set()
        target_urls = []
        
        for search_results in search_results_list:
            for result in search_results[:8]:
                url = result["url"]
                if url not in seen_urls and url.startswith("http"):
                    seen_urls.add(url)
                    target_urls.append(result)

        logger.info(f"Aggregated {len(target_urls)} distinct target URLs to scrape: {[r['url'] for r in target_urls]}")
        
        if not target_urls:
            return []

        # 2. Scrape pages in parallel
        scrape_tasks = [self.web_scraper.scrape_url(res["url"]) for res in target_urls]
        html_contents = await asyncio.gather(*scrape_tasks)

        # 3. Extract readable text bodies
        scraped_dataset = []
        for idx, html in enumerate(html_contents):
            item = target_urls[idx]
            url = item["url"]
            title = item["title"]
            snippet = item["description"]
            
            if html.strip():
                parsed = self.content_extractor.extract_content(html)
                content = parsed["content"] or snippet
                doc_title = parsed["title"] or title
            else:
                # Fallback to search result description if crawl failed
                content = snippet
                doc_title = title

            scraped_dataset.append({
                "title": doc_title,
                "url": url,
                "content": content
            })

        return scraped_dataset
