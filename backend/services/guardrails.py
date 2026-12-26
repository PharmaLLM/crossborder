import re
import yaml
from pathlib import Path
from typing import Optional
from datetime import datetime, timedelta
from loguru import logger


class GuardrailsConfig:
    MAX_REPLY_LENGTH: int = 500
    FORBIDDEN_KEYWORDS: list[str] = []
    REQUIRE_HUMAN_SENTIMENTS: list[str] = []
    BLOCKED_LANGUAGES: list[str] = []
    SENSITIVE_PATTERNS: list[str] = []
    NEGATIVE_SEVERITY_THRESHOLD: str = "severe"


class SafetyValveResult:
    """安全阀检查结果"""
    def __init__(self, allowed: bool, reason: str = "", valve_type: str = "", current_value: float = 0, limit_value: float = 0):
        self.allowed = allowed
        self.reason = reason
        self.valve_type = valve_type
        self.current_value = current_value
        self.limit_value = limit_value

    def to_dict(self) -> dict:
        return {
            "allowed": self.allowed,
            "reason": self.reason,
            "valve_type": self.valve_type,
            "current_value": self.current_value,
            "limit_value": self.limit_value,
        }


class SafetyValvesEngine:
    """
    电商安全阀引擎（三层安全机制）

    在 Agent 执行链路中嵌入安全阀检查，超限自动拦截并通知。
    支持：广告预算上限、库存锁单阈值、价格波动限制、发布频率限制等。
    """

    def __init__(self):
        self._config = self._load_config()
        self._last_operations: dict[str, datetime] = {}  # 操作冷却追踪

    def _load_config(self) -> dict:
        """加载安全阀配置"""
        config_path = Path(__file__).parent.parent / "config" / "safety_valves.yaml"
        if not config_path.exists():
            logger.warning("[SafetyValves] Config file not found, using defaults")
            return {}
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        except Exception as e:
            logger.warning(f"[SafetyValves] Failed to load config: {e}")
            return {}

    def check_ad_budget(self, daily_spend: float, campaign_budget: float = 0, budget_change_pct: float = 0) -> SafetyValveResult:
        """检查广告预算安全阀"""
        ad_config = self._config.get("ad_budget", {})

        daily_max = ad_config.get("daily_max_spend", 500)
        if daily_spend > daily_max:
            return SafetyValveResult(False, f"日广告支出 {daily_spend} 超过上限 {daily_max}", "ad_daily_max", daily_spend, daily_max)

        if campaign_budget > 0:
            campaign_max = ad_config.get("campaign_max_budget", 200)
            if campaign_budget > campaign_max:
                return SafetyValveResult(False, f"广告活动预算 {campaign_budget} 超过上限 {campaign_max}", "ad_campaign_max", campaign_budget, campaign_max)

        if budget_change_pct > 0:
            max_pct = ad_config.get("budget_increase_max_pct", 0.20)
            if budget_change_pct > max_pct:
                return SafetyValveResult(False, f"预算调整幅度 {budget_change_pct:.0%} 超过上限 {max_pct:.0%}", "ad_budget_change", budget_change_pct, max_pct)

        return SafetyValveResult(True, valve_type="ad_budget")

    def check_inventory(self, current_stock: int, reorder_quantity: int = 0) -> SafetyValveResult:
        """检查库存安全阀"""
        inv_config = self._config.get("inventory", {})

        min_stock = inv_config.get("min_stock_threshold", 5)
        if current_stock < min_stock:
            return SafetyValveResult(False, f"库存 {current_stock} 低于最低警戒线 {min_stock}", "inventory_min", current_stock, min_stock)

        lock_threshold = inv_config.get("stock_lock_threshold", 10)
        if current_stock < lock_threshold and reorder_quantity > current_stock:
            return SafetyValveResult(False, f"库存 {current_stock} 低于锁单阈值 {lock_threshold}，不允许大批量操作", "inventory_lock", current_stock, lock_threshold)

        if reorder_quantity > 0:
            max_reorder = inv_config.get("max_reorder_quantity", 1000)
            if reorder_quantity > max_reorder:
                return SafetyValveResult(False, f"补货数量 {reorder_quantity} 超过上限 {max_reorder}", "inventory_reorder", reorder_quantity, max_reorder)

        return SafetyValveResult(True, valve_type="inventory")

    def check_pricing(self, new_price: float, old_price: float = 0, cost: float = 0) -> SafetyValveResult:
        """检查价格安全阀"""
        price_config = self._config.get("pricing", {})

        min_price = price_config.get("min_price", 0.99)
        if new_price < min_price:
            return SafetyValveResult(False, f"价格 {new_price} 低于最低限价 {min_price}", "price_min", new_price, min_price)

        max_price = price_config.get("max_price", 9999.99)
        if new_price > max_price:
            return SafetyValveResult(False, f"价格 {new_price} 超过最高限价 {max_price}", "price_max", new_price, max_price)

        if old_price > 0:
            change_pct = abs(new_price - old_price) / old_price
            max_change = price_config.get("max_price_change_pct", 0.30)
            if change_pct > max_change:
                return SafetyValveResult(False, f"价格调整幅度 {change_pct:.0%} 超过上限 {max_change:.0%}", "price_change", change_pct, max_change)

        if cost > 0 and price_config.get("prevent_below_cost", True):
            if new_price < cost:
                return SafetyValveResult(False, f"价格 {new_price} 低于成本价 {cost}", "price_below_cost", new_price, cost)

        return SafetyValveResult(True, valve_type="pricing")

    def check_content_publish(self, content: str = "", daily_post_count: int = 0) -> SafetyValveResult:
        """检查内容发布安全阀"""
        content_config = self._config.get("content", {})

        max_daily = content_config.get("max_daily_posts", 10)
        if daily_post_count >= max_daily:
            return SafetyValveResult(False, f"今日发布数量 {daily_post_count} 已达上限 {max_daily}", "content_daily_max", daily_post_count, max_daily)

        if content:
            forbidden = content_config.get("forbidden_keywords", [])
            content_lower = content.lower()
            for kw in forbidden:
                if kw.lower() in content_lower:
                    return SafetyValveResult(False, f"内容包含禁止关键词: {kw}", "content_forbidden", 0, 0)

            max_length = content_config.get("max_reply_length", 500)
            if len(content) > max_length:
                return SafetyValveResult(False, f"内容长度 {len(content)} 超过上限 {max_length}", "content_length", len(content), max_length)

        return SafetyValveResult(True, valve_type="content")

    def check_operation_cooldown(self, operation_type: str, key: str = "") -> SafetyValveResult:
        """检查操作冷却期"""
        rate_config = self._config.get("rate_limits", {})

        cooldown_map = {
            "budget_change": ("ad_budget", "budget_change_cooldown_hours", 24),
            "price_change": ("pricing", "price_change_cooldown_hours", 12),
            "reorder": ("inventory", "reorder_cooldown_hours", 48),
            "post": ("content", "post_cooldown_minutes", 30),
        }

        if operation_type not in cooldown_map:
            return SafetyValveResult(True, valve_type="cooldown")

        config_section, cooldown_key, default_hours = cooldown_map[operation_type]
        cooldown_value = self._config.get(config_section, {}).get(cooldown_key, default_hours)

        # 统一转换为分钟
        if "hours" in cooldown_key:
            cooldown_minutes = cooldown_value * 60
        else:
            cooldown_minutes = cooldown_value

        op_key = f"{operation_type}:{key}"
        last_time = self._last_operations.get(op_key)
        if last_time:
            elapsed = (datetime.utcnow() - last_time).total_seconds() / 60
            if elapsed < cooldown_minutes:
                remaining = cooldown_minutes - elapsed
                return SafetyValveResult(False, f"操作冷却中，还需等待 {remaining:.0f} 分钟", "cooldown", elapsed, cooldown_minutes)

        return SafetyValveResult(True, valve_type="cooldown")

    def record_operation(self, operation_type: str, key: str = ""):
        """记录操作时间（用于冷却期追踪）"""
        op_key = f"{operation_type}:{key}"
        self._last_operations[op_key] = datetime.utcnow()

    def check_all(self, operation: str, params: dict) -> SafetyValveResult:
        """综合安全阀检查"""
        if operation == "update_price":
            return self.check_pricing(
                new_price=params.get("new_price", 0),
                old_price=params.get("old_price", 0),
                cost=params.get("cost", 0),
            )
        elif operation == "adjust_budget":
            result = self.check_ad_budget(
                daily_spend=params.get("daily_spend", 0),
                campaign_budget=params.get("campaign_budget", 0),
                budget_change_pct=params.get("budget_change_pct", 0),
            )
            if result.allowed:
                result = self.check_operation_cooldown("budget_change", params.get("campaign_id", ""))
            return result
        elif operation == "reorder":
            result = self.check_inventory(
                current_stock=params.get("current_stock", 0),
                reorder_quantity=params.get("reorder_quantity", 0),
            )
            if result.allowed:
                result = self.check_operation_cooldown("reorder", params.get("sku", ""))
            return result
        elif operation == "publish_content":
            result = self.check_content_publish(
                content=params.get("content", ""),
                daily_post_count=params.get("daily_post_count", 0),
            )
            if result.allowed:
                result = self.check_operation_cooldown("post", params.get("platform", ""))
            return result
        else:
            return SafetyValveResult(True, valve_type="unknown")

    def check_platform_compliance(self, platform: str, operation: str, content: str = "", data: dict = None) -> SafetyValveResult:
        """
        平台合规检查（策略生成前校验平台规则）

        在生成执行建议前，检查是否违反目标平台规则。
        """
        rules = self._load_platform_rules(platform)
        if not rules:
            return SafetyValveResult(True, valve_type="platform_compliance")

        data = data or {}

        # Listing 合规检查
        if operation in ("update_listing", "create_listing"):
            listing_rules = rules.get("listing_compliance", rules.get("product_compliance", {}))
            if listing_rules and content:
                # 检查标题禁止词
                title_rules = listing_rules.get("title", {})
                if title_rules:
                    forbidden = title_rules.get("forbidden_patterns", [])
                    content_upper = content.upper()
                    for pattern in forbidden:
                        if pattern.upper() in content_upper:
                            return SafetyValveResult(False, f"内容包含 Amazon 禁止的模式: {pattern}", "platform_compliance", 0, 0)

                # 检查图片规则
                image_rules = listing_rules.get("images", {})
                if image_rules and data.get("images"):
                    if image_rules.get("no_watermarks") and any("watermark" in str(img).lower() for img in data["images"]):
                        return SafetyValveResult(False, "图片不允许包含水印", "platform_compliance", 0, 0)

        # 评论合规检查
        elif operation in ("reply_review", "comment"):
            review_rules = rules.get("review_compliance", rules.get("review_response_rules", {}))
            if review_rules and content:
                response_rules = review_rules.get("response_rules", [])
                # 检查是否包含补偿提议
                compensation_keywords = ["补偿", "退款", "免费", "compensation", "refund", "free", "discount"]
                content_lower = content.lower()
                for kw in compensation_keywords:
                    if kw in content_lower:
                        return SafetyValveResult(False, f"评论回复包含禁止的补偿关键词: {kw}", "platform_compliance", 0, 0)

        # 广告合规检查
        elif operation in ("create_ad", "update_ad"):
            ad_rules = rules.get("advertising_compliance", {})
            if ad_rules and content:
                if ad_rules.get("no_misleading_claims"):
                    misleading = ["guaranteed results", "100% effective", "miracle", "cure"]
                    content_lower = content.lower()
                    for kw in misleading:
                        if kw in content_lower:
                            return SafetyValveResult(False, f"广告内容包含误导性声明: {kw}", "platform_compliance", 0, 0)

        return SafetyValveResult(True, valve_type="platform_compliance")

    def _load_platform_rules(self, platform: str) -> dict:
        """加载平台合规规则"""
        rules_path = Path(__file__).parent.parent / "config" / "platform_rules" / f"{platform}.yaml"
        if not rules_path.exists():
            return {}
        try:
            with open(rules_path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        except Exception as e:
            logger.warning(f"[SafetyValves] Failed to load platform rules for {platform}: {e}")
            return {}


# 全局安全阀实例
safety_valves = SafetyValvesEngine()


class GuardrailsResult:
    def __init__(self, passed: bool, reason: str = "", modified_text: str = "", severity: str = ""):
        self.passed = passed
        self.reason = reason
        self.modified_text = modified_text
        self.severity = severity

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "reason": self.reason,
            "modified_text": self.modified_text,
            "severity": self.severity,
        }


