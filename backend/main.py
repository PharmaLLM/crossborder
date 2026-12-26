import os
import sys
import time
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html, get_swagger_ui_oauth2_redirect_html
from fastapi.responses import HTMLResponse, Response
from loguru import logger

from middleware.error_handler import ErrorHandlerMiddleware
from models.config import settings
from models.schemas import api_tags_metadata
from services.triggers import trigger_scheduler
from api import all_routers
from websocket import ws_endpoint

# P3: 可观测性 - Prometheus 指标 + OpenTelemetry 追踪
from utils.metrics import (
    PrometheusMiddleware,
    make_metrics_response,
    metrics_content_type,
    set_app_info,
    get_otel_tracer,
)

# 结构化日志配置：JSON 格式输出，便于日志聚合系统解析
logger.remove()
logger.add(
    sys.stdout,
    format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} | {message}",
    level=os.getenv("LOG_LEVEL", "INFO"),
    serialize=os.getenv("LOG_JSON", "false").lower() == "true",
    backtrace=True,
    diagnose=False,
)

_start_time = time.time()
_scheduler_task = None
_trigger_task = None
_cleanup_task = None
_benchmark_task = None  # v2.1.0: benchmark daily aggregation


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _trigger_task, _cleanup_task, _benchmark_task
    logger.info("CrossBorder AI Agent Platform starting...")

    from services.scheduler import task_scheduler
    try:
        if settings.scraper_enabled:
            # 添加默认抓取任务并启动调度器
            if not any(t.handler_name == "monitor_competitors" for t in task_scheduler._tasks.values()):
                task_scheduler.add_task(
                    name="默认商品数据抓取",
                    task_type="interval",
                    handler_name="monitor_competitors",
                    params={
                        "platform": "amazon",
                        "product_urls": settings.scraper_product_urls or [],
                        "max_reviews_per_run": 20,
                    },
                    trigger_config={"interval_seconds": settings.scraper_interval_minutes * 60},
                    enabled=True,
                )
            task_scheduler.start()
            _scheduler_task = asyncio.create_task(asyncio.sleep(0))  # placeholder
            logger.info("Scraper scheduler initialized")
        # 注册主动预警扫描任务(独立于 scraper 开关, 系统核心增强能力)
        try:
            from services.proactive import register_proactive_task
            register_proactive_task(task_scheduler)
        except Exception as e:
            logger.warning(f"Proactive task register failed (non-fatal): {e}")
        else:
            logger.info("Scraper scheduler disabled")
    except Exception as e:
        logger.warning(f"Scraper scheduler start failed: {e}")

    try:
        from services.workflow_handlers import register_workflow_handlers
        register_workflow_handlers()
        logger.info("Workflow action handlers registered")
    except Exception as e:
        logger.warning(f"Workflow handler registration failed: {e}")

    try:
        from services.context_bus import collaboration_engine
        collaboration_engine.load_rules()
        logger.info("Collaboration rules loaded")
    except Exception as e:
        logger.warning(f"Collaboration rules load failed: {e}")

    async def _trigger_loop():
        while True:
            try:
                await trigger_scheduler.run_check_cycle()
            except Exception as e:
                logger.error(f"Trigger cycle error: {e}")
            await asyncio.sleep(1800)

    try:
        _trigger_task = asyncio.create_task(_trigger_loop())
        logger.info(f"Trigger scheduler started (30min cycle, {len(trigger_scheduler.triggers)} triggers)")
    except Exception as e:
        logger.warning(f"Trigger scheduler start failed: {e}")

    async def _cleanup_loop():
        while True:
            await asyncio.sleep(86400)
            try:
                from services.cleanup import data_cleanup
                loop = asyncio.get_running_loop()
                await loop.run_in_executor(None, data_cleanup.cleanup)
            except Exception as e:
                logger.error(f"Cleanup cycle error: {e}")

    _cleanup_task = asyncio.create_task(_cleanup_loop())

    # v2.1.0: Benchmark 日聚合任务(每天凌晨执行一次,转动数据飞轮)
    async def _benchmark_loop():
        from services.benchmark_service import benchmark_service
        # 启动后先等待 5 分钟(避免与启动期 LLM/DB 初始化竞争),之后每 24 小时执行一次
        await asyncio.sleep(300)
        while True:
            try:
                result = await benchmark_service.aggregate_daily()
                logger.info(f"[v2.1.0] Benchmark daily aggregation: {result}")
            except Exception as e:
                logger.error(f"[v2.1.0] Benchmark aggregation error: {e}")
            await asyncio.sleep(86400)

    try:
        _benchmark_task = asyncio.create_task(_benchmark_loop())
        logger.info("Benchmark daily aggregation task started (24h cycle, first run in 5min)")
    except Exception as e:
        logger.warning(f"[v2.1.0] Benchmark scheduler start failed: {e}")

    # P3: 初始化 Prometheus app_info + OpenTelemetry tracer
    try:
        set_app_info("0.2.0")
        get_otel_tracer()  # 初始化 OTel tracer(若未配置 OTLP endpoint 则仅 console)
        logger.info("Observability initialized (Prometheus /metrics + OpenTelemetry tracer)")
    except Exception as e:
        logger.warning(f"Observability init failed: {e}")

    from services.run_worker import get_worker
    get_worker().start()

    logger.info("CrossBorder AI Agent Platform ready!")
    yield

    if _trigger_task:
        _trigger_task.cancel()
        try:
            await _trigger_task
        except asyncio.CancelledError:
            pass

    if _cleanup_task:
        _cleanup_task.cancel()
        try:
            await _cleanup_task
        except asyncio.CancelledError:
            pass

    if _scheduler_task:
        _scheduler_task.cancel()
        try:
            await _scheduler_task
        except asyncio.CancelledError:
            pass
        logger.info("Scraper scheduler task cancelled")

    if _benchmark_task:
        _benchmark_task.cancel()
        try:
            await _benchmark_task
        except asyncio.CancelledError:
            pass
        logger.info("[v2.1.0] Benchmark aggregation task cancelled")

    from services.scheduler import task_scheduler as scraper_scheduler
    scraper_scheduler.stop()

    await get_worker().stop()

    from models.database import DatabaseManager, vector_store
    try:
        # 仅关闭连接，不重置单例，避免数据丢失风险
        if DatabaseManager._instance is not None:
            DatabaseManager._instance.close_all()
        vector_store.close()
    except Exception as e:
        logger.warning(f"Database cleanup failed: {e}")

    # P2: 关闭 LLM 专用线程池,等待正在执行的 LLM 调用完成
    try:
        from utils.llm_executor import shutdown_llm_executor
        shutdown_llm_executor(wait=True)
    except Exception as e:
        logger.warning(f"LLM executor cleanup failed: {e}")

    logger.info("CrossBorder AI Agent Platform shutting down...")


