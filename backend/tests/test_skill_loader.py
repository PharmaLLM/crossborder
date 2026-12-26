"""
测试 Skill 加载器
"""
import pytest
from pathlib import Path
from skills.skill_loader import SkillLoader


class TestSkillLoader:
    """测试 Skill 加载和元数据解析"""

    def test_load_skill_metadata(self, temp_skills_dir):
        """测试加载 Skill 元数据"""
        loader = SkillLoader(temp_skills_dir)
        
        assert len(loader.skills) == 1
        assert "test_skill" in loader.skills
        
        skill = loader.skills["test_skill"]
        assert skill.metadata.name == "test_skill"
        assert skill.metadata.description == "A test skill for unit testing"

    def test_find_skill_by_name(self, temp_skills_dir):
        """测试通过名称查找 Skill"""
        loader = SkillLoader(temp_skills_dir)
        
        skill = loader.find_by_name("test_skill")
        assert skill is not None
        assert skill.metadata.name == "test_skill"

    def test_find_skill_not_found(self, temp_skills_dir):
        """测试查找不存在的 Skill"""
        loader = SkillLoader(temp_skills_dir)
        
        skill = loader.find_by_name("nonexistent_skill")
        assert skill is None

    def test_list_skills(self, temp_skills_dir):
        """测试列出所有 Skill"""
        loader = SkillLoader(temp_skills_dir)
        
        skills_list = loader.list_skills()
        assert len(skills_list) == 1
        assert skills_list[0]["name"] == "test_skill"
        assert skills_list[0]["description"] == "A test skill for unit testing"

    def test_empty_skills_directory(self):
        """测试空目录"""
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            loader = SkillLoader(Path(tmpdir))
            assert len(loader.skills) == 0

    def test_skill_without_frontmatter(self):
        """测试缺少 frontmatter 的 Skill"""
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            skills_dir = Path(tmpdir)
            skill_dir = skills_dir / "bad_skill"
            skill_dir.mkdir()
            
            # 创建没有 frontmatter 的 SKILL.md
            skill_md = skill_dir / "SKILL.md"
            skill_md.write_text("# Bad Skill\n\nNo frontmatter here.")
            
            # 应该跳过而不是抛出异常
            loader = SkillLoader(skills_dir)
            assert len(loader.skills) == 0

