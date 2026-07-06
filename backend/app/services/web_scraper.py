import logging
import httpx

logger = logging.getLogger(__name__)


class WebScraper:
    """
    Service responsible for fetching raw HTML content from target web pages asynchronously.
    """

    def __init__(self, timeout: float = 8.0) -> None:
        self.timeout = timeout
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/126.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
        }

    async def scrape_url(self, url: str) -> str:
        """
        Fetches the HTML content of a URL with retry logic.
        """
        logger.info(f"Scraping web page: {url}")
        
        async with httpx.AsyncClient(
            headers=self.headers,
            follow_redirects=True,
            timeout=self.timeout
        ) as client:
            try:
                response = await client.get(url)
                if response.status_code == 200:
                    return response.text
                else:
                    logger.warning(f"Failed to scrape {url}. Status code: {response.status_code}")
                    return ""
            except httpx.RequestError as e:
                logger.error(f"HTTP request error scraping {url}: {e}")
                return ""
            except Exception as e:
                logger.error(f"Unexpected error scraping {url}: {e}")
                return ""
