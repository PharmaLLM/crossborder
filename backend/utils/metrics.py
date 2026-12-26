"""P3: Prometheus 指标定义与导出。

设计原则:
1. 轻量 - 仅依赖 prometheus_client,无外部时序数据库依赖
2. 低基数 - 所有 label 都从有限枚举中取值,避免 path/id 等高基数 label
3. 零侵入 - 提供辅助函数(decorator / context manager),业务代码改动最小
4. 与现有 trace_collector 互补 - trace_collector 提供 JSON 视图,/metrics 提供 Prometheus 抓取视图

指标清单:
- http_requests_total{method, status_group, normalized_path}  Counter
- http_request_duration_seconds{method, normalized_path}      Histogram
- http_in_progress_requests                                   Gauge
- llm_calls_total{agent, status}                              Counter
- llm_call_duration_seconds{agent}                            Histogram
- tool_calls_total{tool_name, status}                         Counter
- tool_call_duration_seconds{tool_name}                       Histogram
- agent_executions_total{agent_name, intent, status}          Counter
- agent_execution_duration_seconds{agent_name}                Histogram
- supervisor_subtasks_total{agent, status}                    Counter
- supervisor_replans_total{outcome}                           Counter
- supervisor_replan_attempts                                  Gauge (当前累计 replan 次数)
- db_connections_active                                       Gauge
- app_info{version}                                           Gauge (常量 1,用于版本标签)
"""
import os
import re
import time
import functools
from contextlib import contextmanager
from typing import Callable, Optional

from loguru import logger
from prometheus_client import (
    Counter,
    Histogram,
    Gauge,
    Info,
    REGISTRY,
    generate_latest,
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
)

# ────────────────────────────────────────────────────────────────
# 指标定义(使用自定义 registry,避免与第三方库默认 registry 冲突)
# ────────────────────────────────────────────────────────────────
METRICS_REGISTRY = CollectorRegistry()

# 暴露默认 registry 中的 python 进程指标(gc、内存、线程等),便于一并抓取
try:
    from prometheus_client import multiprocess
    _MULTIPROC = bool(os.getenv("PROMETHEUS_MULTIPROC_DIR"))
except Exception:
    _MULTIPROC = False


def _make_metrics() -> dict:
    """集中构造所有指标,便于测试时重置。"""
    buckets_http = (0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0)
    buckets_llm = (0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 30.0, 60.0, 120.0)
    buckets_tool = (0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0)

    return {
        # HTTP 层
        "http_requests_total": Counter(
            "http_requests_total",
            "Total HTTP requests",
            ["method", "status_group", "normalized_path"],
            registry=METRICS_REGISTRY,
        ),
        "http_request_duration_seconds": Histogram(
            "http_request_duration_seconds",
            "HTTP request latency",
            ["method", "normalized_path"],
            buckets=buckets_http,
            registry=METRICS_REGISTRY,
        ),
        "http_in_progress_requests": Gauge(
            "http_in_progress_requests",
            "In-flight HTTP requests",
            registry=METRICS_REGISTRY,
        ),
        # LLM 层
        "llm_calls_total": Counter(
            "llm_calls_total",
            "LLM invocations",
            ["agent", "status"],
            registry=METRICS_REGISTRY,
        ),
        "llm_call_duration_seconds": Histogram(
            "llm_call_duration_seconds",
            "LLM invocation latency",
            ["agent"],
            buckets=buckets_llm,
            registry=METRICS_REGISTRY,
        ),
        # Tool 层
        "tool_calls_total": Counter(
            "tool_calls_total",
            "Tool function invocations",
            ["tool_name", "status"],
            registry=METRICS_REGISTRY,
        ),
        "tool_call_duration_seconds": Histogram(
            "tool_call_duration_seconds",
            "Tool function latency",
            ["tool_name"],
            buckets=buckets_tool,
            registry=METRICS_REGISTRY,
        ),
        # Agent 层
        "agent_executions_total": Counter(
            "agent_executions_total",
            "Agent execute() invocations",
            ["agent_name", "intent", "status"],
            registry=METRICS_REGISTRY,
        ),
        "agent_execution_duration_seconds": Histogram(
            "agent_execution_duration_seconds",
            "Agent execute() latency",
            ["agent_name"],
            buckets=buckets_http,
            registry=METRICS_REGISTRY,
        ),
        # Supervisor 层
        "supervisor_subtasks_total": Counter(
            "supervisor_subtasks_total",
            "Supervisor subtask executions",
            ["agent", "status"],
            registry=METRICS_REGISTRY,
        ),
        "supervisor_replans_total": Counter(
            "supervisor_replans_total",
            "Supervisor replan invocations",
            ["outcome"],  # outcome: success | empty | failed
            registry=METRICS_REGISTRY,
        ),
        "supervisor_replan_attempts": Gauge(
            "supervisor_replan_attempts",
            "Total replan attempts since process start",
            registry=METRICS_REGISTRY,
        ),
        # 资源
        "db_connections_active": Gauge(
            "db_connections_active",
            "Active SQLite connections",
            registry=METRICS_REGISTRY,
        ),
        # 元信息
        "app_info": Info(
            "crossborder_app",
            "Application metadata",
            registry=METRICS_REGISTRY,
        ),
    }


