"""
迁移 001: 初始数据库结构

这是第一个迁移，标记数据库的初始状态。
所有表已在 database.py 的 ALL_TABLES_SQL 中定义。
"""

MIGRATION_UP = """
-- 初始迁移：标记数据库已初始化
-- 所有表已在 database.py 中创建
SELECT 1;
"""

MIGRATION_DOWN = """
-- 回滚：不做任何操作（保留现有表）
SELECT 1;
"""
