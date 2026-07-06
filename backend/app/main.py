# Reload trigger comment: search agent fallback updates
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.chat import router as chat_router
from app.core.config import settings
from app.database.base import Base
from app.database.connection import engine, get_db

# Import models to ensure they are registered on Base
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.search_result import SearchResult
from app.models.search_history import SearchHistory
from app.models.search_cache import SearchCache
from app.models.analytics import Analytics
from app.models.api_log import APILog
from app.models.research_result import ResearchResult
from app.models.source_score import SourceScore

# Import services
from app.services.cache_service import CacheService
from app.services.analytics_service import AnalyticsService
from app.services.search_queue import SearchQueue
from app.services.task_service import TaskService
from app.services.logging_service import StructuredLogger
from app.services.search_history_service import SearchHistoryService
from app.services.export_service import ExportService

logger = StructuredLogger("app.main")

# Singletons initialization
cache_service = CacheService()
analytics_service = AnalyticsService()
search_queue = SearchQueue(concurrency=2)
task_service = TaskService()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1. Asynchronously create tables on startup if they do not exist
    logger.info("Initializing database schemas...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database schema initialization complete.")

    # 2. Connect Redis cache
    await cache_service.connect_redis()

    # 3. Start Search Queue workers
    search_queue.start()

    # 4. Start Background cache cleanup loop (every 5 minutes)
    task_service.start_periodic_cleanup(cache_service, interval_seconds=300)

    yield

    # 5. Shutdown and clean up background tasks
    task_service.stop_periodic_cleanup()
    await search_queue.stop()
    logger.info("Application shutdown complete.")


app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS middleware config
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://.*",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Middlewares

@app.middleware("http")
async def rate_limiting_middleware(request: Request, call_next):
    """
    IP-based Rate Limiter (50 requests per minute).
    """
    # Exclude websocket path or API docs from rate limits if needed
    if request.url.path.startswith("/ws") or request.url.path in ["/docs", "/redoc", "/openapi.json"]:
        return await call_next(request)

    client_ip = request.client.host if request.client else "unknown"
    current_minute = int(time.time() / 60)
    limit_key = f"ratelimit:{client_ip}:{current_minute}"

    try:
        current_count = await cache_service.get(limit_key)
        if current_count is None:
            await cache_service.set(limit_key, 1, expire_seconds=60)
            current_count = 1
        else:
            current_count = int(current_count) + 1
            await cache_service.set(limit_key, current_count, expire_seconds=60)

        if current_count > 50:
            logger.warning(f"Rate limit exceeded for IP: {client_ip} on path {request.url.path}")
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Too many requests. Limit is 50 requests per minute. Please try again later."},
            )
    except Exception as e:
        logger.error(f"Rate limiting failure: {e}", exc_info=True)
        # Fail open: continue processing request if caching layer is completely broken

    return await call_next(request)


@app.middleware("http")
async def api_logging_middleware(request: Request, call_next):
    """
    Measures endpoint response times and logs requests to structured JSON and database api_logs.
    """
    start_time = time.time()
    
    # Process request
    response = await call_next(request)
    
    duration = time.time() - start_time
    path = request.url.path
    status_code = response.status_code

    # Log to DB asynchronously (except health and ws routes to avoid bloat)
    if not path.startswith("/ws") and path != "/health":
        # Launch DB logging in background to avoid blocking response delivery
        import asyncio
        asyncio.create_task(analytics_service.log_api_call(path, status_code, duration))

    # Structured JSON log
    logger.info(
        f"HTTP {request.method} {path} finished with status {status_code} in {duration:.3f}s",
        extra={
            "method": request.method,
            "path": path,
            "status_code": status_code,
            "duration": duration,
            "client_ip": request.client.host if request.client else "unknown",
        }
    )
    
    return response


# Include API routers under prefix '/chat' to match frontend api.ts expectations
app.include_router(chat_router, prefix="/chat", tags=["chat"])


@app.get("/health")
async def health_check():
    """Simple check for system health."""
    return {"status": "healthy", "project": settings.PROJECT_NAME}


@app.get("/export/json/{result_id}")
async def export_search_result(
    result_id: int,
    db: AsyncSession = Depends(get_db),
):
    """
    Downloads raw agent search JSON records for a specific search result.
    """
    history_service = SearchHistoryService(db)
    result = await history_service.get_result_by_id(result_id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Search result payload with ID {result_id} not found",
        )
    return ExportService.export_result_as_json_file(result)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """
    Catches all unhandled exceptions, logs them, and returns a sanitized JSON response.
    """
    logger.error(f"Global exception caught on {request.url.path}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An unexpected server error occurred. Please check logs."},
    )
