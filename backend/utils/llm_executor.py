"""P2: LLM 同步调用专用线程池

问题背景:
    orchestrator/agents/collaboration 中大量使用 `loop.run_in_executor(None, llm.invoke, ...)`
    来把同步的 LLM 调用包装成异步。`None` 表示用 asyncio 默认的 ThreadPoolExecutor,
    该池子同时还要服务于:
      - 数据库查询 (services/dashboard.py 等)
      - 工具函数执行 (agents/base.py 中 tool_func 调用)
      - 触发器检查 (services/triggers.py)
      - 定时清理 (main.py _cleanup_loop)

    LLM 调用是典型的"长 I/O 阻塞"(单次几秒到几十秒),如果多个并发请求同时
    触发 LLM 调用,会迅速占满默认线程池,导致数据库查询等其他同步任务排队等待,
    整个系统的尾延迟显著恶化。

解决方案:
    提供专用 ThreadPoolExecutor 给 LLM 调用,与其他同步任务隔离。
    - 默认线程数 = min(32, max(4, cpu_count * 2)),与 asyncio 默认池策略一致但独立
    - 支持环境变量 LLM_EXECUTOR_MAX_WORKERS 覆盖
    - 提供 run_llm(func, *args, **kwargs) 便捷函数
    - 提供 get_llm_executor() 拿到 executor 实例,配合 await loop.run_in_executor(executor, ...) 使用
    - 在 main.py 的 lifespan 中注册 graceful shutdown

使用示例:
    # 旧代码:
    response = await loop.run_in_executor(None, llm.invoke, messages)

    # 新代码:
    from utils.llm_executor import run_llm
    response = await run_llm(llm.invoke, messages)

    # 或者保留 run_in_executor 风格:
    from utils.llm_executor import get_llm_executor
    response = await loop.run_in_executor(get_llm_executor(), llm.invoke, messages)
"""
import asyncio
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, TypeVar
from loguru import logger


T = TypeVar("T")

# 单例 executor(线程安全初始化)
_llm_executor: ThreadPoolExecutor | None = None
_llm_executor_lock = threading.Lock()


def _get_max_workers() -> int:
    """计算 LLM executor 的最大线程数。

    策略:
      - 环境变量 LLM_EXECUTOR_MAX_WORKERS 优先
      - 否则默认 min(32, max(4, cpu_count * 2))
      - 与 asyncio 默认池规模一致,但完全隔离,避免互相影响
    """
    env_val = os.getenv("LLM_EXECUTOR_MAX_WORKERS")
    if env_val:
        try:
            n = int(env_val)
            if n > 0:
                return n
        except ValueError:
            logger.warning(f"[LLMExecutor] Invalid LLM_EXECUTOR_MAX_WORKERS={env_val}, using default")

    cpu = os.cpu_count() or 4
    return min(32, max(4, cpu * 2))


def get_llm_executor() -> ThreadPoolExecutor:
    """获取 LLM 专用线程池单例。

    项目硬约束:所有 LLM 同步调用(llm.invoke / llm_with_tools.invoke 等)
    必须通过此 executor 执行,禁止继续用 `run_in_executor(None, ...)`。
    """
    global _llm_executor
    if _llm_executor is None:
        with _llm_executor_lock:
            if _llm_executor is None:
                max_workers = _get_max_workers()
                _llm_executor = ThreadPoolExecutor(
                    max_workers=max_workers,
                    thread_name_prefix="llm-worker",
                )
                logger.info(
                    f"[LLMExecutor] Dedicated thread pool initialized "
                    f"(max_workers={max_workers}, separated from asyncio default executor)"
                )
    return _llm_executor


async def run_llm(func: Callable[..., T], *args: Any, **kwargs: Any) -> T:
    """在专用线程池中运行 LLM 同步调用。

    用法:
        response = await run_llm(llm.invoke, messages)
        response = await run_llm(llm_with_tools.invoke, messages)

    与 `await loop.run_in_executor(None, func, *args)` 的区别:
        - 使用专用线程池,不会阻塞数据库查询等其他同步任务
        - 支持 kwargs(loop.run_in_executor 不直接支持 kwargs,需要 lambda 包装)

    Args:
        func: 同步函数(通常是 llm.invoke 或 llm_with_tools.invoke)
        *args: 位置参数
        **kwargs: 关键字参数

    Returns:
        func 的返回值
    """
    loop = asyncio.get_running_loop()
    executor = get_llm_executor()

    if kwargs:
        # run_in_executor 不支持 kwargs,需要 lambda 包装
        return await loop.run_in_executor(executor, lambda: func(*args, **kwargs))
    else:
        return await loop.run_in_executor(executor, func, *args)


def shutdown_llm_executor(wait: bool = True) -> None:
    """关闭 LLM 线程池(在应用退出时调用)。

    Args:
        wait: 是否等待所有已提交任务完成(默认 True,确保不丢失正在执行的 LLM 调用)
    """
    global _llm_executor
    if _llm_executor is None:
        return
    with _llm_executor_lock:
        if _llm_executor is None:
            return
        logger.info("[LLMExecutor] Shutting down LLM thread pool "
                    f"(wait={wait}, pending tasks may be cancelled)")
        _llm_executor.shutdown(wait=wait, cancel_futures=False)
        _llm_executor = None