import logging
from sqlalchemy import select, func, desc
from typing import Any, Dict, List
from datetime import datetime, timezone

from app.database.connection import AsyncSessionLocal
from app.models.analytics import Analytics
from app.models.api_log import APILog
from app.services.logging_service import StructuredLogger

logger = StructuredLogger("app.services.analytics_service")


class AnalyticsService:
    """
    Service responsible for logging and gathering metrics for search analytics and API endpoint performance logs.
    """

    async def log_search(self, query: str, execution_time: float) -> None:
        """
        Logs a query search duration metrics record to the database.
        """
        try:
            async with AsyncSessionLocal() as session:
                record = Analytics(query=query, execution_time=execution_time)
                session.add(record)
                await session.commit()
                logger.info(f"Analytics Search Logged: '{query}' in {execution_time:.3f}s")
        except Exception as e:
            logger.error(f"Failed to log search analytics for query '{query}': {e}")

    async def log_api_call(self, endpoint: str, status: int, response_time: float) -> None:
        """
        Logs an API request execution metrics record to the database.
        """
        try:
            async with AsyncSessionLocal() as session:
                record = APILog(endpoint=endpoint, status=status, response_time=response_time)
                session.add(record)
                await session.commit()
                logger.info(f"API Call Logged: {endpoint} | Status {status} | Time {response_time:.3f}s")
        except Exception as e:
            logger.error(f"Failed to log API call analytics for {endpoint}: {e}")

    async def get_metrics(self, limit: int = 10) -> Dict[str, Any]:
        """
        Compiles backend analytics reports.
        """
        try:
            async with AsyncSessionLocal() as session:
                # 1. Most searched queries
                stmt_top_searches = (
                    select(Analytics.query, func.count(Analytics.id).label("count"), func.avg(Analytics.execution_time).label("avg_time"))
                    .group_by(Analytics.query)
                    .order_by(desc("count"))
                    .limit(limit)
                )
                res_searches = await session.execute(stmt_top_searches)
                top_searches = [
                    {"query": row[0], "count": row[1], "avg_execution_time": float(row[2])}
                    for row in res_searches
                ]

                # 2. General search stats
                stmt_general_search = select(
                    func.count(Analytics.id),
                    func.avg(Analytics.execution_time),
                    func.max(Analytics.execution_time)
                )
                res_general = await session.execute(stmt_general_search)
                gen_row = res_general.first()
                search_stats = {
                    "total_searches": gen_row[0] if gen_row else 0,
                    "avg_search_time": float(gen_row[1]) if gen_row and gen_row[1] else 0.0,
                    "max_search_time": float(gen_row[2]) if gen_row and gen_row[2] else 0.0
                }

                # 3. API endpoint logs summary
                stmt_api_stats = (
                    select(
                        APILog.endpoint,
                        func.count(APILog.id).label("calls"),
                        func.avg(APILog.response_time).label("avg_time"),
                        func.sum(func.case((APILog.status >= 400, 1), else_=0)).label("errors")
                    )
                    .group_by(APILog.endpoint)
                    .order_by(desc("calls"))
                )
                res_api = await session.execute(stmt_api_stats)
                api_metrics = []
                for row in res_api:
                    calls = row[1] or 0
                    errors = row[3] or 0
                    error_rate = (errors / calls * 100.0) if calls > 0 else 0.0
                    api_metrics.append({
                        "endpoint": row[0],
                        "total_calls": calls,
                        "avg_response_time": float(row[2]) if row[2] else 0.0,
                        "error_rate_percent": error_rate
                    })

                return {
                    "search_analytics": search_stats,
                    "popular_searches": top_searches,
                    "api_endpoints": api_metrics,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
        except Exception as e:
            logger.error(f"Failed to fetch analytics metrics: {e}")
            return {"error": str(e)}
