import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional, Dict
import redis.asyncio as aioredis
from sqlalchemy import select, delete

from app.core.config import settings
from app.database.connection import AsyncSessionLocal
from app.models.search_cache import SearchCache
from app.services.logging_service import StructuredLogger

logger = StructuredLogger("app.services.cache_service")


class CacheService:
    """
    Production-ready caching service supporting Redis with automated fallbacks to:
    1. Local database 'search_cache' table
    2. Local in-memory dictionary.
    """
    _instance: Optional["CacheService"] = None
    
    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super(CacheService, cls).__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if getattr(self, "_initialized", False):
            return
        
        self.redis_url = settings.REDIS_URL
        self.redis: Optional[aioredis.Redis] = None
        self.use_redis = False
        self._mem_cache: Dict[str, Dict[str, Any]] = {}
        self._initialized = True
        
        # Initialize connection task
        logger.info("Initializing CacheService connection...")

    async def connect_redis(self) -> bool:
        """
        Asynchronously attempts to ping and configure the Redis connection.
        """
        try:
            self.redis = aioredis.from_url(self.redis_url, decode_responses=True)
            # Try to ping
            await self.redis.ping()
            self.use_redis = True
            logger.info("Redis cache connected successfully.")
            return True
        except Exception as e:
            self.use_redis = False
            logger.warning(
                f"Could not connect to Redis at {self.redis_url}. "
                f"Falling back to local Database and Memory caching. Error: {e}"
            )
            return False

    async def get(self, key: str) -> Optional[Any]:
        """
        Retrieves cached result by key.
        """
        now = datetime.now(timezone.utc)
        
        # 1. Try Redis
        if self.use_redis and self.redis:
            try:
                cached_val = await self.redis.get(key)
                if cached_val:
                    logger.info(f"Cache HIT (Redis) for key: {key}")
                    return json.loads(cached_val)
            except Exception as e:
                logger.error(f"Redis get failed for key {key}. Falling back. Error: {e}")
                self.use_redis = False  # Temporarily disable Redis

        # 2. Try In-Memory Cache
        if key in self._mem_cache:
            entry = self._mem_cache[key]
            if entry["expires_at"] > now:
                logger.info(f"Cache HIT (In-Memory) for key: {key}")
                return entry["val"]
            else:
                # Expired - remove from memory
                del self._mem_cache[key]

        # 3. Try DB Cache
        try:
            async with AsyncSessionLocal() as session:
                stmt = select(SearchCache).where(SearchCache.query == key)
                result = await session.execute(stmt)
                db_cache = result.scalar_one_or_none()
                
                if db_cache:
                    # Check timezone-aware dates
                    expires_at = db_cache.expires_at
                    if expires_at.tzinfo is None:
                        expires_at = expires_at.replace(tzinfo=timezone.utc)
                        
                    if expires_at > now:
                        logger.info(f"Cache HIT (Database Table) for key: {key}")
                        # Store in-memory for faster access next time
                        self._mem_cache[key] = {"val": db_cache.response_json, "expires_at": expires_at}
                        return db_cache.response_json
                    else:
                        # Clean up expired DB record
                        await session.execute(delete(SearchCache).where(SearchCache.id == db_cache.id))
                        await session.commit()
        except Exception as e:
            logger.error(f"Database cache lookup failed for key {key}: {e}")

        logger.info(f"Cache MISS for key: {key}")
        return None

    async def set(self, key: str, value: Any, expire_seconds: int = 3600) -> None:
        """
        Stores key and value in caches with expiration limit.
        """
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=expire_seconds)
        
        # 1. Update In-Memory Cache
        self._mem_cache[key] = {"val": value, "expires_at": expires_at}

        # 2. Try setting in Redis
        if self.use_redis and self.redis:
            try:
                serialized = json.dumps(value)
                await self.redis.set(key, serialized, ex=expire_seconds)
                logger.info(f"Cached successfully (Redis) for key: {key}")
            except Exception as e:
                logger.error(f"Redis set failed for key {key}: {e}")
                self.use_redis = False

        # 3. Update DB Cache
        try:
            async with AsyncSessionLocal() as session:
                # Retrieve or update
                stmt = select(SearchCache).where(SearchCache.query == key)
                result = await session.execute(stmt)
                db_cache = result.scalar_one_or_none()
                
                if db_cache:
                    db_cache.response_json = value
                    db_cache.expires_at = expires_at
                else:
                    db_cache = SearchCache(
                        query=key,
                        response_json=value,
                        expires_at=expires_at
                    )
                    session.add(db_cache)
                await session.commit()
                logger.info(f"Cached successfully (Database Table) for key: {key}")
        except Exception as e:
            logger.error(f"Database cache set failed for key {key}: {e}")

    async def delete(self, key: str) -> None:
        """
        Removes key from all caching layers.
        """
        # Memory
        if key in self._mem_cache:
            del self._mem_cache[key]
            
        # Redis
        if self.use_redis and self.redis:
            try:
                await self.redis.delete(key)
            except Exception as e:
                logger.error(f"Redis delete failed for key {key}: {e}")
                self.use_redis = False
                
        # DB
        try:
            async with AsyncSessionLocal() as session:
                await session.execute(delete(SearchCache).where(SearchCache.query == key))
                await session.commit()
        except Exception as e:
            logger.error(f"Database cache delete failed for key {key}: {e}")
            
    async def clear_expired(self) -> int:
        """
        Prunes expired cache entries.
        """
        now = datetime.now(timezone.utc)
        
        # Memory
        self._mem_cache = {k: v for k, v in self._mem_cache.items() if v["expires_at"] > now}
        
        # DB
        try:
            async with AsyncSessionLocal() as session:
                stmt = delete(SearchCache).where(SearchCache.expires_at < now)
                result = await session.execute(stmt)
                await session.commit()
                return result.rowcount
        except Exception as e:
            logger.error(f"Database cache clear_expired failed: {e}")
            return 0