app = FastAPI(
    title="CrossBorder AI Agent Platform",
    description="""
## 🚀 跨境电商 AI Agent 平台

面向 3-5 人小公司的智能运营中台，覆盖**评论分析、广告优化、产品选品、供应链管理、内容创作**五大核心业务场景。

### 核心能力

| 模块 | 说明 |
|:---|:---|
| 🤖 **AI Agent 协作** | 6 个领域 Agent + 1 个 Supervisor 调度器，支持多 Agent 并行协作 |
| 📊 **评论管理** | 多平台评论情感分析、批量回复、差评预警 |
| 📈 **广告优化** | ROAS/ACOS 监控、智能投放调整、Human-in-the-Loop 审批 |
| 📦 **供应链** | 库存预警、补货建议、销售预测 |
| 🎬 **内容工厂** | AI 生成 Listing 标题、短视频脚本、多语言文案 |
| 🧠 **知识库 RAG** | 向量检索增强生成，领域知识问答 |
| 🛡 **安全护栏** | 内容审核、敏感词过滤、高风险操作审批 |

### 架构特性

- **Supervisor + Specialist** 多 Agent 协作模式
- **四层记忆系统** (Working / Episodic / Semantic / Procedural)
- **SSE 流式响应** 支持打字机效果
- **全链路可观测** 延迟、错误率、Token 消耗追踪
- **声明式工作流引擎** (安全条件求值，非 eval)
    """,
    version="0.2.0",
    openapi_tags=api_tags_metadata,
    docs_url=None,
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    contact={
        "name": "CrossBorder AI Team",
        "url": "https://github.com/crossborder-ai",
    },
    license_info={
        "name": "MIT",
        "url": "https://opensource.org/licenses/MIT",
    },
    lifespan=lifespan,
)

