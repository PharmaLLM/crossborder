"""
测试数据库操作
"""
import pytest
import tempfile
import os
from pathlib import Path


class TestDatabaseManager:
    """测试数据库管理器"""
    
    def test_database_initialization(self):
        """测试数据库初始化"""
        from models.database import DatabaseManager
        
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            db = DatabaseManager(db_path)
            
            assert db is not None
            # 数据库连接应该能成功建立
            conn = db._get_conn()
            assert conn is not None
            
            # 清理单例
            DatabaseManager._instance = None
    
    def test_singleton_pattern(self):
        """测试单例模式"""
        from models.database import DatabaseManager
        
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            
            db1 = DatabaseManager(db_path)
            db2 = DatabaseManager(db_path)
            
            assert db1 is db2
            
            # 清理单例
            DatabaseManager._instance = None
    
    def test_table_creation(self):
        """测试表创建"""
        from models.database import DatabaseManager
        
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            db = DatabaseManager(db_path)
            
            conn = db._get_conn()
            cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = {row[0] for row in cursor.fetchall()}
            
            # 验证核心表存在
            assert "agents" in tables
            assert "products" in tables
            assert "orders" in tables
            assert "inventory" in tables
            
            # 清理单例
            DatabaseManager._instance = None
    
    def test_connection_management(self):
        """测试连接管理"""
        from models.database import DatabaseManager
        
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            db = DatabaseManager(db_path)
            
            conn1 = db._get_conn()
            conn2 = db._get_conn()
            
            # 同一线程应该返回同一连接
            assert conn1 is conn2
            
            # 清理单例
            DatabaseManager._instance = None


class TestVectorStore:
    """测试向量存储"""
    
    def test_vector_store_initialization(self):
        """测试向量存储初始化"""
        from models.database import VectorStore
        
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test_vec.db")
            vec_store = VectorStore(db_path)
            
            assert vec_store is not None
            # 验证连接可以成功建立
            conn = vec_store._get_conn()
            assert conn is not None
    
    def test_comment_insertion(self):
        """测试评论插入"""
        from models.database import VectorStore
        
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test_vec.db")
            vec_store = VectorStore(db_path)
            
            comment = {
                "id": "test_comment_1",
                "platform": "amazon",
                "author": "Test User",
                "content": "This is a test comment",
                "language": "en",
                "sentiment": "positive",
            }
            
            comment_id = vec_store.insert_comment(comment)
            assert comment_id == "test_comment_1"
            
            # 验证评论存在
            exists = vec_store.comment_exists("test_comment_1")
            assert exists is True
    
    def test_chat_memory(self):
        """测试聊天记忆"""
        from models.database import VectorStore
        
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test_vec.db")
            vec_store = VectorStore(db_path)
            
            session_id = "test_session"
            
            # 保存消息
            vec_store.save_chat_message(session_id, "user", "Hello")
            vec_store.save_chat_message(session_id, "assistant", "Hi there!")
            
            # 获取历史
            history = vec_store.get_chat_history(session_id, limit=10)
            
            assert len(history) == 2
            assert history[0]["role"] == "user"
            assert history[0]["content"] == "Hello"
            assert history[1]["role"] == "assistant"
            assert history[1]["content"] == "Hi there!"
    
    def test_agent_logging(self):
        """测试 Agent 日志记录"""
        from models.database import VectorStore
        
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test_vec.db")
            vec_store = VectorStore(db_path)
            
            # 记录 Agent 动作
            vec_store.log_agent_action("test_agent", "test_action", "success", "Test detail")
            
            # 获取日志
            logs = vec_store.get_agent_logs(agent="test_agent", limit=10)
            
            assert len(logs) == 1
            assert logs[0]["agent_id"] == "test_agent"
            assert logs[0]["action"] == "test_action"
            assert logs[0]["status"] == "success"