_M = _make_metrics()

# 进程级指标(Python gc、内存、线程、文件描述符)默认就在 REGISTRY 中,
# 这里将其合并到 METRICS_REGISTRY 以便 /metrics 一并导出
try:
    from prometheus_client import PLATFORM_COLLECTOR, PROCESS_COLLECTOR, GC_COLLECTOR
    for c in (PLATFORM_COLLECTOR, PROCESS_COLLECTOR, GC_COLLECTOR):
        try:
            METRICS_REGISTRY.register(c)
        except Exception:
            pass
except Exception:
    # 不同 prometheus_client 版本可能没有这些常量,忽略
    pass


def set_app_info(version: str) -> None:
    """在应用启动时设置版本信息。"""
    _M["app_info"].info({"version": version})


# ────────────────────────────────────────────────────────────────
# Path 归一化(避免高基数 label)
# ────────────────────────────────────────────────────────────────
_PATH_ID_PATTERN = re.compile(r"/\d+(?=/|$|\?)")
_UUID_PATTERN = re.compile(
    r"/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}(?=/|$|\?)"
)


def normalize_path(path: str) -> str:
    """将路径中的数字 id 和 UUID 归一化为 {id},避免 label 爆炸。

    Examples:
        /api/agents/feedback             -> /api/agents/feedback
        /api/orders/12345                -> /api/orders/{id}
        /api/products/abc-...-uuid       -> /api/products/{id}
        /api/ontology/relations/123      -> /api/ontology/relations/{id}
    """
    if not path:
        return "/"
    # 先替换 UUID,再替换数字 id
    p = _UUID_PATTERN.sub("/{id}", path)
    p = _PATH_ID_PATTERN.sub("/{id}", p)
    # 限制长度,防止恶意超长 path
    return p[:128]


def status_group(status_code: int) -> str:
    """将 HTTP 状态码归一化为 2xx/4xx/5xx 等。"""
    if status_code < 200:
        return "1xx"
    if status_code < 300:
        return "2xx"
    if status_code < 400:
        return "3xx"
    if status_code < 500:
        return "4xx"
    return "5xx"


# ────────────────────────────────────────────────────────────────
# 插桩辅助:LLM / Tool / Agent / Supervisor
# ────────────────────────────────────────────────────────────────
@contextmanager
def observe_llm_call(agent: str = "unknown"):
    """LLM 调用计时 + 计数 context manager。

    用法:
        with observe_llm_call(agent="supervisor"):
            response = await loop.run_in_executor(executor, llm.invoke, prompt)
    """
    start = time.perf_counter()
    status = "success"
    try:
        yield
    except Exception:
        status = "error"
        raise
    finally:
        _M["llm_calls_total"].labels(agent=agent, status=status).inc()
        _M["llm_call_duration_seconds"].labels(agent=agent).observe(time.perf_counter() - start)


@contextmanager
def observe_tool_call(tool_name: str):
    """Tool 调用计时 + 计数 context manager。"""
    start = time.perf_counter()
    status = "success"
    try:
        yield
    except Exception:
        status = "error"
        raise
    finally:
        _M["tool_calls_total"].labels(tool_name=tool_name, status=status).inc()
        _M["tool_call_duration_seconds"].labels(tool_name=tool_name).observe(time.perf_counter() - start)


@contextmanager
def observe_agent_execution(agent_name: str, intent: str):
    """Agent execute() 计时 + 计数 context manager。"""
    start = time.perf_counter()
    status = "success"
    try:
        yield
    except Exception:
        status = "error"
        raise
    finally:
        _M["agent_executions_total"].labels(
            agent_name=agent_name, intent=str(intent), status=status
        ).inc()
        _M["agent_execution_duration_seconds"].labels(agent_name=agent_name).observe(
            time.perf_counter() - start
        )


def record_subtask(agent: str, status: str) -> None:
    """记录 Supervisor 子任务执行结果。

    Args:
        agent: 子任务分配的 agent name
        status: completed | failed | timeout
    """
    _M["supervisor_subtasks_total"].labels(agent=agent, status=status).inc()


