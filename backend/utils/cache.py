import json
import time
import threading
import asyncio
import functools
from typing import Any, Callable
from loguru import logger


def _make_cache_key(prefix: str, args: tuple, kwargs: dict) -> str:
    """生成确定性缓存键，使用 json.dumps 处理不可哈希参数"""
    try:
        args_str = json.dumps(args, default=str, ensure_ascii=False, sort_keys=True)
        kwargs_str = json.dumps(kwargs, default=str, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError):
        # 回退：使用 repr
        args_str = repr(args)
        kwargs_str = repr(sorted(kwargs.items()))
    return f"{prefix}:{args_str}:{kwargs_str}"


class TTLCache:
    def __init__(self, default_ttl: int = 60, max_size: int = 100):
        self._cache: dict[str, tuple[Any, float]] = {}
        self._default_ttl = default_ttl
        self._max_size = max_size
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        with self._lock:
            if key in self._cache:
                value, expire_at = self._cache[key]
                if time.time() < expire_at:
                    return value
                del self._cache[key]
        return None

    def set(self, key: str, value: Any, ttl: int | None = None):
        with self._lock:
            if len(self._cache) >= self._max_size:
                oldest_key = min(self._cache, key=lambda k: self._cache[k][1])
                del self._cache[oldest_key]
            self._cache[key] = (value, time.time() + (ttl or self._default_ttl))

    def invalidate(self, key: str):
        with self._lock:
            self._cache.pop(key, None)

    def invalidate_pattern(self, pattern: str):
        with self._lock:
            keys_to_remove = [k for k in self._cache if pattern in k]
            for k in keys_to_remove:
                del self._cache[k]

    def clear(self):
        with self._lock:
            self._cache.clear()

    def cached(self, ttl: int | None = None, key_prefix: str = ""):
        def decorator(func: Callable):
            @functools.wraps(func)
            async def async_wrapper(*args, **kwargs):
                cache_key = _make_cache_key(key_prefix or func.__name__, args, kwargs)
                result = self.get(cache_key)
                if result is not None:
                    return result
                result = await func(*args, **kwargs)
                self.set(cache_key, result, ttl=ttl)
                return result

            @functools.wraps(func)
            def sync_wrapper(*args, **kwargs):
                cache_key = _make_cache_key(key_prefix or func.__name__, args, kwargs)
                result = self.get(cache_key)
                if result is not None:
                    return result
                result = func(*args, **kwargs)
                self.set(cache_key, result, ttl=ttl)
                return result

            if asyncio.iscoroutinefunction(func):
                return async_wrapper
            return sync_wrapper
        return decorator


stats_cache = TTLCache(default_ttl=30, max_size=50)
dashboard_cache = TTLCache(default_ttl=60, max_size=20)
