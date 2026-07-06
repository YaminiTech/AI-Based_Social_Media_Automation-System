import logging
from typing import Dict, List
from openai import AsyncOpenAI, OpenAIError

from app.core.config import settings

logger = logging.getLogger(__name__)


class OpenAIService:
    """
    Service wrapper for interacting with the OpenAI Chat Completions API.
    """

    def __init__(self) -> None:
        api_key = settings.OPENAI_API_KEY
        if not api_key:
            import os
            api_key = os.environ.get("OPENAI_API_KEY", "")

        # Use placeholder if empty to prevent immediate crash on import
        if not api_key:
            api_key = "EMPTY_API_KEY_PLACEHOLDER"

        self.client = AsyncOpenAI(api_key=api_key)

    async def get_chat_completion(
        self,
        messages: List[Dict[str, str]],
        model: str = "gpt-4o-mini",
        temperature: float = 0.7,
        json_mode: bool = False,
    ) -> str:
        """
        Submits chat history context to OpenAI to retrieve a textual reply.
        """
        if self.client.api_key == "EMPTY_API_KEY_PLACEHOLDER":
            raise ValueError(
                "OpenAI API Key is missing. Please set your OPENAI_API_KEY in the 'backend/.env' file."
            )

        try:
            kwargs = {
                "model": model,
                "messages": messages,  # type: ignore
                "temperature": temperature,
            }
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            response = await self.client.chat.completions.create(**kwargs)
            content = response.choices[0].message.content
            if content is None:
                raise ValueError("OpenAI API returned an empty completion response.")
            return content

        except OpenAIError as e:
            logger.error(f"OpenAI API request failed: {e}", exc_info=True)
            raise RuntimeError(f"OpenAI Service error: {str(e)}") from e
        except Exception as e:
            logger.error(f"Unexpected error in OpenAIService: {e}", exc_info=True)
            raise RuntimeError(f"AI Service processing error: {str(e)}") from e

    async def get_chat_completion_stream(
        self,
        messages: List[Dict[str, str]],
        model: str = "gpt-4o-mini",
        temperature: float = 0.7,
        json_mode: bool = False,
    ):
        """
        Yields tokens progressively from the OpenAI completions API.
        """
        if self.client.api_key == "EMPTY_API_KEY_PLACEHOLDER":
            raise ValueError(
                "OpenAI API Key is missing. Please set your OPENAI_API_KEY in the 'backend/.env' file."
            )

        try:
            kwargs = {
                "model": model,
                "messages": messages,  # type: ignore
                "temperature": temperature,
                "stream": True,
            }
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            stream = await self.client.chat.completions.create(**kwargs)
            async for chunk in stream:
                token = chunk.choices[0].delta.content
                if token:
                    yield token
        except OpenAIError as e:
            logger.error(f"OpenAI streaming API request failed: {e}", exc_info=True)
            raise RuntimeError(f"OpenAI Streaming Service error: {str(e)}") from e
        except Exception as e:
            logger.error(f"Unexpected error in OpenAIService streaming: {e}", exc_info=True)
            raise RuntimeError(f"AI Streaming Service processing error: {str(e)}") from e

