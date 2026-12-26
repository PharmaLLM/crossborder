"""
数据库迁移系统 - 版本化 SQL 迁移管理

使用方式:
1. 在 migrations/ 目录下创建新的迁移文件，格式: {version:03d}_{name}.py
2. 每个迁移文件包含 MIGRATION_UP 和 MIGRATION_DOWN SQL 字符串
3. 调用 Migrator.apply_pending() 执行所有待执行的迁移
"""
import os
import importlib
from pathlib import Path
from typing import Optional
from loguru import logger


class Migrator:
    """数据库迁移管理器"""

    def __init__(self, db_manager):
        self.db = db_manager
        self.migrations_dir = Path(__file__).parent / "migrations"
        self._ensure_migration_table()

    def _ensure_migration_table(self):
        """确保迁移记录表存在"""
        conn = self.db._get_conn()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()

    def get_applied_versions(self) -> set[int]:
        """获取已应用的迁移版本号"""
        conn = self.db._get_conn()
        cursor = conn.execute("SELECT version FROM schema_migrations ORDER BY version")
        return {row[0] for row in cursor.fetchall()}

    def get_pending_migrations(self) -> list[tuple[int, str, str, str]]:
        """获取待执行的迁移列表 [(version, name, up_sql, down_sql)]"""
        if not self.migrations_dir.exists():
            logger.warning(f"Migrations directory not found: {self.migrations_dir}")
            return []

        applied = self.get_applied_versions()
        pending = []

        for file in sorted(self.migrations_dir.glob("*.py")):
            if file.name.startswith("__"):
                continue

            # 解析版本号: 001_initial.py -> 1
            try:
                version = int(file.stem.split("_")[0])
            except (ValueError, IndexError):
                logger.warning(f"Invalid migration filename: {file.name}")
                continue

            if version in applied:
                continue

            # 动态加载迁移模块
            module_name = f"models.migrations.{file.stem}"
            spec = importlib.util.spec_from_file_location(module_name, file)
            if spec is None or spec.loader is None:
                logger.warning(f"Failed to load migration module: {file}")
                continue

            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            up_sql = getattr(module, "MIGRATION_UP", "")
            down_sql = getattr(module, "MIGRATION_DOWN", "")
            name = file.stem

            if up_sql:
                pending.append((version, name, up_sql, down_sql))

        return pending

    def apply_pending(self) -> int:
        """执行所有待执行的迁移，返回成功执行的数量"""
        pending = self.get_pending_migrations()
        if not pending:
            logger.info("No pending migrations")
            return 0

        conn = self.db._get_conn()
        applied_count = 0

        for version, name, up_sql, down_sql in pending:
            try:
                logger.info(f"Applying migration {version}: {name}")
                conn.executescript(up_sql)
                conn.execute(
                    "INSERT INTO schema_migrations (version, name) VALUES (?, ?)",
                    (version, name)
                )
                conn.commit()
                applied_count += 1
                logger.info(f"Migration {version} applied successfully")
            except Exception as e:
                logger.error(f"Migration {version} failed: {e}")
                conn.rollback()
                raise

        logger.info(f"Applied {applied_count} migrations")
        return applied_count

    def rollback_last(self) -> bool:
        """回滚最后一个迁移"""
        conn = self.db._get_conn()
        cursor = conn.execute(
            "SELECT version, name FROM schema_migrations ORDER BY version DESC LIMIT 1"
        )
        row = cursor.fetchone()
        if not row:
            logger.warning("No migrations to rollback")
            return False

        version, name = row
        file = self.migrations_dir / f"{version:03d}_{name.replace(f'{version:03d}_', '')}.py"

        if not file.exists():
            logger.error(f"Migration file not found: {file}")
            return False

        # 加载迁移模块
        module_name = f"models.migrations.{file.stem}"
        spec = importlib.util.spec_from_file_location(module_name, file)
        if spec is None or spec.loader is None:
            logger.error(f"Failed to load migration module: {file}")
            return False

        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        down_sql = getattr(module, "MIGRATION_DOWN", "")

        if not down_sql:
            logger.error(f"No MIGRATION_DOWN defined for migration {version}")
            return False

        try:
            logger.info(f"Rolling back migration {version}: {name}")
            conn.executescript(down_sql)
            conn.execute("DELETE FROM schema_migrations WHERE version = ?", (version,))
            conn.commit()
            logger.info(f"Migration {version} rolled back successfully")
            return True
        except Exception as e:
            logger.error(f"Rollback of migration {version} failed: {e}")
            conn.rollback()
            return False
