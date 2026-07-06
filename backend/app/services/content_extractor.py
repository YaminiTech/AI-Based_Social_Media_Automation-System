import logging
import re
from typing import Dict
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


class ContentExtractor:
    """
    Service responsible for parsing HTML and extracting clean, readable content.
    """

    def extract_content(self, html_content: str) -> Dict[str, str]:
        """
        Parses raw HTML to extract the title and main body content.
        """
        if not html_content.strip():
            return {"title": "", "content": ""}

        try:
            soup = BeautifulSoup(html_content, "html.parser")

            # Extract title
            title = ""
            if soup.title and soup.title.string:
                title = soup.title.string.strip()
            elif soup.h1:
                title = soup.h1.get_text().strip()

            # Clean and prune layout tags that do not contain readable article content
            unwanted_selectors = [
                "script", "style", "nav", "header", "footer", "aside", 
                "form", "iframe", "noscript", ".navigation", ".menu", 
                ".sidebar", ".ads", ".footer", "#footer", "#header"
            ]
            for selector in unwanted_selectors:
                for element in soup.select(selector):
                    element.decompose()

            # Fall back to decomposing standard layout tags directly if selectors didn't match
            for tag in ["script", "style", "noscript", "nav", "footer", "header"]:
                for element in soup.find_all(tag):
                    element.decompose()

            # Extract textual sentences
            text_blocks = []
            # Prioritize header and structural blocks
            for p in soup.find_all(["p", "h1", "h2", "h3", "h4", "li"]):
                block_text = p.get_text().strip()
                if block_text and len(block_text) > 15:  # Skip trivial texts
                    text_blocks.append(block_text)

            # Combine and normalize extra spaces
            body_text = "\n".join(text_blocks)
            body_text = re.sub(r"\s+", " ", body_text)
            body_text = re.sub(r"\n+", "\n", body_text).strip()

            # Limit size to prevent token limits on OpenAI completions
            body_text = body_text[:4000]

            return {
                "title": title or "Web Article",
                "content": body_text
            }

        except Exception as e:
            logger.error(f"Error parsing HTML text content: {e}")
            return {"title": "", "content": ""}
