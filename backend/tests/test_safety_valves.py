"""
测试安全阀机制
"""
import pytest
from services.guardrails import SafetyValvesEngine


class TestSafetyValves:
    """测试安全阀引擎"""
    
    def setup_method(self):
        """每个测试前初始化安全阀引擎"""
        self.engine = SafetyValvesEngine()
    
    def test_ad_budget_daily_max_pass(self):
        """测试广告预算日限额 - 通过"""
        result = self.engine.check_ad_budget(daily_spend=300)
        assert result.allowed is True
        assert result.valve_type == "ad_budget"
    
    def test_ad_budget_daily_max_exceeded(self):
        """测试广告预算日限额 - 超限"""
        result = self.engine.check_ad_budget(daily_spend=600)
        assert result.allowed is False
        assert "超过上限" in result.reason
        assert result.valve_type == "ad_daily_max"
    
    def test_ad_budget_campaign_max_pass(self):
        """测试广告活动预算上限 - 通过"""
        result = self.engine.check_ad_budget(daily_spend=100, campaign_budget=150)
        assert result.allowed is True
    
    def test_ad_budget_campaign_max_exceeded(self):
        """测试广告活动预算上限 - 超限"""
        result = self.engine.check_ad_budget(daily_spend=100, campaign_budget=250)
        assert result.allowed is False
        assert result.valve_type == "ad_campaign_max"
    
    def test_inventory_min_stock_pass(self):
        """测试库存最低警戒线 - 通过"""
        result = self.engine.check_inventory(current_stock=20)
        assert result.allowed is True
        assert result.valve_type == "inventory"
    
    def test_inventory_min_stock_exceeded(self):
        """测试库存最低警戒线 - 低于警戒线"""
        result = self.engine.check_inventory(current_stock=3)
        assert result.allowed is False
        assert result.valve_type == "inventory_min"
    
    def test_inventory_reorder_max_pass(self):
        """测试补货数量上限 - 通过"""
        result = self.engine.check_inventory(current_stock=50, reorder_quantity=500)
        assert result.allowed is True
    
    def test_inventory_reorder_max_exceeded(self):
        """测试补货数量上限 - 超限"""
        result = self.engine.check_inventory(current_stock=50, reorder_quantity=1500)
        assert result.allowed is False
        assert result.valve_type == "inventory_reorder"
    
    def test_pricing_change_pct_pass(self):
        """测试价格调整幅度 - 通过"""
        result = self.engine.check_pricing(new_price=120, old_price=100)
        assert result.allowed is True
    
    def test_pricing_change_pct_exceeded(self):
        """测试价格调整幅度 - 超限"""
        result = self.engine.check_pricing(new_price=150, old_price=100)
        assert result.allowed is False
        assert "价格调整幅度" in result.reason
    
    def test_pricing_min_price_exceeded(self):
        """测试最低价格限制"""
        result = self.engine.check_pricing(new_price=0.5)
        assert result.allowed is False
        assert result.valve_type == "price_min"
    
    def test_pricing_max_price_exceeded(self):
        """测试最高价格限制"""
        result = self.engine.check_pricing(new_price=15000)
        assert result.allowed is False
        assert result.valve_type == "price_max"
    
    def test_content_forbidden_keywords(self):
        """测试内容禁用词"""
        result = self.engine.check_content_publish(content="This is 100% guaranteed to work!")
        assert result.allowed is False
        assert "禁止" in result.reason
    
    def test_content_max_length_exceeded(self):
        """测试内容最大长度"""
        long_content = "a" * 600
        result = self.engine.check_content_publish(content=long_content)
        assert result.allowed is False
        assert result.valve_type == "content_length"
    
    def test_content_pass(self):
        """测试内容检查 - 通过"""
        result = self.engine.check_content_publish(content="This is a normal product description.")
        assert result.allowed is True
        assert result.valve_type == "content"
    
    def test_result_to_dict(self):
        """测试结果转字典"""
        result = self.engine.check_ad_budget(daily_spend=600)
        result_dict = result.to_dict()
        
        assert "allowed" in result_dict
        assert "reason" in result_dict
        assert "valve_type" in result_dict
        assert "current_value" in result_dict
        assert "limit_value" in result_dict
        
        assert result_dict["allowed"] is False
        assert result_dict["current_value"] == 600
        assert result_dict["limit_value"] == 500

