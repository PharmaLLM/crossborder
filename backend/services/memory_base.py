"""Q1: 记忆存储基类 - 消除 memory.py 中的重复模式。

设计目标:
1. 统一数据库连接管理 —— 用 `database.get_connection()` 上下文管理器
   替代散落各处的 `database._get_conn()` 直接调用(符合项目硬约束:
   "AdOptimizationDB connections must be obtained via _mgr.get_connection()
   context manager, not direct _get_conn() calls")。

2. 统一表初始化模式 —— double-checked locking + 幂等标志,
   避免每个子类重复写一遍 if _initialized / with _lock / try-except 模板。

3. 提供 CRUD 辅助方法 —— _execute / _query / _execute_many,
   子类只需提供 SQL 和参数,无需重复写连接获取和异常处理。

4. 向后兼容 —— 子类可以继续用自己的 @staticmethod 方法,
   只需在需要时调用基类的 _db_conn() / _ensure_table_once()。

使用示例:

    class ProceduralMemory(BaseMemoryStore):
        _table_name = "procedural_memory"
        TABLE_SQL = \"\"\"CREATE TABLE IF NOT EXISTS procedural_memory (...\"\"\"

        @classmethod
        def record_approach(cls, agent_name, ...):
            cls.ensure_table()
            with cls.db_conn() as conn:
                conn.execute("INSERT INTO ...", (agent_name, ...))
                conn.commit()

        @classmethod
        def _migrate(cls, conn):
            # 可选:表迁移逻辑
            try:
                conn.execute("ALTER TABLE procedural_memory ADD COLUMN ...")
            except Exception:
                pass
"""
import threading
from contextlib import contextmanager
from typing import Any, Optional
from loguru import logger

from models.database import database


class BaseMemoryStore:
    """所有持久化记忆存储的基类。

    子类约定:
    - 设置 `_table_name`(用于日志)
    - 设置 `TABLE_SQL`(单表)或 `TABLES_SQL`(多表,列表)
    - 可选覆盖 `_migrate(conn)` 实现表结构迁移
    - 可选覆盖 `_ensure_table()` 实现自定义初始化(如需要加载 sqlite 扩展)

    注意:
        所有方法都是 @classmethod,子类无需实例化即可使用。
        与现有 @staticmethod 调用方式完全兼容(ClassName.method())。
    """

    # 子类覆盖以下类属性
    _table_name: str = "base_memory"
    TABLE_SQL: str = ""
    TABLES_SQL: list[str] = []

    # 幂等初始化标志 + 锁(每个子类独立,通过 __init_subclass__ 自动创建)
    _initialized: bool = False
    _lock: threading.Lock = threading.Lock()

    def __init_subclass__(cls, **kwargs):
        """子类创建时自动分配独立的 _initialized 和 _lock,
        避免不同子类共享基类的状态(否则一个子类初始化后会误认为其他子类也已初始化)。
        """
        super().__init_subclass__(**kwargs)
        # 仅当子类未显式定义时才设置(允许子类覆盖)
        if "_initialized" not in cls.__dict__:
            cls._initialized = False
        if "_lock" not in cls.__dict__:
            cls._lock = threading.Lock()

    # ------------------------------------------------------------------
    # 连接管理
    # ------------------------------------------------------------------
    @classmethod
    @contextmanager
    def db_conn(cls):
        """数据库连接上下文管理器。

        符合项目硬约束:用 `database.get_connection()` 而非 `database._get_conn()`。
        异常时自动回滚,正常退出时不自动 commit(由调用方决定何时 commit)。

        用法:
            with cls.db_conn() as conn:
                conn.execute("INSERT ...", ...)
                conn.commit()  # 显式提交
        """
        with database.get_connection() as conn:
            yield conn

    # ------------------------------------------------------------------
    # 表初始化(double-checked locking 模板)
    # ------------------------------------------------------------------
    @classmethod
    def ensure_table(cls) -> None:
        """幂等的表初始化,使用 double-checked locking 避免重复初始化。

        子类通常无需覆盖此方法,只需提供 TABLE_SQL / TABLES_SQL / _migrate()。
        若需要特殊初始化(如加载 sqlite 扩展),覆盖此方法即可。
        """
        if cls._initialized:
            return
        with cls._lock:
            if cls._initialized:
                return
            try:
                with cls.db_conn() as conn:
                    if cls.TABLE_SQL:
                        conn.execute(cls.TABLE_SQL)
                    for sql in cls.TABLES_SQL:
                        conn.execute(sql)
                    cls._migrate(conn)
                    conn.commit()
                cls._initialized = True
                logger.debug(f"[{cls._table_name}] table ensured")
            except Exception as e:
                logger.warning(f"Failed to ensure {cls._table_name} table: {e}")

    @classmethod
    def _migrate(cls, conn) -> None:
        """子类可覆盖:执行表结构迁移(如 ALTER TABLE ADD COLUMN)。

        默认实现为空。子类可以在这里添加幂等的列迁移逻辑,
        用 try-except 包裹 ALTER 语句以处理列已存在的情况。
        """
        pass

    # ------------------------------------------------------------------
    # CRUD 辅助方法(子类可选使用)
    # ------------------------------------------------------------------
    @classmethod
    def _execute(cls, sql: str, params: tuple = ()) -> Optional[int]:
        """执行单条写操作,返回 lastrowid。

        自动处理连接获取、异常回滚。调用方无需写 try-except。
        若需要更细粒度控制(如事务边界),请直接用 db_conn()。
        """
        try:
            with cls.db_conn() as conn:
                cursor = conn.execute(sql, params)
                conn.commit()
                return cursor.lastrowid
        except Exception as e:
            logger.warning(f"[{cls._table_name}] execute failed: {e}")
            return None

    @classmethod
    def _execute_many(cls, sql: str, params_list: list[tuple]) -> int:
        """批量执行写操作,返回受影响行数。"""
        try:
            with cls.db_conn() as conn:
                cursor = conn.executemany(sql, params_list)
                conn.commit()
                return cursor.rowcount
        except Exception as e:
            logger.warning(f"[{cls._table_name}] execute_many failed: {e}")
            return 0

    @classmethod
    def _query(cls, sql: str, params: tuple = ()) -> list[dict]:
        """执行查询,返回 dict 列表。

        不依赖 row_factory,直接用 cursor.description 手动转换,
        避免与外部代码设置的 row_factory 冲突。
        """
        try:
            with cls.db_conn() as conn:
                cursor = conn.execute(sql, params)
                if not cursor.description:
                    return []
                cols = [c[0] for c in cursor.description]
                return [dict(zip(cols, row)) for row in cursor.fetchall()]
        except Exception as e:
            logger.warning(f"[{cls._table_name}] query failed: {e}")
            return []

    @classmethod
    def _query_one(cls, sql: str, params: tuple = ()) -> Optional[dict]:
        """执行查询,返回单条 dict(无结果返回 None)。"""
        try:
            with cls.db_conn() as conn:
                cursor = conn.execute(sql, params)
                if not cursor.description:
                    return None
                cols = [c[0] for c in cursor.description]
                row = cursor.fetchone()
                return dict(zip(cols, row)) if row else None
        except Exception as e:
            logger.warning(f"[{cls._table_name}] query_one failed: {e}")
            return None
