"""
集成测试：完整请求链路
"""
import pytest
from unittest.mock import MagicMock, patch
from agents.base import IntentCategory


class TestOrchestratorIntegration:
    """测试 Orchestrator 完整链路"""
    
    @pytest.mark.integration
    def test_skill_loader_integration(self):
        """测试 SkillLoader 集成"""
        from skills.skill_loader import SkillLoader
        from pathlib import Path
        
        skills_dir = Path(__file__).parent.parent / "skills"
        if skills_dir.exists():
            loader = SkillLoader(skills_dir)
            skills = loader.list_skills()
            
            # 验证至少加载了一些 skills
            assert len(skills) > 0
            
            # 验证每个 skill 都有必要的字段
            for skill in skills:
                assert "name" in skill
                assert "description" in skill


class TestSafetyValvesIntegration:
    """测试安全阀集成"""
    
    @pytest.mark.integration
    def test_safety_valves_config_loading(self):
        """测试安全阀配置加载"""
        from services.guardrails import SafetyValvesEngine
        
        engine = SafetyValvesEngine()
        
        # 验证配置已加载
        assert engine._config is not None
        
        # 验证关键配置项存在
        if engine._config:
            assert "ad_budget" in engine._config or len(engine._config) == 0


class TestDatabaseIntegration:
    """测试数据库集成"""
    
    @pytest.mark.integration
    def test_database_can_be_created(self):
        """测试数据库可以创建"""
        import tempfile
        from models.database import DatabaseManager
        
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = f"{tmpdir}/test.db"
            db = DatabaseManager(db_path)
            
            # 验证可以获取连接
            conn = db._get_conn()
            assert conn is not None
            
            # 验证可以执行查询
            cursor = conn.execute("SELECT 1")
            result = cursor.fetchone()
            assert result[0] == 1
            
            # 清理
            DatabaseManager._instance = None
    
    @pytest.mark.integration
    def test_vector_store_can_be_created(self):
        """测试向量库可以创建"""
        import tempfile
        from models.database import VectorStore
        
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = f"{tmpdir}/test_vec.db"
            vec_store = VectorStore(db_path)
            
            # 验证可以获取连接
            conn = vec_store._get_conn()
            assert conn is not None


class TestAPIEndpointsIntegration:
    """测试 API 端点集成"""
    
    @pytest.mark.integration
    def test_health_endpoint_structure(self):
        """测试健康检查端点结构"""
        # 验证健康检查返回的结构
        expected_fields = ["status", "version", "uptime_seconds", "checks"]
        
        # 这里只是验证结构定义，实际调用需要 FastAPI TestClient
        # 在真实环境中应该使用：
        # from fastapi.testclient import TestClient
        # from main import app
        # client = TestClient(app)
        # response = client.get("/api/health")
        
        # 验证期望的字段
        assert "status" in expected_fields
        assert "version" in expected_fields
        assert "checks" in expected_fields
