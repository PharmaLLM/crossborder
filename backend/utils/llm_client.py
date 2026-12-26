import time
import copy
import threading
import asyncio
from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage
from models.config import get_settings
from loguru import logger
from utils.llm_cache import llm_cache


class RateLimitError(Exception):
    pass


class TokenBucket:
    def __init__(self, rate: float = 2.0, capacity: int = 10):
        self.rate = rate
        self.capacity = capacity
        self._tokens = capacity
        self._last_time = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self, timeout: float = 30.0) -> bool:
        deadline = time.monotonic() + timeout
        while True:
            with self._lock:
                now = time.monotonic()
                self._tokens = min(self.capacity, self._tokens + (now - self._last_time) * self.rate)
                self._last_time = now
                if self._tokens >= 1:
                    self._tokens -= 1
                    return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.1)

    async def aacquire(self, timeout: float = 30.0) -> bool:
        """异步获取令牌，避免阻塞事件循环"""
        deadline = time.monotonic() + timeout
        while True:
            with self._lock:
                now = time.monotonic()
                self._tokens = min(self.capacity, self._tokens + (now - self._last_time) * self.rate)
                self._last_time = now
                if self._tokens >= 1:
                    self._tokens -= 1
                    return True
            if time.monotonic() >= deadline:
                return False
            await asyncio.sleep(0.1)


_rate_limiter = TokenBucket(rate=2.0, capacity=10)


class MockLLM:

    @staticmethod
    def invoke(prompt):
        return AIMessage(content="I'm currently running in development mode. Please configure an LLM API key for full functionality.")

    @staticmethod
    async def ainvoke(prompt):
        return AIMessage(content="I'm currently running in development mode. Please configure an LLM API key for full functionality.")

    @staticmethod
    def stream(prompt):
        yield AIMessageChunk(content="Development mode response.")