# CORS 配置：从环境变量读取允许的域名，生产环境不再使用 "*"
_cors_origins = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:5173,http://localhost:3000"
).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With", "Last-Event-ID"],
    expose_headers=["X-Agent-Run-Id"],
)

app.add_middleware(ErrorHandlerMiddleware)
# P3: Prometheus HTTP 指标中间件(必须放在 ErrorHandler 之前,以便捕获所有响应状态码)
app.add_middleware(PrometheusMiddleware)

for router in all_routers:
    app.include_router(router)

app.websocket("/ws")(ws_endpoint)


# P3: Prometheus /metrics 端点(不走 FastAPI router,避免自身指标污染)
@app.get("/metrics", include_in_schema=False, tags=["observability"])
async def prometheus_metrics():
    """Prometheus 抓取端点。

    返回 prometheus_client 文本格式指标,包含 HTTP/LLM/Tool/Agent/Supervisor 各层指标
    以及 Python 进程级指标(gc、内存、线程)。
    """
    return Response(
        content=make_metrics_response(),
        media_type=metrics_content_type(),
    )


@app.get("/", include_in_schema=False)
async def root():
    return {
        "service": "CrossBorder AI Agent Platform",
        "version": "0.2.0",
        "docs": "/docs",
        "openapi": "/openapi.json",
    }


@app.get(
    "/api/health",
    tags=["health"],
    summary="系统健康检查",
    description="返回服务状态、版本、运行时间及 LLM 配置状态。可用于 Kubernetes Liveness/Readiness Probe。",
)
async def health_check():
    llm_configured = bool(settings.llm_api_key)

    # 数据库连通性检查
    db_connected = False
    try:
        from models.database import DatabaseManager
        if DatabaseManager._instance is not None:
            db_connected = DatabaseManager._instance.health_check()
    except Exception:
        pass

    # 向量库连通性检查
    vec_db_connected = False
    try:
        from models.database import vector_store
        vec_db_connected = vector_store.health_check()
    except Exception:
        pass

    # Agent 和 Skill 加载数量
    from agents.base import AgentRegistry
    agents_loaded = len(AgentRegistry.get_all())

    skills_loaded = 0
    try:
        from services.orchestrator import agent_router
        skills_loaded = len(agent_router._skill_loader.skills)
    except Exception:
        pass

    checks = {
        "llm_configured": llm_configured,
        "db_connected": db_connected,
        "vec_db_connected": vec_db_connected,
        "agents_loaded": agents_loaded,
        "skills_loaded": skills_loaded,
    }
    all_ok = llm_configured and db_connected and vec_db_connected and agents_loaded > 0

    return {
        "status": "ok" if all_ok else "degraded",
        "version": "0.2.0",
        "uptime_seconds": round(time.time() - _start_time, 1),
        "checks": checks,
    }


# ── Swagger UI (interactive playground with Try It) ──
@app.get("/docs", include_in_schema=False)
async def swagger_ui():
    return get_swagger_ui_html(
        openapi_url="/openapi.json",
        title="CrossBorder API - Swagger UI",
        swagger_favicon_url="https://fastapi.tiangolo.com/img/favicon.png",
    )


@app.get("/docs/oauth2-redirect", include_in_schema=False)
async def swagger_ui_redirect():
    return get_swagger_ui_oauth2_redirect_html()


# ── Scalar Playground (modern, interactive API playground) ──
@app.get("/scalar", include_in_schema=False)
async def scalar_playground():
    return HTMLResponse(f"""
<!DOCTYPE html>
<html lang="zh">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>CrossBorder API - Scalar Playground</title>
    <style>
        body {{ margin: 0; padding: 0; background: #0f1119; }}
    </style>
</head>
<body>
    <script
        id="api-reference"
        data-url="/openapi.json"
        data-proxy-url="https://proxy.scalar.com">
    </script>
    <script src="https://cdn.jsdelivr.net/npm/@scalar/api-reference"></script>
</body>
</html>
    """)
