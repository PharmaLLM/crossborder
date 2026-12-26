import json
import math
import time
import threading

from loguru import logger
from langchain_core.messages import SystemMessage, HumanMessage

from agents.base import IntentCategory
from utils.llm_client import get_llm_no_stream


class CalibratedIntentClassifier:

    SYSTEM_PROMPT = """你是一个跨境电商AI助手的意图分类器。请分析用户输入，判断其意图类别。

可选的意图类别：
- comment_analysis: 关于评论、评价、反馈的分析（关键词：评论、差评、好评、反馈、评价、sentiment）
- ad_optimization: 关于广告优化、投放、ACOS、ROAS的操作（关键词：广告、ACOS、ROAS、预算、bid、投放、campaign）
- product_analysis: 关于产品分析、选品、竞品的操作（关键词：产品、选品、竞品、分析、趋势、product）
- supply_chain: 关于库存、物流、补货的操作（关键词：库存、补货、物流、断货、发货、inventory、stock）
- content_creation: 关于内容生成、文案、标题的操作（关键词：文案、标题、描述、内容、生成、copy、content）
- dashboard: 关于数据概览、汇总、状态查询（关键词：概览、汇总、今天、状态、dashboard、summary）
- attribution: 关于归因分析、渠道贡献、触点路径的操作（关键词：归因、贡献、触点、渠道分析、转化、attribution、touchpoint、channel contribution）
- competitor_monitoring: 关于竞品监控、竞品分析、价格监控、竞品评论、Listing 对比的操作（关键词：竞品、监控、对手、价格监控、竞品分析、competitor、monitor、对比分析）
- compliance_check: 关于合规检查、法规认证、禁售品、VAT/税务合规的操作（关键词：合规、法规、认证、CE、FCC、禁售、VAT、关税、compliance、regulation）
- order_management: 关于订单管理、物流追踪、签收确认、退货处理的操作（关键词：订单、发货、物流、签收、退货、order、shipment、tracking、delivery）
- pricing_strategy: 关于定价策略、价格优化、促销定价、跨境定价的操作（关键词：定价、价格优化、促销价、利润、毛利、定价策略、pricing、margin、profit）
- customer_intelligence: 客户智能分析，包括客户分群、流失预测、CLV计算、留存策略（关键词：客户分群、流失预测、CLV、留存、客户生命周期、RFM、客户价值）
- after_sales: 售后自动化处理，包括退换货、退款、投诉处理、补偿方案（关键词：退款、退货、换货、售后、投诉、补偿、维修、质量问题）
- seo_optimization: SEO优化、关键词研究、Listing优化、搜索排名（关键词：SEO、关键词、排名、搜索优化、listing优化、长尾词、搜索量、竞争度、搜索词、backend keywords）
- comment_insight: 评论深度洞察，包括情感分析、关键词提取、趋势检测、洞察报告（关键词：评论洞察、情感分析、评论趋势、关键词提取、评论报告、comment insight、review insight）
- general: 其他通用对话

请只返回JSON格式：
{"intent": "intent_category", "confidence": 0.9, "entities": {"key": "value"}}"""

    MULTI_INTENT_SYSTEM_PROMPT = """你是一个跨境电商AI助手的意图分类器。请分析用户输入，判断其所有可能的意图类别。

可选的意图类别：
- comment_analysis: 关于评论、评价、反馈的分析
- ad_optimization: 关于广告优化、投放、ACOS、ROAS的操作
- product_analysis: 关于产品分析、选品、竞品的操作
- supply_chain: 关于库存、物流、补货的操作
- content_creation: 关于内容生成、文案、标题的操作
- dashboard: 关于数据概览、汇总、状态查询
- attribution: 关于归因分析、渠道贡献、触点路径的操作
- competitor_monitoring: 关于竞品监控、竞品分析、价格监控的操作
- compliance_check: 关于合规检查、法规认证、禁售品的操作
- order_management: 关于订单管理、物流追踪、签收确认的操作
- pricing_strategy: 关于定价策略、价格优化、促销定价的操作
- customer_intelligence: 客户智能分析，包括客户分群、流失预测、CLV计算
- after_sales: 售后自动化处理，包括退换货、退款、投诉处理
- seo_optimization: SEO优化、关键词研究、Listing优化
- comment_insight: 评论深度洞察，包括情感分析、关键词提取、趋势检测
- general: 其他通用对话

请返回JSON格式：
{"intents": [{"intent": "intent_category", "confidence": 0.9, "priority": 1}, ...]}
按优先级从高到低排列，priority从1开始。"""

    rules = [
        (IntentCategory.COMMENT_ANALYSIS, ['评论', '评价', '反馈', '差评', '好评', 'sentiment', 'review', '负面', '正面', '人工处理', '回复']),
        (IntentCategory.AD_OPTIMIZATION, ['广告', 'acos', 'roas', '预算', '投放', 'campaign', 'ad', 'bid', '优化', '花费', '表现', '暂停', '关键词']),
        (IntentCategory.PRODUCT_ANALYSIS, ['产品', '选品', '竞品', '分析', '趋势', 'product', 'trend', '热门', '推荐', 'recommend']),
        (IntentCategory.SUPPLY_CHAIN, ['库存', '补货', '物流', '断货', '发货', 'inventory', 'stock', 'shipment', '预测', '采购']),
        (IntentCategory.CONTENT_CREATION, ['文案', '标题', '描述', '内容', '生成', 'copy', 'content', 'listing', 'seo']),
        (IntentCategory.DASHBOARD, ['概览', '汇总', '今天', '状态', 'dashboard', 'summary', 'overview']),
        (IntentCategory.ATTRIBUTION, ['归因', '贡献', '触点', '渠道分析', '转化', 'attribution', 'touchpoint', 'channel', 'roi', '投资回报']),
        (IntentCategory.COMPLIANCE_CHECK, ['合规', '法规', '认证', 'CE', 'FCC', '禁售', 'VAT', '关税', 'compliance', 'regulation']),
        (IntentCategory.ORDER_MANAGEMENT, ['订单', '发货', '物流', '签收', '退货', 'order', 'shipment', 'tracking', 'delivery']),
        (IntentCategory.COMPETITOR_MONITORING, ['竞品', '监控', '对手', '价格监控', '竞品分析', 'competitor', 'monitor', '对比分析', '竞品价格', '竞品评论', 'listing对比', '竞争']),
        (IntentCategory.PRICING_STRATEGY, ['定价', '调价', '涨价', '降价', '促销', '折扣', '闪购', '捆绑', '关税', 'vat', '佣金', '定价策略', '价格', 'pricing', 'promotion', 'discount', '利润', '成本核算', '跨境费用', '价格弹性']),
        (IntentCategory.CUSTOMER_INTELLIGENCE, ['客户分群', '流失预测', 'CLV', 'clv', '留存', '客户生命周期', 'RFM', 'rfm', '客户价值', '客户智能', '客户分析', '召回', '复购', '客户流失', '客户细分', '终身价值', 'ltv', 'LTV']),
        (IntentCategory.AFTER_SALES, ['退款', '退货', '换货', '售后', '投诉', '补偿', '维修', '质量问题', '发错货', '破损']),
        (IntentCategory.SEO_OPTIMIZATION, ['SEO', 'seo', '关键词', '排名', '搜索优化', 'listing优化', '长尾词', '搜索量', '竞争度', '搜索词', 'backend keywords', '搜索排名', '关键词研究', '关键词优化', '标题优化', 'A9', 'search terms']),
        (IntentCategory.COMMENT_INSIGHT, ['评论洞察', '情感分析', '评论趋势', '关键词提取', '评论报告', 'comment insight', 'review insight', '评论分析报告', '评论深度', '评论关键词', '评论情感', '评论洞察报告']),
    ]

    def __init__(self):
        self.llm = get_llm_no_stream()
        self._intent_feedback: dict[tuple, dict] = {}
        self._cache: dict[str, tuple[float, dict]] = {}  # 缓存: query_hash -> (timestamp, result)
        self._cache_ttl = 300  # 缓存有效期 5 分钟
        self._lock = threading.Lock()

    def _tfidf_classify(self, user_input: str) -> dict:
        user_input_lower = user_input.lower()
        best_intent = IntentCategory.GENERAL
        best_raw_score = 0.0

        for intent, keywords in self.rules:
            raw_score = 0.0
            for keyword in keywords:
                if keyword in user_input_lower:
                    raw_score += 1 + math.log(len(keywords)) / len(user_input_lower)
            if raw_score > best_raw_score:
                best_raw_score = raw_score
                best_intent = intent

        if best_raw_score > 0:
            # 优化评分公式：更激进的 sigmoid，使单关键词匹配达到 ~0.73 置信度
            confidence = 1 / (1 + math.exp(-3 * (best_raw_score - 0.5)))
            confidence = min(confidence, 0.85)
            return {"intent": best_intent, "confidence": confidence, "entities": {}}

        return {"intent": IntentCategory.GENERAL, "confidence": 0.0, "entities": {}}

    def classify(self, user_input: str, context_summary: str = "") -> dict:
        # 检查缓存
        cache_key = f"{user_input}:{context_summary}"
        cached = self._cache.get(cache_key)
        if cached and time.time() - cached[0] < self._cache_ttl:
            logger.debug(f"Intent classification cache hit: {cache_key[:50]}")
            return cached[1]

        rule_result = self._tfidf_classify(user_input)
        rule_confidence = rule_result.get("confidence", 0.0)

        # 降低阈值：0.7 -> 0.5，使更多请求走规则分类
        if rule_confidence >= 0.5:
            self._cache[cache_key] = (time.time(), rule_result)
            return rule_result

        try:
            human_content = f"用户输入: {user_input}"
            if context_summary:
                human_content += f"\n[对话上下文] {context_summary}"

            messages = [
                SystemMessage(content=self.SYSTEM_PROMPT),
                HumanMessage(content=human_content),
            ]
            from services.agent_runtime import agent_runtime
            response = agent_runtime.invoke_sync(self.llm, messages, "intent_classifier")
            content = response.content.strip()
            start = content.find('{')
            end = content.rfind('}') + 1
            if start != -1 and end > start:
                llm_result = json.loads(content[start:end])
                llm_intent = llm_result.get("intent", IntentCategory.GENERAL)
                llm_confidence = llm_result.get("confidence", 0.5)

                rule_intent = rule_result.get("intent", IntentCategory.GENERAL)

                if rule_intent != llm_intent and rule_confidence > 0.5:
                    rule_weighted = rule_confidence * 0.4
                    llm_weighted = llm_confidence * 0.6
                    if rule_weighted > llm_weighted:
                        return rule_result
                    else:
                        return llm_result
                else:
                    return llm_result

            return rule_result
        except Exception as e:
            logger.error(f"Intent classification failed: {e}")
            return rule_result

    def classify_multi(self, user_input: str, context_summary: str = "") -> list[dict]:
        try:
            human_content = f"用户输入: {user_input}"
            if context_summary:
                human_content += f"\n[对话上下文] {context_summary}"

            messages = [
                SystemMessage(content=self.MULTI_INTENT_SYSTEM_PROMPT),
                HumanMessage(content=human_content),
            ]
            from services.agent_runtime import agent_runtime
            response = agent_runtime.invoke_sync(self.llm, messages, "intent_classifier")
            content = response.content.strip()
            start = content.find('{')
            end = content.rfind('}') + 1
            if start != -1 and end > start:
                parsed = json.loads(content[start:end])
                intents = parsed.get("intents", [])
                if intents and isinstance(intents, list):
                    intents.sort(key=lambda x: x.get("priority", 999))
                    return intents

            return [self.classify(user_input, context_summary)]
        except Exception as e:
            logger.error(f"Multi-intent classification failed: {e}")
            return [self.classify(user_input, context_summary)]

    def record_feedback(self, user_input: str, classified_intent: str, correct: bool):
        key = (hash(user_input), classified_intent)
        with self._lock:
            if key not in self._intent_feedback:
                self._intent_feedback[key] = {"correct": 0, "total": 0}
            self._intent_feedback[key]["total"] += 1
            if correct:
                self._intent_feedback[key]["correct"] += 1