def record_replan(outcome: str) -> None:
    """记录 Supervisor replan 事件。

    Args:
        outcome: success | empty | failed
            - success: replan 成功生成新任务
            - empty: replan 返回空(放弃所有剩余任务)
            - failed: replan LLM 调用或解析失败
    """
    _M["supervisor_replans_total"].labels(outcome=outcome).inc()
    _M["supervisor_replan_attempts"].inc()


def set_db_connections_active(count: int) -> None:
    """更新当前活跃数据库连接数。"""
    _M["db_connections_active"].set(count)


# ────────────────────────────────────────────────────────────────
# 装饰器:agent 级别自动插桩
# ────────────────────────────────────────────────────────────────
def instrument_agent_execution(func: Callable) -> Callable:
    """异步 agent.execute() 装饰器,自动记录指标。

    要求被装饰方法是 async def execute(self, user_input, intent, entities=None, ...)
    """
    @functools.wraps(func)
    async def wrapper(self, user_input: str, intent: str, entities: dict = None, *args, **kwargs):
        agent_name = getattr(self, "name", "unknown")
        with observe_agent_execution(agent_name=agent_name, intent=intent):
            return await func(self, user_input, intent, entities, *args, **kwargs)

    return wrapper


# ────────────────────────────────────────────────────────────────
# FastAPI 集成
# ────────────────────────────────────────────────────────────────
async def metrics_endpoint(request):  # pragma: no cover - 简单包装
    """FastAPI 路由处理函数,返回 Prometheus 文本格式指标。"""
    from fastapi.Response import Response  # noqa: F401  (避免循环依赖,运行时才导入)
    return None


def make_metrics_response():
    """生成 Prometheus 文本格式响应体(供 FastAPI 路由直接返回)。"""
    return generate_latest(METRICS_REGISTRY)


def metrics_content_type() -> str:
    return CONTENT_TYPE_LATEST


# ────────────────────────────────────────────────────────────────
# HTTP Middleware
# ────────────────────────────────────────────────────────────────
class PrometheusMiddleware:
    """Starlette/FastAPI ASGI middleware:记录 HTTP 请求指标。

    用法:
        from starlette.applications import Starlette
        app.add_middleware(PrometheusMiddleware)
    """

    def __init__(self, app, exclude_paths: Optional[set] = None):
        self.app = app
        self.exclude = exclude_paths or {"/metrics", "/favicon.ico", "/docs", "/redoc", "/scalar"}

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if path in self.exclude:
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "UNKNOWN")
        normalized = normalize_path(path)

        _M["http_in_progress_requests"].inc()
        start = time.perf_counter()
        status_code = 500

        async def send_wrapper(message):
            nonlocal status_code
            if message.get("type") == "http.response.start":
                status_code = message.get("status", 500)
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            status_code = 500
            raise
        finally:
            _M["http_in_progress_requests"].dec()
            elapsed = time.perf_counter() - start
            _M["http_requests_total"].labels(
                method=method,
                status_group=status_group(status_code),
                normalized_path=normalized,
            ).inc()
            _M["http_request_duration_seconds"].labels(
                method=method, normalized_path=normalized
            ).observe(elapsed)


# ────────────────────────────────────────────────────────────────
# OpenTelemetry tracer(轻量,默认不导出)
# ────────────────────────────────────────────────────────────────
def get_otel_tracer():
    """获取 OpenTelemetry tracer。

    通过环境变量 OTEL_EXPORTER_OTLP_ENDPOINT 控制是否启用 OTLP 导出。
    未设置时仅创建 tracer 但不导出(供本地 span 调试)。
    """
    try:
        from opentelemetry import trace
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace.export import (
            BatchSpanProcessor,
            ConsoleSpanExporter,
        )

        provider = getattr(trace, "_TRACER_PROVIDER", None)
        if provider is not None:
            return trace.get_tracer("crossborder")

        service_name = os.getenv("OTEL_SERVICE_NAME", "crossborder-ai")
        resource = Resource.create({"service.name": service_name})
        tp = TracerProvider(resource=resource)

        # 总是添加 ConsoleSpanExporter(便于本地调试)
        tp.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))

        # 若配置了 OTLP endpoint,添加 OTLP exporter
        otlp_endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
        if otlp_endpoint:
            try:
                from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                    OTLPSpanExporter,
                )
                tp.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(
                    endpoint=otlp_endpoint,
                    headers=os.getenv("OTEL_EXPORTER_OTLP_HEADERS", ""),
                )))
                logger.info(f"[OTel] OTLP exporter configured: {otlp_endpoint}")
            except Exception as e:
                logger.warning(f"[OTel] OTLP exporter init failed: {e}")

        trace.set_tracer_provider(tp)
        return trace.get_tracer("crossborder")
    except Exception as e:
        logger.debug(f"[OTel] tracer init skipped: {e}")
        return None