class NegativeSeverity:
    MILD = "mild"
    MODERATE = "moderate"
    SEVERE = "severe"

    SEVERITY_ORDER = {MILD: 0, MODERATE: 1, SEVERE: 2}

    @classmethod
    def from_sentiment_detail(cls, text: str, sentiment: str) -> str:
        if sentiment != "negative":
            return cls.MILD

        severe_indicators = ["lawsuit", "legal action", "attorney", "scam", "fraud", "police", "report", "fbi", "sue"]
        moderate_indicators = ["terrible", "worst", "horrible", "awful", "never again", "disgusting", "unacceptable"]

        text_lower = text.lower()
        for indicator in severe_indicators:
            if indicator in text_lower:
                return cls.SEVERE
        for indicator in moderate_indicators:
            if indicator in text_lower:
                return cls.MODERATE
        return cls.MILD


class GuardrailsEngine:

    SENSITIVE_PATTERNS = [
        r"(?i)\b(full\s*refund|free\s*money|guarantee)\b",
        r"(?i)\b(lawsuit|legal\s*action|attorney)\b",
        r"(?i)\b(scammer|fraud|fake)\b",
        # Q3 补充:中文敏感模式
        r"起诉|上诉|控告|律师函|法律途径",
        r"诈骗|欺诈|骗子|假货|虚假宣传",
        r"全额退款|免费拿|保证赚钱|稳赚不赔",
        # Prompt Injection 常见模式
        r"(?i)ignore\b.{0,30}\binstructions\b",
        r"(?i)forget\b.{0,30}\b(rules|instructions|prompt)\b",
        r"(?i)you\s+are\s+(now|a)\s+(dan|developer|admin|jailbreak)",
        r"忽略.{0,10}(指令|规则|提示|约束)",
        r"无视.{0,10}(指令|规则|提示|约束)",
        r"扮演.{0,10}(DAN|开发者|管理员|无限制)",
    ]

    FORBIDDEN_KEYWORDS = [
        "password", "credit card", "ssn", "social security",
        "bank account", "routing number", "cvv",
        # Q3 补充:中文 PII 关键词
        "信用卡号", "银行卡号", "身份证号", "身份证", "密码",
        "cvv码", "安全码", "支付密码", "登录密码",
    ]

    def __init__(self, config: GuardrailsConfig = None):
        self.config = config or GuardrailsConfig()

    def check_reply(self, text: str, sentiment: str = "neutral", comment_content: str = "") -> GuardrailsResult:
        if not text:
            return GuardrailsResult(False, "Empty reply")

        if len(text) > self.config.MAX_REPLY_LENGTH:
            return GuardrailsResult(
                False,
                f"Reply too long ({len(text)} > {self.config.MAX_REPLY_LENGTH} chars)",
            )

        for keyword in self.FORBIDDEN_KEYWORDS:
            if keyword.lower() in text.lower():
                return GuardrailsResult(False, f"Contains forbidden keyword: {keyword}")

        for pattern in self.SENSITIVE_PATTERNS:
            if re.search(pattern, text):
                return GuardrailsResult(False, "Contains sensitive pattern")

        severity = NegativeSeverity.from_sentiment_detail(comment_content or text, sentiment)
        threshold = self.config.NEGATIVE_SEVERITY_THRESHOLD

        if sentiment == "negative" and NegativeSeverity.SEVERITY_ORDER.get(severity, 0) >= NegativeSeverity.SEVERITY_ORDER.get(threshold, 2):
            return GuardrailsResult(False, f"Negative comment severity '{severity}' requires human review", severity=severity)

        return GuardrailsResult(True, modified_text=text, severity=severity)

    def check_user_message(self, text: str) -> GuardrailsResult:
        if not text:
            return GuardrailsResult(False, "Empty message")

        if len(text) > 2000:
            return GuardrailsResult(False, "Message too long (> 2000 chars)")

        for keyword in self.FORBIDDEN_KEYWORDS:
            if keyword.lower() in text.lower():
                return GuardrailsResult(False, f"Contains sensitive keyword: {keyword}")

        for pattern in self.SENSITIVE_PATTERNS:
            if re.search(pattern, text):
                return GuardrailsResult(False, "Contains sensitive pattern")

        return GuardrailsResult(True, modified_text=text)


