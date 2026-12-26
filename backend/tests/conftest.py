"""Pytest configuration and fixtures."""
import pytest
import tempfile
import os
from pathlib import Path


# Tests must never open the workspace's operational databases, including during collection.
_test_databases = tempfile.TemporaryDirectory(prefix="crossborder-tests-")
os.environ["DB_PATH"] = os.path.join(_test_databases.name, "business.db")
os.environ["VEC_DB_PATH"] = os.path.join(_test_databases.name, "vector.db")


def pytest_unconfigure(config):
    _test_databases.cleanup()


@pytest.fixture
def temp_db_path():
    """Create a temporary database path for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield os.path.join(tmpdir, "test.db")


@pytest.fixture
def temp_skills_dir():
    """Create a temporary skills directory for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        skills_dir = Path(tmpdir)
        
        # Create a test skill
        test_skill_dir = skills_dir / "test_skill"
        test_skill_dir.mkdir()
        
        # Create SKILL.md with frontmatter
        skill_md = test_skill_dir / "SKILL.md"
        skill_md.write_text("""---
name: test_skill
description: A test skill for unit testing
version: 1.0.0
author: Test
tags:
  - test
---

# Test Skill

This is a test skill body.
""")
        
        yield skills_dir


@pytest.fixture
def sample_user_inputs():
    """Sample user inputs for testing intent classification."""
    return {
        "comment_analysis": [
            "分析最新的差评",
            "查看评论情感",
            "帮我处理客户反馈",
        ],
        "ad_optimization": [
            "优化广告 ROAS",
            "降低 ACOS",
            "调整广告预算",
        ],
        "product_analysis": [
            "分析产品趋势",
            "选品建议",
            "竞品分析",
        ],
        "supply_chain": [
            "库存预警",
            "补货建议",
            "物流跟踪",
        ],
        "content_creation": [
            "生成产品文案",
            "优化标题",
            "创建视频脚本",
        ],
    }