def _create_llm(streaming: bool = False, model_name: str | None = None):
    settings = get_settings()

    if not settings.llm_api_key or settings.llm_api_key == "nvidia-api-key-placeholder":
        logger.warning("LLM_API_KEY not configured, using mock LLM for development")
        return MockLLM()

    api_url = settings.llm_api_url
    base_url = api_url.replace("/chat/completions", "") if api_url.endswith("/chat/completions") else api_url

    model_kwargs = {}
    model_name = model_name or settings.llm_model
    model_name_lower = model_name.lower()
    if "qwen" in model_name_lower:
        model_kwargs["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}

    return init_chat_model(
        model=model_name,
        model_provider="openai",
        api_key=settings.llm_api_key,
        base_url=base_url,
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_tokens,
        streaming=streaming,
        **model_kwargs,
    )


def _invoke_with_retry(llm, messages, max_retries: int = 3, **kwargs):
    for attempt in range(max_retries):
        if not _rate_limiter.acquire(timeout=30):
            raise RateLimitError("LLM rate limiter timeout")

        try:
            return llm.invoke(messages, **kwargs)
        except Exception as e:
            error_str = str(e).lower()
            is_rate_limit = "rate" in error_str or "429" in error_str or "throttl" in error_str
            is_timeout = "timeout" in error_str or "timed out" in error_str

            if is_rate_limit:
                wait = min(2 ** attempt * 2, 30)
                logger.warning(f"Rate limit hit, retrying in {wait}s (attempt {attempt + 1}/{max_retries})")
                time.sleep(wait)
                continue

            if is_timeout and attempt < max_retries - 1:
                wait = 2 ** attempt
                logger.warning(f"Timeout, retrying in {wait}s (attempt {attempt + 1}/{max_retries})")
                time.sleep(wait)
                continue

            if attempt < max_retries - 1:
                wait = 2 ** attempt
                logger.warning(f"LLM call failed: {e}, retrying in {wait}s (attempt {attempt + 1}/{max_retries})")
                time.sleep(wait)
                continue

            logger.error(f"LLM call failed after {max_retries} attempts: {e}")
            raise


async def _ainvoke_with_retry(llm, messages, max_retries: int = 3, **kwargs):
    import asyncio
    for attempt in range(max_retries):
        if not await _rate_limiter.aacquire(timeout=30):
            raise RateLimitError("LLM rate limiter timeout")

        try:
            return await llm.ainvoke(messages, **kwargs)
        except Exception as e:
            error_str = str(e).lower()
            is_rate_limit = "rate" in error_str or "429" in error_str or "throttl" in error_str
            is_timeout = "timeout" in error_str or "timed out" in error_str

            if is_rate_limit:
                wait = min(2 ** attempt * 2, 30)
                logger.warning(f"Rate limit hit, retrying in {wait}s (attempt {attempt + 1}/{max_retries})")
                await asyncio.sleep(wait)
                continue

            if is_timeout and attempt < max_retries - 1:
                wait = 2 ** attempt
                logger.warning(f"Timeout, retrying in {wait}s (attempt {attempt + 1}/{max_retries})")
                await asyncio.sleep(wait)
                continue

            if attempt < max_retries - 1:
                wait = 2 ** attempt
                logger.warning(f"LLM async call failed: {e}, retrying in {wait}s (attempt {attempt + 1}/{max_retries})")
                await asyncio.sleep(wait)
                continue

            logger.error(f"LLM async call failed after {max_retries} attempts: {e}")
            raise


class RobustLLM:
    """LLM wrapper with retry, rate limiting, and graceful degradation"""

    def __init__(self, streaming: bool = False, enable_cache: bool = True, model_name: str | None = None):
        self._llm = _create_llm(streaming=streaming, model_name=model_name)
        self._is_mock = isinstance(self._llm, MockLLM)
        self._enable_cache = enable_cache
        self._is_tool_bound = False
        self._model_name = model_name or get_settings().llm_model

    def _extract_query(self, messages) -> str:
        query = ""
        for msg in reversed(messages):
            if isinstance(msg, HumanMessage):
                content = msg.content
                query = content if isinstance(content, str) else str(content)
                break
        return query

    def _should_use_cache(self) -> bool:
        return self._enable_cache and not self._is_tool_bound

    @staticmethod
    def _fix_response(result):
        return result

    def invoke(self, messages, **kwargs):
        if self._is_mock:
            return self._llm.invoke(messages)
        if self._should_use_cache():
            query = self._extract_query(messages)
            if query:
                cached = llm_cache.lookup(query, intent="", model_name=self._model_name)
                if cached is not None:
                    logger.info(f"LLM cache hit (similarity=0.95+)")
                    return AIMessage(content=cached)
        try:
            result = _invoke_with_retry(self._llm, messages, **kwargs)
        except Exception as e:
            if getattr(self, "_fail_hard", False):
                raise
            logger.error(f"All retries exhausted, returning degraded response: {e}")
            return AIMessage(content=f"抱歉，AI服务暂时不可用，请稍后重试。错误信息：{str(e)[:100]}")
        result = self._fix_response(result)
        if self._should_use_cache():
            query = self._extract_query(messages)
            if query and isinstance(result, AIMessage) and result.content:
                llm_cache.store(query, result.content, intent="", model_name=self._model_name)
        return result

    async def ainvoke(self, messages, **kwargs):
        if self._is_mock:
            return await self._llm.ainvoke(messages)
        if self._should_use_cache():
            query = self._extract_query(messages)
            if query:
                cached = llm_cache.lookup(query, intent="", model_name=self._model_name)
                if cached is not None:
                    logger.info(f"LLM cache hit (similarity=0.95+)")
                    return AIMessage(content=cached)
        try:
            result = await _ainvoke_with_retry(self._llm, messages, **kwargs)
        except Exception as e:
            if getattr(self, "_fail_hard", False):
                raise
            logger.error(f"All async retries exhausted, returning degraded response: {e}")
            return AIMessage(content=f"抱歉，AI服务暂时不可用，请稍后重试。错误信息：{str(e)[:100]}")
        result = self._fix_response(result)
        if self._should_use_cache():
            query = self._extract_query(messages)
            if query and isinstance(result, AIMessage) and result.content:
                llm_cache.store(query, result.content, intent="", model_name=self._model_name)
        return result

    def stream(self, messages, **kwargs):
        if self._is_mock:
            return self._llm.stream(messages)
        try:
            for chunk in self._llm.stream(messages, **kwargs):
                yield chunk
        except Exception as e:
            logger.error(f"Stream failed: {e}")
            yield AIMessageChunk(content="抱歉，AI服务暂时不可用。")

    def bind_tools(self, tools, **kwargs):
        if self._is_mock:
            return self._llm
        bound = self._llm.bind_tools(tools, **kwargs)
        wrapper = RobustLLM.__new__(RobustLLM)
        wrapper._llm = bound
        wrapper._is_mock = False
        wrapper._enable_cache = self._enable_cache
        wrapper._is_tool_bound = True
        wrapper._model_name = self._model_name
        return wrapper


# 全局 LLM 实例缓存，避免重复创建
_llm_instance_cache: dict[str, RobustLLM] = {}
_llm_cache_lock = threading.Lock()


def get_llm():
    """获取流式 LLM 实例（单例模式）"""
    cache_key = "stream"
    with _llm_cache_lock:
        if cache_key not in _llm_instance_cache:
            _llm_instance_cache[cache_key] = RobustLLM(streaming=True)
        return _llm_instance_cache[cache_key]


def get_llm_no_stream():
    """获取非流式 LLM 实例（单例模式）"""
    cache_key = "no_stream"
    with _llm_cache_lock:
        if cache_key not in _llm_instance_cache:
            _llm_instance_cache[cache_key] = RobustLLM(streaming=False)
        return _llm_instance_cache[cache_key]


def get_task_llm(profile="standard"):
    """Profiles share the configured provider; unset tiers inherit the standard model."""
    if profile not in {"fast", "standard", "deep"}:
        raise ValueError("未知模型配置")
    settings = get_settings()
    model = {"fast": settings.llm_model_fast, "deep": settings.llm_model_deep,
             "standard": settings.llm_model}.get(profile) or settings.llm_model
    cache_key = f"task:{profile}:{model}"
    with _llm_cache_lock:
        if cache_key not in _llm_instance_cache:
            _llm_instance_cache[cache_key] = RobustLLM(enable_cache=False, model_name=model)
        return _llm_instance_cache[cache_key]
