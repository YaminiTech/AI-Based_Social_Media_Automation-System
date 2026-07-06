import asyncio
import logging
from typing import Any, Optional

from app.services.logging_service import StructuredLogger

logger = StructuredLogger("app.services.task_service")


class TaskService:
    """
    Manages long-running operations and recurring background loops, such as
    database cache cleaning and non-blocking search caching updates.
    """
    _instance: Optional["TaskService"] = None

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super(TaskService, cls).__new__(cls)
            cls._instance.cleanup_task: Optional[asyncio.Task] = None
            cls._instance.is_running = False
        return cls._instance

    def start_periodic_cleanup(self, cache_service: Any, interval_seconds: int = 600) -> None:
        """
        Starts a background loop to clean expired cache records and logs.
        """
        if self.is_running:
            return
        
        self.is_running = True
        logger.info(f"Starting background cleanup loop running every {interval_seconds}s...")
        self.cleanup_task = asyncio.create_task(
            self._periodic_cleanup_loop(cache_service, interval_seconds)
        )

    def stop_periodic_cleanup(self) -> None:
        """
        Cancels the background cleanup task.
        """
        self.is_running = False
        if self.cleanup_task:
            self.cleanup_task.cancel()
            self.cleanup_task = None
        logger.info("Background cleanup loop stopped.")

    async def _periodic_cleanup_loop(self, cache_service: Any, interval_seconds: int) -> None:
        """
        Asynchronous loop executing clear_expired operations periodically.
        """
        while self.is_running:
            try:
                await asyncio.sleep(interval_seconds)
                logger.info("Triggering periodic background cleanup of expired cache entries...")
                removed_count = await cache_service.clear_expired()
                logger.info(f"Cleanup finished. Removed {removed_count} expired search cache items.")
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in periodic background cleanup loop: {e}", exc_info=True)

    def refresh_cache_in_background(
        self,
        query: str,
        search_service: Any,
        cache_service: Any,
        expire_seconds: int = 3600
    ) -> None:
        """
        Refreshes the search results cache non-blockingly.
        """
        logger.info(f"Scheduling background cache refresh for query: '{query}'")
        asyncio.create_task(
            self._run_cache_refresh(query, search_service, cache_service, expire_seconds)
        )

    async def _run_cache_refresh(
        self,
        query: str,
        search_service: Any,
        cache_service: Any,
        expire_seconds: int
    ) -> None:
        """
        Performs the scraping and synthesis in the background to update the cache.
        """
        try:
            logger.info(f"Executing background cache update for query: '{query}'")
            search_payload = await search_service.execute_search_flow(query)
            
            cache_key = f"search_cache:{query.lower().strip()}"
            await cache_service.set(cache_key, search_payload, expire_seconds=expire_seconds)
            logger.info(f"Background cache update complete for query: '{query}'")
        except Exception as e:
            logger.error(f"Failed background cache update for query '{query}': {e}", exc_info=True)
