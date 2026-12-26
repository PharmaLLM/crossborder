"""
API Router initialization - aggregates all routers with grouping and versioning
"""

from api.health import router as health_router
from api.comments import router as comments_router
from api.workflows import router as workflows_router
from api.knowledge_base import router as knowledge_base_router
from api.customer_service import router as customer_service_router
from api.content_factory import router as content_factory_router
from api.product_analysis import router as product_analysis_router
from api.ad_optimization import router as ad_optimization_router
from api.supply_chain import router as supply_chain_router
from api.operations_tasks import router as operations_tasks_router
from api.business_metrics import router as business_metrics_router
from api.agent_work import router as agent_work_router
from api.guardrails import router as guardrails_router
from api.events import router as events_router
from api.badges import router as badges_router
from api.ai_generate import router as ai_generate_router
from api.agents import router as agents_router
from api.charts import router as charts_router
from api.scraper import router as scraper_router
from api.observability import router as observability_router
from api.collaboration import router as collaboration_router
from api.runs import router as runs_router
from api.stream import router as stream_router
from api.approval_api import router as approval_api_router
from api.hook_generator import router as hook_generator_router
from api.attribution import router as attribution_router
from api.causal_inference import router as causal_router
from api.dashboard import router as dashboard_router
from api.platform import router as platform_router
from api.quality import router as quality_router
from api.ab_testing import router as ab_testing_router
from api.export import router as export_router
from api.data_pipeline import router as data_pipeline_router
from api.dashboard_batch import router as dashboard_batch_router
from api.audit import router as audit_router
from api.social import router as social_router
from api.tenant import router as tenant_router
from api.tools_api import router as tools_api_router
from api.orders import router as orders_router
from api.price_monitor import router as price_monitor_router
from api.rules import router as rules_router
from api.scheduler_api import router as scheduler_api_router
from api.ontology import router as ontology_router  # N2: Palantir Ontology
from api.memory import router as memory_router  # F15: Memory Browser
from api.skill_market import router as skill_market_router  # M1: v2.1.0 Skill Market
from api.benchmarks import router as benchmarks_router  # M2: v2.1.0 Benchmark
from api.demo_api import router as demo_api_router  # 演示数据 / 主动扫描接口

# 按业务域分组的 Router 配置
ROUTER_GROUPS = {
    "core": [agents_router, stream_router, runs_router, health_router, agent_work_router],
    "comments": [comments_router, hook_generator_router],
    "ads": [ad_optimization_router, attribution_router, causal_router],
    "supply": [supply_chain_router, orders_router, price_monitor_router],
    "operations": [operations_tasks_router],
    "content": [content_factory_router, ai_generate_router, social_router],
    "analytics": [dashboard_router, dashboard_batch_router, charts_router, observability_router, business_metrics_router],
    "platform": [platform_router, scraper_router, tenant_router],
    "system": [workflows_router, scheduler_api_router, guardrails_router, approval_api_router, audit_router, rules_router, demo_api_router],
    "data": [knowledge_base_router, data_pipeline_router, export_router, tools_api_router],
    "quality": [quality_router, ab_testing_router, badges_router],
    "customer": [customer_service_router],
    "product": [product_analysis_router],
    "events": [events_router],
    "collaboration": [collaboration_router],
    # N2: Palantir Ontology — 业务实体图与关系管理
    "ontology": [ontology_router],
    # F15: Memory Browser — 5 类记忆系统浏览与固化
    "memory": [memory_router],
    # M1: v2.1.0 Skill Market — 动态技能沉淀与复用
    "skill_market": [skill_market_router],
    # M2: v2.1.0 Benchmark — 行业基准线查询与对比
    "benchmark": [benchmarks_router],
}

# 扁平化所有 routers（保持向后兼容）
all_routers = []
for group_routers in ROUTER_GROUPS.values():
    all_routers.extend(group_routers)
