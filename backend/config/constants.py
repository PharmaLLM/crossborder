"""集中管理的系统常量配置。

将散落在各模块中的魔法数字(置信度阈值、最大轮次、超时、TTL 等)统一收敛到此处,
便于运维调参与环境差异化(可通过环境变量覆盖)。
"""

import os

def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default

def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


# --- 路由 / 意图分类 ---
# 单一意图直接路由到 Agent 的最低置信度阈值(双路由统一后唯一来源)
# 0.6 对 16 个意图偏宽,易误路由到专业 agent;上调到 0.7 收紧。
INTENT_CONFIDENCE_THRESHOLD: float = _env_float("INTENT_CONFIDENCE_THRESHOLD", 0.7)

# 低置信度时按意图"就近回退"的候选专业 agent 集合。
# 其余意图回退到 general。键为 intent,值为可承接的 fallback agent name。
# 命中集合时优先使用该 agent 而非共享 general specialist,避免跨 agent 上下文混淆。
INTENT_FALLBACK_AGENTS: dict = {
    "comment_analysis": "comment_analysis_agent",
    "ad_optimization": "ad_optimization_agent",
    "product_analysis": "product_analysis_agent",
    "supply_chain": "supply_chain_agent",
    "content_creation": "content_creation_agent",
    "dashboard": "dashboard_agent",
    "attribution": "attribution_agent",
    "competitor_monitoring": "competitor_monitoring_agent",
    "compliance_check": "compliance_check_agent",
    "order_management": "order_management_agent",
    "pricing_strategy": "pricing_strategy_agent",
    "customer_intelligence": "customer_intelligence_agent",
    "after_sales": "after_sales_agent",
    "seo_optimization": "seo_optimization_agent",
    "comment_insight": "comment_insight_agent",
}

# 可缓存的意图(agent_exec 步骤)。原仅含 day_trade/long_term/macro 三个旧意图,
# 现已扩展覆盖高频的 simple_qa 与全部专业意图,提升热点命中率。
CACHEABLE_INTENTS: set = set(
    os.getenv("CACHEABLE_INTENTS", "").split(",")
    if os.getenv("CACHEABLE_INTENTS") else
    {
        "simple_qa", "day_trade", "long_term", "macro",
        "comment_analysis", "ad_optimization", "product_analysis",
        "supply_chain", "content_creation", "dashboard", "attribution",
        "competitor_monitoring", "compliance_check", "order_management",
        "pricing_strategy", "customer_intelligence", "after_sales",
        "seo_optimization", "comment_insight",
    }
)

# enhance(记忆增强)步骤是否参与缓存。开启后高频 enhance 复用缓存,降低重复 LLM 调用。
CACHE_ENHANCE_STEP: bool = os.getenv("CACHE_ENHANCE_STEP", "true").lower() in ("1", "true", "yes")

# 缓存 key 是否仍带 current_time 时间窗衰减。设为 false 则去除时间依赖,
# 仅以 (intent, step, prompt) 命中,最大化热点命中率(适合内容时效性不敏感的查询类意图)。
CACHE_USE_TIME_WINDOW: bool = os.getenv("CACHE_USE_TIME_WINDOW", "false").lower() in ("1", "true", "yes")

# --- Tool Calling 轮次限制 ---
MAX_TOOL_ROUNDS: int = _env_int("MAX_TOOL_ROUNDS", 3)
MAX_SKILL_ROUNDS: int = _env_int("MAX_SKILL_ROUNDS", 5)

# --- LLM / 工具超时(秒) ---
LLM_TIMEOUT_SECONDS: int = _env_int("LLM_TIMEOUT_SECONDS", 60)
TOOL_TIMEOUT_SECONDS: int = _env_int("TOOL_TIMEOUT_SECONDS", 60)

# --- 记忆系统 ---
SUMMARY_TTL_SECONDS: int = _env_int("SUMMARY_TTL_SECONDS", 3600)
MEMORY_CONSOLIDATION_DAYS: int = _env_int("MEMORY_CONSOLIDATION_DAYS", 7)
SELF_REFLECT_MIN_DATA_CHARS: int = _env_int("SELF_REFLECT_MIN_DATA_CHARS", 30)

# 隐式学习:从日常对话(无需用户显式点赞/点踩)自动提炼程序性记忆。
# 解决"无人反馈常态下 best_approaches / negative_examples 为空、检索增强退化"的真缺口。
IMPLICIT_LEARNING_ENABLED: bool = os.getenv("IMPLICIT_LEARNING_ENABLED", "true").lower() in ("1", "true", "yes")
# 单次 consolidate 最多提炼的 episode 数(控制 LLM 调用成本)
IMPLICIT_LEARNING_MAX_EPISODES: int = _env_int("IMPLICIT_LEARNING_MAX_EPISODES", 10)
# 仅对最近 N 天内的 episode 做隐式学习
IMPLICIT_LEARNING_RECENT_DAYS: int = _env_int("IMPLICIT_LEARNING_RECENT_DAYS", 7)
# 同一 (intent, 归一化 query) 已存在 best_approach 时跳过,避免重复提炼
IMPLICIT_LEARNING_DEDUP: bool = True

# --- 流式输出 ---
STREAM_CHUNK_SIZE: int = _env_int("STREAM_CHUNK_SIZE", 8)
STREAM_CHUNK_DELAY: float = _env_float("STREAM_CHUNK_DELAY", 0.02)

# --- 主动预警 (Proactive Agent) ---
# 主动预警服务总开关。开启后周期性扫描库存/广告/评论等真实业务数据,
# 命中阈值则经 WebSocket 主动推送到前端会话(而非等用户来问)。
PROACTIVE_ENABLED: bool = os.getenv("PROACTIVE_ENABLED", "true").lower() in ("1", "true", "yes")
# 主动扫描周期(分钟)。默认 15 分钟一次,平衡时效性与系统开销。
PROACTIVE_SCAN_INTERVAL_MINUTES: int = _env_int("PROACTIVE_SCAN_INTERVAL_MINUTES", 15)
# 低库存预警阈值:库存小于该数量即预警(单位按业务表)
PROACTIVE_LOW_STOCK_THRESHOLD: int = _env_int("PROACTIVE_LOW_STOCK_THRESHOLD", 10)
# 广告 ACOS 异常阈值:ACOS 高于该比例视为异常(如 0.35 = 35%)
PROACTIVE_HIGH_ACOS_THRESHOLD: float = _env_float("PROACTIVE_HIGH_ACOS_THRESHOLD", 0.35)
# 评论负向比例阈值:负向评论占比高于该值触发舆情预警
PROACTIVE_NEGATIVE_COMMENT_RATIO: float = _env_float("PROACTIVE_NEGATIVE_COMMENT_RATIO", 0.3)
# 单次扫描最多推送的预警条数,避免风暴
PROACTIVE_MAX_ALERTS_PER_SCAN: int = _env_int("PROACTIVE_MAX_ALERTS_PER_SCAN", 10)
