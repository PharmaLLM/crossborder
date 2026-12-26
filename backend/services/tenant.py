import json
import time
import hashlib
from loguru import logger
from models.database import database


PLAN_QUOTAS = {
    "free": {
        "max_users": 3,
        "max_products": 100,
        "max_kb_docs": 50,
        "max_api_calls_day": 1000,
    },
    "pro": {
        "max_users": 10,
        "max_products": 1000,
        "max_kb_docs": 500,
        "max_api_calls_day": 10000,
    },
    "enterprise": {
        "max_users": 50,
        "max_products": 10000,
        "max_kb_docs": 5000,
        "max_api_calls_day": 100000,
    },
}

ROLE_HIERARCHY = ["owner", "admin", "member", "viewer"]

MIGRATE_TABLES = [
    "products",
    "inventory",
    "ad_campaigns",
    "ad_metrics",
    "purchase_orders",
    "knowledge_docs",
    "knowledge_chunks",
]

RESOURCE_TO_QUOTA_KEY = {
    "users": "max_users",
    "products": "max_products",
    "kb_docs": "max_kb_docs",
    "api_calls": "max_api_calls_day",
}


class TenantManager:

    def __init__(self):
        self._ensure_tables()

    def _ensure_tables(self):
        conn = database._get_conn()
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tenants (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                plan TEXT DEFAULT 'free',
                config TEXT DEFAULT '{}',
                quotas TEXT DEFAULT '{}',
                usage TEXT DEFAULT '{}',
                status TEXT DEFAULT 'active',
                created_at REAL NOT NULL,
                expires_at REAL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tenant_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                role TEXT DEFAULT 'member',
                joined_at REAL NOT NULL,
                UNIQUE(tenant_id, user_id)
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_tenant_members_tenant ON tenant_members(tenant_id)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_tenant_members_user ON tenant_members(user_id)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_tenants_status ON tenants(status)"
        )
        conn.commit()
        logger.info("TenantManager: tables ensured")

    def create_tenant(self, name: str, plan: str = "free", owner_user_id: str = "") -> str:
        raw = f"{name}:{time.time()}:{id(self)}"
        tenant_id = "tenant_" + hashlib.sha256(raw.encode()).hexdigest()[:12]
        quotas = PLAN_QUOTAS.get(plan, PLAN_QUOTAS["free"])
        now = time.time()
        conn = database._get_conn()
        conn.execute(
            """
            INSERT INTO tenants (id, name, plan, config, quotas, usage, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                tenant_id,
                name,
                plan,
                json.dumps({}),
                json.dumps(quotas),
                json.dumps({}),
                "active",
                now,
            ),
        )
        if owner_user_id:
            conn.execute(
                """
                INSERT INTO tenant_members (tenant_id, user_id, role, joined_at)
                VALUES (?, ?, ?, ?)
                """,
                (tenant_id, owner_user_id, "owner", now),
            )
        conn.commit()
        logger.info(f"TenantManager: created tenant {tenant_id} ({name}, plan={plan})")
        return tenant_id

    def get_tenant(self, tenant_id: str) -> dict:
        conn = database._get_conn()
        cursor = conn.execute("SELECT * FROM tenants WHERE id = ?", (tenant_id,))
        row = cursor.fetchone()
        if not row:
            return {}
        columns = [desc[0] for desc in cursor.description]
        result = dict(zip(columns, row))
        for key in ("config", "quotas", "usage"):
            if key in result and isinstance(result[key], str):
                result[key] = json.loads(result[key])
        return result

    def update_tenant(
        self,
        tenant_id: str,
        name: str = None,
        plan: str = None,
        config: dict = None,
    ):
        conn = database._get_conn()
        tenant = self.get_tenant(tenant_id)
        if not tenant:
            logger.warning(f"TenantManager: tenant {tenant_id} not found for update")
            return
        updates = []
        params = []
        if name is not None:
            updates.append("name = ?")
            params.append(name)
        if plan is not None:
            updates.append("plan = ?")
            params.append(plan)
            new_quotas = PLAN_QUOTAS.get(plan, PLAN_QUOTAS["free"])
            updates.append("quotas = ?")
            params.append(json.dumps(new_quotas))
        if config is not None:
            merged = {**tenant.get("config", {}), **config}
            updates.append("config = ?")
            params.append(json.dumps(merged))
        if not updates:
            return
        params.append(tenant_id)
        conn.execute(
            f"UPDATE tenants SET {', '.join(updates)} WHERE id = ?", params
        )
        conn.commit()
        logger.info(f"TenantManager: updated tenant {tenant_id}")

    def suspend_tenant(self, tenant_id: str):
        conn = database._get_conn()
        conn.execute(
            "UPDATE tenants SET status = 'suspended' WHERE id = ?", (tenant_id,)
        )
        conn.commit()
        logger.info(f"TenantManager: suspended tenant {tenant_id}")

    def delete_tenant(self, tenant_id: str):
        conn = database._get_conn()
        conn.execute(
            "UPDATE tenants SET status = 'deleted' WHERE id = ?", (tenant_id,)
        )
        conn.commit()
        logger.info(f"TenantManager: soft-deleted tenant {tenant_id}")

    def add_member(self, tenant_id: str, user_id: str, role: str = "member"):
        conn = database._get_conn()
        now = time.time()
        try:
            conn.execute(
                """
                INSERT INTO tenant_members (tenant_id, user_id, role, joined_at)
                VALUES (?, ?, ?, ?)
                """,
                (tenant_id, user_id, role, now),
            )
            conn.commit()
            logger.info(
                f"TenantManager: added member {user_id} to tenant {tenant_id} as {role}"
            )
        except Exception as e:
            logger.warning(
                f"TenantManager: failed to add member {user_id} to tenant {tenant_id}: {e}"
            )

    def remove_member(self, tenant_id: str, user_id: str):
        conn = database._get_conn()
        conn.execute(
            "DELETE FROM tenant_members WHERE tenant_id = ? AND user_id = ?",
            (tenant_id, user_id),
        )
        conn.commit()
        logger.info(
            f"TenantManager: removed member {user_id} from tenant {tenant_id}"
        )

    def update_member_role(self, tenant_id: str, user_id: str, role: str):
        conn = database._get_conn()
        conn.execute(
            "UPDATE tenant_members SET role = ? WHERE tenant_id = ? AND user_id = ?",
            (role, tenant_id, user_id),
        )
        conn.commit()
        logger.info(
            f"TenantManager: updated member {user_id} role to {role} in tenant {tenant_id}"
        )

    def get_members(self, tenant_id: str) -> list[dict]:
        conn = database._get_conn()
        cursor = conn.execute(
            "SELECT * FROM tenant_members WHERE tenant_id = ?", (tenant_id,)
        )
        columns = [desc[0] for desc in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def get_user_tenants(self, user_id: str) -> list[dict]:
        conn = database._get_conn()
        cursor = conn.execute(
            """
            SELECT t.* FROM tenants t
            JOIN tenant_members tm ON t.id = tm.tenant_id
            WHERE tm.user_id = ? AND t.status != 'deleted'
            """,
            (user_id,),
        )
        columns = [desc[0] for desc in cursor.description]
        results = []
        for row in cursor.fetchall():
            item = dict(zip(columns, row))
            for key in ("config", "quotas", "usage"):
                if key in item and isinstance(item[key], str):
                    item[key] = json.loads(item[key])
            results.append(item)
        return results

    def list_all_tenants(self) -> list[dict]:
        conn = database._get_conn()
        cursor = conn.execute(
            "SELECT * FROM tenants WHERE status != 'deleted' ORDER BY created_at DESC"
        )
        columns = [desc[0] for desc in cursor.description]
        results = []
        for row in cursor.fetchall():
            item = dict(zip(columns, row))
            for key in ("config", "quotas", "usage"):
                if key in item and isinstance(item[key], str):
                    item[key] = json.loads(item[key])
            results.append(item)
        return results

    def check_permission(
        self, tenant_id: str, user_id: str, required_role: str = "member"
    ) -> bool:
        conn = database._get_conn()
        cursor = conn.execute(
            "SELECT role FROM tenant_members WHERE tenant_id = ? AND user_id = ?",
            (tenant_id, user_id),
        )
        row = cursor.fetchone()
        if not row:
            return False
        user_role = row[0]
        if required_role not in ROLE_HIERARCHY or user_role not in ROLE_HIERARCHY:
            return False
        return ROLE_HIERARCHY.index(user_role) <= ROLE_HIERARCHY.index(required_role)

    def check_quota(self, tenant_id: str, resource: str) -> bool:
        tenant = self.get_tenant(tenant_id)
        if not tenant:
            return False
        quotas = tenant.get("quotas", {})
        usage = tenant.get("usage", {})
        quota_key = RESOURCE_TO_QUOTA_KEY.get(resource)
        if not quota_key:
            return False
        max_val = quotas.get(quota_key, 0)
        current_val = usage.get(resource, 0)
        return current_val < max_val

    def increment_usage(self, tenant_id: str, resource: str, amount: int = 1):
        tenant = self.get_tenant(tenant_id)
        if not tenant:
            return
        usage = tenant.get("usage", {})
        usage[resource] = usage.get(resource, 0) + amount
        conn = database._get_conn()
        conn.execute(
            "UPDATE tenants SET usage = ? WHERE id = ?",
            (json.dumps(usage), tenant_id),
        )
        conn.commit()

    def get_usage(self, tenant_id: str) -> dict:
        tenant = self.get_tenant(tenant_id)
        if not tenant:
            return {}
        quotas = tenant.get("quotas", {})
        usage = tenant.get("usage", {})
        result = {}
        for resource, quota_key in RESOURCE_TO_QUOTA_KEY.items():
            result[resource] = {
                "used": usage.get(resource, 0),
                "limit": quotas.get(quota_key, 0),
            }
        return result

    def apply_tenant_filter(
        self, query: str, tenant_id: str, table_alias: str = ""
    ) -> str:
        prefix = f"{table_alias}." if table_alias else ""
        if "WHERE" in query.upper():
            filtered = query + f" AND {prefix}tenant_id = ?"
        else:
            filtered = query + f" WHERE {prefix}tenant_id = ?"
        return filtered

    def migrate_existing_data(self, tenant_id: str):
        conn = database._get_conn()
        for table in MIGRATE_TABLES:
            try:
                conn.execute(
                    f"ALTER TABLE {table} ADD COLUMN tenant_id TEXT DEFAULT ''"
                )
            except Exception:
                pass
            try:
                conn.execute(
                    f"UPDATE {table} SET tenant_id = ? WHERE tenant_id = '' OR tenant_id IS NULL",
                    (tenant_id,),
                )
            except Exception as e:
                logger.warning(
                    f"TenantManager: migrate {table} data failed: {e}"
                )
        try:
            for table in MIGRATE_TABLES:
                conn.execute(
                    f"CREATE INDEX IF NOT EXISTS idx_{table}_tenant_id ON {table}(tenant_id)"
                )
        except Exception as e:
            logger.warning(f"TenantManager: create tenant_id indexes failed: {e}")
        conn.commit()
        logger.info(f"TenantManager: migrated existing data to tenant {tenant_id}")


tenant_manager = TenantManager()
