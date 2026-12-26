"""
测试意图分类器
"""
import pytest
from unittest.mock import MagicMock
from agents.base import IntentCategory


class TestTFIDFClassify:
    """测试 TF-IDF 规则分类"""

    def _make_classifier(self):
        """创建分类器实例，绕过 LLM 初始化"""
        from services.intent_classifier import CalibratedIntentClassifier
        classifier = CalibratedIntentClassifier.__new__(CalibratedIntentClassifier)
        classifier._intent_feedback = {}
        classifier._cache = {}
        classifier._cache_ttl = 300
        classifier.llm = MagicMock()
        return classifier

    def test_comment_analysis_keywords(self):
        classifier = self._make_classifier()
        result = classifier._tfidf_classify("分析最新的差评")
        assert result["intent"] == IntentCategory.COMMENT_ANALYSIS
        assert result["confidence"] > 0.0

    def test_ad_optimization_keywords(self):
        classifier = self._make_classifier()
        result = classifier._tfidf_classify("优化广告 ROAS 表现")
        assert result["intent"] == IntentCategory.AD_OPTIMIZATION
        assert result["confidence"] > 0.0

    def test_supply_chain_keywords(self):
        classifier = self._make_classifier()
        result = classifier._tfidf_classify("库存预警，需要补货")
        assert result["intent"] == IntentCategory.SUPPLY_CHAIN
        assert result["confidence"] > 0.0

    def test_content_creation_keywords(self):
        classifier = self._make_classifier()
        result = classifier._tfidf_classify("帮我生成产品文案")
        assert result["intent"] == IntentCategory.CONTENT_CREATION
        assert result["confidence"] > 0.0

    def test_general_fallback(self):
        classifier = self._make_classifier()
        result = classifier._tfidf_classify("你好，请问一下")
        assert result["intent"] == IntentCategory.GENERAL
        assert result["confidence"] == 0.0

    def test_confidence_formula_improved(self):
        """验证优化后的评分公式：单关键词匹配应达到较高置信度"""
        classifier = self._make_classifier()
        result = classifier._tfidf_classify("广告")
        assert result["confidence"] >= 0.5, f"单关键词置信度应 >= 0.5，实际: {result['confidence']}"

    def test_cache_hit(self):
        """验证缓存命中"""
        classifier = self._make_classifier()
        user_input = "分析差评"

        # 第一次调用
        result1 = classifier.classify(user_input)

        # 第二次调用应命中缓存
        result2 = classifier.classify(user_input)
        assert result1 == result2

    def test_classify_returns_entities(self):
        """验证分类结果包含 entities 字段"""
        classifier = self._make_classifier()
        result = classifier._tfidf_classify("广告优化")
        assert "entities" in result
        assert isinstance(result["entities"], dict)