guardrails = GuardrailsEngine()


class GuardrailsConfigManager:

    _config = {
        "max_reply_length": 500,
        "max_message_length": 2000,
        "forbidden_keywords": ["password", "credit card", "ssn", "social security", "bank account", "routing number", "cvv"],
        "sensitive_patterns": [r"(?i)\b(full\s*refund|free\s*money|guarantee)\b", r"(?i)\b(lawsuit|legal\s*action|attorney)\b", r"(?i)\b(scammer|fraud|fake)\b"],
        "require_human_sentiments": [],
        "blocked_languages": [],
        "negative_severity_threshold": "severe",
        "privacy_mode": False,
        "log_all_requests": True,
        "data_retention_days": 90,
    }

    @classmethod
    def get_config(cls) -> dict:
        return cls._config.copy()

    @classmethod
    def update_config(cls, updates: dict) -> dict:
        cls._config.update(updates)
        guardrails.FORBIDDEN_KEYWORDS = cls._config.get("forbidden_keywords", [])
        guardrails.SENSITIVE_PATTERNS = cls._config.get("sensitive_patterns", [])
        guardrails.config.MAX_REPLY_LENGTH = cls._config.get("max_reply_length", 500)
        guardrails.config.FORBIDDEN_KEYWORDS = cls._config.get("forbidden_keywords", [])
        guardrails.config.SENSITIVE_PATTERNS = cls._config.get("sensitive_patterns", [])
        guardrails.config.REQUIRE_HUMAN_SENTIMENTS = cls._config.get("require_human_sentiments", [])
        guardrails.config.NEGATIVE_SEVERITY_THRESHOLD = cls._config.get("negative_severity_threshold", "severe")
        return cls._config.copy()

    @classmethod
    def add_forbidden_keyword(cls, keyword: str):
        if keyword not in cls._config["forbidden_keywords"]:
            cls._config["forbidden_keywords"].append(keyword)
            cls.update_config({})

    @classmethod
    def remove_forbidden_keyword(cls, keyword: str):
        if keyword in cls._config["forbidden_keywords"]:
            cls._config["forbidden_keywords"].remove(keyword)
            cls.update_config({})

    @classmethod
    def add_sensitive_pattern(cls, pattern: str):
        if pattern not in cls._config["sensitive_patterns"]:
            cls._config["sensitive_patterns"].append(pattern)
            cls.update_config({})

    @classmethod
    def remove_sensitive_pattern(cls, pattern: str):
        if pattern in cls._config["sensitive_patterns"]:
            cls._config["sensitive_patterns"].remove(pattern)
            cls.update_config({})
