"""N2: Palantir Ontology Service

基于 Palantir Ontology FDE 方法论的统一业务实体模型。
本服务加载 config/ontology.yaml 声明的 Object Types / Link Types / Action Types,
并提供图查询能力,让 Agent 可以从任意实体出发,遍历到所有关联实体。

核心能力:
    1. load_ontology()           — 加载 ontology.yaml,缓存解析结果
    2. get_object_type(name)     — 查询某类实体的 schema(表名、主键、属性)
    3. get_neighbors(type, id)   — 给定一个实体,返回所有关联实体(图遍历)
       - 对 kind=foreign_key 的关系:直接 SQL JOIN 查询
       - 对 kind=dynamic 的关系:查 entity_relations 表
       - 对 kind=derived 的关系:按预定义 join 路径查询
    4. add_relation(...)         — 运行时发现并写入动态关系
    5. infer_product_supplier()  — 推断"产品-供应商"关系(示例派生逻辑)
    6. graph_summary(...)        — 给 Agent 用的人类可读图概览

设计原则:
    - 声明式优先:静态关系靠 ontology.yaml 描述,代码只负责执行
    - 动态关系可追溯:每条 entity_relations 记录都带 source 和 confidence
    - 单例模式:全系统共享同一份 ontology 缓存
"""
import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Optional
from loguru import logger
import yaml


_ONTOLOGY_INSTANCE = None
_ONTOLOGY_LOCK = threading.Lock()


def get_ontology():
    """获取 OntologyService 单例。项目硬约束:所有 OntologyService 实例必须通过此函数获取。"""
    global _ONTOLOGY_INSTANCE
    if _ONTOLOGY_INSTANCE is None:
        with _ONTOLOGY_LOCK:
            if _ONTOLOGY_INSTANCE is None:
                _ONTOLOGY_INSTANCE = OntologyService()
    return _ONTOLOGY_INSTANCE


class OntologyService:
    """Palantir Ontology 服务:加载本体声明 + 提供图查询能力"""

    def __init__(self, ontology_path: Optional[str] = None):
        if ontology_path is None:
            ontology_path = str(Path(__file__).parent.parent / "config" / "ontology.yaml")
        self.ontology_path = ontology_path
        self._lock = threading.Lock()
        self._ontology: dict = {}
        self._object_types: dict = {}
        self._link_types: list[dict] = []
        self._action_types: list[dict] = []
        # 反向索引:link_types by source_type / target_type
        self._links_by_source: dict[str, list[dict]] = {}
        self._links_by_target: dict[str, list[dict]] = {}
        self.load_ontology()

    # ============================================================
    # 加载与解析
    # ============================================================
    def load_ontology(self) -> bool:
        """加载并解析 ontology.yaml"""
        try:
            with open(self.ontology_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            if not isinstance(data, dict):
                logger.warning(f"[Ontology] Invalid ontology yaml structure")
                return False

            with self._lock:
                self._ontology = data
                self._object_types = data.get("object_types", {}) or {}
                self._link_types = data.get("link_types", []) or []
                self._action_types = data.get("action_types", []) or []
                self._links_by_source = {}
                self._links_by_target = {}
                for link in self._link_types:
                    src = link.get("source")
                    tgt = link.get("target")
                    if src:
                        self._links_by_source.setdefault(src, []).append(link)
                    if tgt:
                        self._links_by_target.setdefault(tgt, []).append(link)

            logger.info(
                f"[Ontology] Loaded: {len(self._object_types)} object types, "
                f"{len(self._link_types)} link types, {len(self._action_types)} action types"
            )
            return True
        except FileNotFoundError:
            logger.warning(f"[Ontology] ontology.yaml not found at {self.ontology_path}")
            return False
        except yaml.YAMLError as e:
            logger.error(f"[Ontology] Failed to parse ontology.yaml: {e}")
            return False
        except (OSError, IOError) as e:
            # Q2: 文件读写错误(权限/磁盘)
            logger.error(f"[Ontology] Failed to load ontology (file IO): {e}")
            return False
        except Exception as e:
            # Q2: 其他未预期异常兜底
            logger.error(f"[Ontology] Failed to load ontology: {e}")
            return False

    def reload(self) -> bool:
        """重新加载 ontology.yaml(配置更新后调用)"""
        return self.load_ontology()

    # ============================================================
    # Schema 查询
    # ============================================================
    def get_object_types(self) -> dict:
        """返回所有 Object Type 的 schema"""
        with self._lock:
            return dict(self._object_types)

    def get_object_type(self, name: str) -> Optional[dict]:
        """查询单个 Object Type 的 schema(表名、主键、属性)"""
        with self._lock:
            return self._object_types.get(name)

    def get_link_types(self) -> list[dict]:
        """返回所有 Link Type"""
        with self._lock:
            return list(self._link_types)

    def get_links_from(self, source_type: str) -> list[dict]:
        """查询从某类实体出发的所有关系"""
        with self._lock:
            return list(self._links_by_source.get(source_type, []))

    def get_links_to(self, target_type: str) -> list[dict]:
        """查询指向某类实体的所有关系"""
        with self._lock:
            return list(self._links_by_target.get(target_type, []))

    def get_action_types(self) -> list[dict]:
        """返回所有 Action Type"""
        with self._lock:
            return list(self._action_types)

    # ============================================================
    # 图查询:给定一个实体,返回所有关联实体
    # ============================================================
    def get_neighbors(
        self, entity_type: str, entity_id: str, max_per_link: int = 10
    ) -> dict:
        """图查询:从某个实体出发,获取所有邻居实体。

        Args:
            entity_type: 实体类型(对应 ontology.yaml 中的 object_types key,如 product)
            entity_id: 实体主键值
            max_per_link: 每条关系最多返回多少个邻居(防止图爆炸)

        Returns:
            {
                "entity": {"type": ..., "id": ..., "properties": {...}},
                "neighbors": [
                    {
                        "link_type": "product_has_inventory",
                        "link_display_name": "产品-库存",
                        "target_type": "inventory",
                        "items": [{"id": ..., "properties": {...}}, ...],
                    },
                    ...
                ],
            }
        """
        result = {
            "entity": {
                "type": entity_type,
                "id": entity_id,
                "properties": self._fetch_entity_properties(entity_type, entity_id),
            },
            "neighbors": [],
        }

        if not result["entity"]["properties"]:
            # 实体本身不存在,直接返回空邻居
            return result

        outgoing_links = self.get_links_from(entity_type)
        incoming_links = self.get_links_to(entity_type)

        for link in outgoing_links:
            items = self._resolve_link(link, entity_type, entity_id, direction="outgoing", max_items=max_per_link)
            if items:
                result["neighbors"].append({
                    "link_type": link.get("name"),
                    "link_display_name": link.get("display_name", link.get("name")),
                    "target_type": link.get("target"),
                    "direction": "outgoing",
                    "items": items,
                })

        for link in incoming_links:
            # 入边:当前实体是 target,需要从 source 反查
            items = self._resolve_link(link, entity_type, entity_id, direction="incoming", max_items=max_per_link)
            if items:
                result["neighbors"].append({
                    "link_type": link.get("name"),
                    "link_display_name": link.get("display_name", link.get("name")),
                    "target_type": link.get("source"),  # 入边的"对方"是 source
                    "direction": "incoming",
                    "items": items,
                })

        return result

    def _fetch_entity_properties(self, entity_type: str, entity_id: str) -> Optional[dict]:
        """从对应表中拉取实体的属性"""
        schema = self.get_object_type(entity_type)
        if not schema:
            return None
        table = schema.get("table")
        pk = schema.get("primary_key")
        if not table or not pk:
            return None
        try:
            from models.database import database
            conn = database._get_conn()
            cursor = conn.execute(
                f"SELECT * FROM {table} WHERE {pk} = ? LIMIT 1",
                (entity_id,),
            )
            row = cursor.fetchone()
            if not row:
                return None
            col_names = [d[0] for d in cursor.description]
            return dict(zip(col_names, row))
        except sqlite3.Error as e:
            # Q2: 数据库操作错误
            logger.warning(f"[Ontology] DB error fetching entity {entity_type}/{entity_id}: {e}")
            return None
        except (KeyError, TypeError) as e:
            # Q2: 结果结构异常(cursor.description 缺失等)
            logger.warning(f"[Ontology] Data error fetching entity {entity_type}/{entity_id}: {e}")
            return None
        except Exception as e:
            # Q2: 其他未预期异常兜底
            logger.warning(f"[Ontology] Failed to fetch entity {entity_type}/{entity_id}: {e}")
            return None

    def _resolve_link(
        self, link: dict, from_type: str, from_id: str,
        direction: str, max_items: int,
    ) -> list[dict]:
        """解析一条 link,返回关联实体列表。

        根据 kind 选择执行路径:
            foreign_key — 按 join 字段直接 SQL 查询
            dynamic     — 查 entity_relations 表
            derived     — 按 join 字段多表 JOIN 查询(简化处理)
        """
        kind = link.get("kind", "foreign_key")
        link_name = link.get("name", "")

        if direction == "outgoing":
            target_type = link.get("target")
            target_schema = self.get_object_type(target_type) or {}
            target_table = target_schema.get("table")
            target_pk = target_schema.get("primary_key")
            source_type = from_type
            source_id = from_id
        else:
            # incoming:对方是 source,自己是 target
            target_type = link.get("source")
            target_schema = self.get_object_type(target_type) or {}
            target_table = target_schema.get("table")
            target_pk = target_schema.get("primary_key")
            source_type = link.get("target")  # 当前实体是 link.target
            source_id = from_id

        if not target_table or not target_pk:
            return []

        try:
            if kind == "dynamic":
                return self._query_dynamic_relations(
                    source_type, source_id, target_type, target_table, target_pk,
                    link_name, direction, max_items,
                )
            else:
                # foreign_key / derived 都尝试按 join 字段查询
                return self._query_foreign_key_relations(
                    link, from_type, from_id, target_table, target_pk,
                    direction, max_items,
                )
        except (KeyError, ValueError, TypeError) as e:
            # Q2: link 配置结构异常或 join 表达式解析失败
            logger.warning(f"[Ontology] Link config error for {link_name} ({direction}): {e}")
            return []
        except sqlite3.Error as e:
            # Q2: 数据库操作错误
            logger.warning(f"[Ontology] DB error resolving link {link_name} ({direction}): {e}")
            return []
        except Exception as e:
            # Q2: 其他未预期异常兜底
            logger.warning(f"[Ontology] Failed to resolve link {link_name} ({direction}): {e}")
            return []

    def _query_foreign_key_relations(
        self, link: dict, from_type: str, from_id: str,
        target_table: str, target_pk: str, direction: str, max_items: int,
    ) -> list[dict]:
        """按 ontology.yaml 中声明的 join 条件查询关联实体"""
        join = link.get("join", "")
        if not join:
            return []

        # 解析 join 表达式,格式如 "product.product_id = inventory.product_id"
        # 或 "orders.customer_id = customer_sessions.customer_email OR ..."
        try:
            from models.database import database
            conn = database._get_conn()

            if direction == "outgoing":
                # 当前实体是 source,把 source.<pk> 替换为 from_id
                source_schema = self.get_object_type(from_type) or {}
                source_table = source_schema.get("table", from_type)
                source_pk = source_schema.get("primary_key", "id")
                where = join.replace(f"{source_table}.{source_pk}", "?").replace(f"{from_type}.{source_pk}", "?")
                params: list = [from_id]
            else:
                # 当前实体是 target,把 target.<pk> 替换为 from_id
                target_schema = link.get("target") or {}
                # incoming 时 from_type 就是 target
                cur_schema = self.get_object_type(from_type) or {}
                cur_table = cur_schema.get("table", from_type)
                cur_pk = cur_schema.get("primary_key", "id")
                where = join.replace(f"{cur_table}.{cur_pk}", "?").replace(f"{from_type}.{cur_pk}", "?")
                params = [from_id]

            # 处理 OR 子句:只取第一个等值条件,避免 SQL 注入风险
            if " OR " in where:
                where = where.split(" OR ")[0].strip()

            # 处理 "via ..." 前缀(derived 关系)
            if where.lower().startswith("via "):
                # derived 关系查询较复杂,简化处理:返回空,提示需要专门的派生查询逻辑
                logger.debug(f"[Ontology] derived link {link.get('name')} requires specialized query, skip")
                return []

            sql = f"SELECT * FROM {target_table} WHERE {where} LIMIT ?"
            params.append(max_items)
            cursor = conn.execute(sql, params)
            rows = cursor.fetchall()
            col_names = [d[0] for d in cursor.description]
            return [dict(zip(col_names, row)) for row in rows]
        except sqlite3.Error as e:
            # Q2: SQL 执行错误
            logger.warning(f"[Ontology] DB error in foreign_key query for {link.get('name')}: {e}")
            return []
        except (ValueError, KeyError) as e:
            # Q2: join 表达式解析或参数异常
            logger.warning(f"[Ontology] Parse error in foreign_key query for {link.get('name')}: {e}")
            return []
        except Exception as e:
            # Q2: 其他未预期异常兜底
            logger.warning(f"[Ontology] foreign_key query failed for {link.get('name')}: {e}")
            return []

    def _query_dynamic_relations(
        self, source_type: str, source_id: str,
        target_type: str, target_table: str, target_pk: str,
        link_name: str, direction: str, max_items: int,
    ) -> list[dict]:
        """查 entity_relations 表获取动态关系,再 join 到目标表获取属性"""
        try:
            from models.database import database
            conn = database._get_conn()

            if direction == "outgoing":
                cursor = conn.execute(
                    """SELECT target_id FROM entity_relations
                       WHERE source_type = ? AND source_id = ? AND target_type = ? AND link_type = ?
                       ORDER BY confidence DESC, created_at DESC LIMIT ?""",
                    (source_type, source_id, target_type, link_name, max_items),
                )
            else:
                # incoming:当前实体是 target,反查 source
                cursor = conn.execute(
                    """SELECT source_id FROM entity_relations
                       WHERE target_type = ? AND target_id = ? AND source_type = ? AND link_type = ?
                       ORDER BY confidence DESC, created_at DESC LIMIT ?""",
                    (source_type, source_id, target_type, link_name, max_items),
                )

            target_ids = [r[0] for r in cursor.fetchall()]
            if not target_ids:
                return []

            # 批量查询目标实体属性
            placeholders = ",".join(["?"] * len(target_ids))
            cursor = conn.execute(
                f"SELECT * FROM {target_table} WHERE {target_pk} IN ({placeholders})",
                target_ids,
            )
            rows = cursor.fetchall()
            col_names = [d[0] for d in cursor.description]
            return [dict(zip(col_names, row)) for row in rows]
        except sqlite3.Error as e:
            # Q2: SQL 执行错误
            logger.warning(f"[Ontology] DB error in dynamic query for {link_name}: {e}")
            return []
        except (KeyError, TypeError) as e:
            # Q2: 结果结构异常
            logger.warning(f"[Ontology] Data error in dynamic query for {link_name}: {e}")
            return []
        except Exception as e:
            # Q2: 其他未预期异常兜底
            logger.warning(f"[Ontology] dynamic query failed for {link_name}: {e}")
            return []

    # ============================================================
    # 动态关系写入
    # ============================================================
    def add_relation(
        self, source_type: str, source_id: str,
        target_type: str, target_id: str,
        link_type: str, confidence: float = 1.0,
        source: str = "inferred", metadata: Optional[dict] = None,
    ) -> bool:
        """写入一条动态关系到 entity_relations 表(用于 kind=dynamic 的关系)。

        Args:
            source: 关系来源(manual/inferred/imported)
            metadata: 关系附带的元数据(如推断依据、操作人)
        """
        try:
            from models.database import database
            conn = database._get_conn()

            # 幂等检查:同一条关系不重复写入
            existing = conn.execute(
                """SELECT id FROM entity_relations
                   WHERE source_type = ? AND source_id = ? AND target_type = ? AND target_id = ? AND link_type = ?""",
                (source_type, source_id, target_type, target_id, link_type),
            ).fetchone()
            if existing:
                # 已存在则更新 confidence 和 metadata
                conn.execute(
                    """UPDATE entity_relations
                       SET confidence = ?, source = ?, metadata_json = ?
                       WHERE id = ?""",
                    (confidence, source, json.dumps(metadata or {}), existing[0]),
                )
                conn.commit()
                return True

            conn.execute(
                """INSERT INTO entity_relations
                   (source_type, source_id, target_type, target_id, link_type, confidence, source, metadata_json, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (source_type, source_id, target_type, target_id, link_type,
                 confidence, source, json.dumps(metadata or {}), time.time()),
            )
            conn.commit()
            logger.debug(
                f"[Ontology] Added relation: {source_type}/{source_id} -[{link_type}]-> {target_type}/{target_id}"
            )
            return True
        except sqlite3.IntegrityError as e:
            # Q2: 关系已存在(UNIQUE 约束冲突)
            logger.warning(f"[Ontology] Relation already exists (integrity): {e}")
            return False
        except sqlite3.Error as e:
            # Q2: 数据库操作错误
            logger.warning(f"[Ontology] DB error adding relation: {e}")
            return False
        except Exception as e:
            # Q2: 其他未预期异常兜底
            logger.warning(f"[Ontology] Failed to add relation: {e}")
            return False

    def remove_relation(
        self, source_type: str, source_id: str,
        target_type: str, target_id: str, link_type: str,
    ) -> bool:
        """删除一条动态关系"""
        try:
            from models.database import database
            conn = database._get_conn()
            conn.execute(
                """DELETE FROM entity_relations
                   WHERE source_type = ? AND source_id = ? AND target_type = ? AND target_id = ? AND link_type = ?""",
                (source_type, source_id, target_type, target_id, link_type),
            )
            conn.commit()
            return True
        except sqlite3.Error as e:
            # Q2: 数据库操作错误
            logger.warning(f"[Ontology] DB error removing relation: {e}")
            return False
        except Exception as e:
            # Q2: 其他未预期异常兜底
            logger.warning(f"[Ontology] Failed to remove relation: {e}")
            return False

    # ============================================================
    # 派生关系推断(示例:从采购记录推断产品-供应商关系)
    # ============================================================
    def infer_product_supplier_relations(self, limit: int = 100) -> int:
        """从 purchase_orders 表推断 product-supplier 关系,写入 entity_relations。

        派生逻辑:如果某产品近期由某供应商供货(purchase_orders 表中存在记录),
        则建立 product -[product_supplied_by]-> supplier 关系,置信度根据采购频次决定。
        """
        try:
            from models.database import database
            conn = database._get_conn()
            cursor = conn.execute(
                """SELECT product_id, supplier, COUNT(*) as cnt, MAX(created_at) as last_time
                   FROM purchase_orders
                   WHERE product_id IS NOT NULL AND supplier IS NOT NULL AND supplier != ''
                   GROUP BY product_id, supplier
                   LIMIT ?""",
                (limit,),
            )
            rows = cursor.fetchall()
            count = 0
            for product_id, supplier_name, cnt, last_time in rows:
                # 用 supplier_name 作为 supplier 的 ID(suppliers 表主键是 supplier_id,但 purchase_orders 用 name)
                # 在 entity_relations 中,target_id 用 supplier_name,查询时会再 join suppliers 表
                confidence = min(1.0, 0.5 + cnt * 0.1)
                ok = self.add_relation(
                    source_type="product", source_id=product_id,
                    target_type="supplier", target_id=supplier_name,
                    link_type="product_supplied_by",
                    confidence=confidence,
                    source="inferred",
                    metadata={
                        "reason": "derived from purchase_orders",
                        "purchase_count": cnt,
                        "last_purchase_at": last_time,
                    },
                )
                if ok:
                    count += 1
            logger.info(f"[Ontology] Inferred {count} product-supplier relations from purchase_orders")
            return count
        except sqlite3.Error as e:
            # Q2: 数据库操作错误
            logger.warning(f"[Ontology] DB error in infer_product_supplier_relations: {e}")
            return 0
        except (KeyError, TypeError) as e:
            # Q2: 数据结构异常(行字段缺失等)
            logger.warning(f"[Ontology] Data error in infer_product_supplier_relations: {e}")
            return 0
        except Exception as e:
            # Q2: 其他未预期异常兜底
            logger.warning(f"[Ontology] infer_product_supplier_relations failed: {e}")
            return 0

    def infer_product_ad_campaign_relations(self, limit: int = 100) -> int:
        """从 ad_groups 表推断 product-ad_campaign 关系(若 ad_groups 表中有 product 信息)。

        派生逻辑:扫描 ad_groups,如果其名称中包含某 product_id,则建立关系。
        简化版:目前直接扫描 products 表,把同 platform 的广告和产品关联。
        """
        try:
            from models.database import database
            conn = database._get_conn()
            # 简化版:按 platform 匹配产品和广告
            cursor = conn.execute(
                """SELECT p.product_id, c.campaign_id, c.platform
                   FROM products p
                   JOIN ad_campaigns c ON p.platform = c.platform
                   WHERE p.platform IS NOT NULL AND p.platform != ''
                   LIMIT ?""",
                (limit,),
            )
            rows = cursor.fetchall()
            count = 0
            for product_id, campaign_id, platform in rows:
                ok = self.add_relation(
                    source_type="product", source_id=product_id,
                    target_type="ad_campaign", target_id=campaign_id,
                    link_type="product_targeted_by_ad",
                    confidence=0.5,  # 弱关系,仅基于 platform 匹配
                    source="inferred",
                    metadata={"reason": "matched by platform", "platform": platform},
                )
                if ok:
                    count += 1
            logger.info(f"[Ontology] Inferred {count} product-ad_campaign relations by platform match")
            return count
        except sqlite3.Error as e:
            # Q2: 数据库操作错误
            logger.warning(f"[Ontology] DB error in infer_product_ad_campaign_relations: {e}")
            return 0
        except (KeyError, TypeError) as e:
            # Q2: 数据结构异常
            logger.warning(f"[Ontology] Data error in infer_product_ad_campaign_relations: {e}")
            return 0
        except Exception as e:
            # Q2: 其他未预期异常兜底
            logger.warning(f"[Ontology] infer_product_ad_campaign_relations failed: {e}")
            return 0

    # ============================================================
    # 给 Agent 用的可读图概览
    # ============================================================
    def graph_summary(self, entity_type: str, entity_id: str, max_per_link: int = 5) -> str:
        """生成给定实体的人类可读图概览,直接拼到 Agent prompt 中。

        示例输出:
            [实体图概览]
            实体: product / SKU-001 (名称: 无线蓝牙耳机, 平台: amazon, 售价: 49.99)
            邻居:
              - product_has_inventory → inventory (1 条): 库存量=120, 状态=ok
              - product_competes_with → competitor (3 条): 竞品A价格=45.99, 竞品B价格=48.50...
              - product_targeted_by_ad → ad_campaign (2 条): 广告"Summer Sale"预算=$500, 广告"Brand Awareness"预算=$200
        """
        try:
            data = self.get_neighbors(entity_type, entity_id, max_per_link=max_per_link)
            if not data["entity"]["properties"]:
                return f"[实体图概览] 未找到 {entity_type}/{entity_id} 对应的实体记录"

            props = data["entity"]["properties"]
            # 选取最重要的几个属性展示
            key_fields = ["name", "product_name", "customer_name", "title", "campaign_id",
                          "platform", "status", "price", "quantity", "budget", "rating"]
            prop_strs = []
            for k in key_fields:
                if k in props and props[k] is not None:
                    prop_strs.append(f"{k}={props[k]}")
            entity_header = f"实体: {entity_type} / {entity_id}"
            if prop_strs:
                entity_header += f" ({', '.join(prop_strs[:6])})"

            if not data["neighbors"]:
                return f"[实体图概览]\n{entity_header}\n邻居: (无关联实体)"

            lines = [f"[实体图概览]", entity_header, "邻居:"]
            for nb in data["neighbors"]:
                link_name = nb.get("link_display_name") or nb.get("link_type")
                target_type = nb.get("target_type")
                items = nb.get("items", [])
                direction = nb.get("direction", "outgoing")
                arrow = "→" if direction == "outgoing" else "←"
                count = len(items)
                # 取前 3 个 item 的关键字段预览
                previews = []
                for it in items[:3]:
                    preview_keys = ["name", "product_name", "title", "campaign_id",
                                    "supplier", "quantity", "status", "price", "budget", "competitor_name"]
                    pv = [f"{k}={it[k]}" for k in preview_keys if k in it and it[k] is not None]
                    if pv:
                        previews.append(", ".join(pv[:3]))
                preview_str = "; ".join(previews) if previews else "(无属性)"
                lines.append(
                    f"  - {link_name} {arrow} {target_type} ({count} 条): {preview_str}"
                )
            return "\n".join(lines)
        except Exception as e:
            logger.warning(f"[Ontology] graph_summary failed: {e}")
            return f"[实体图概览] 生成失败: {e}"

    # ============================================================
    # 统计与诊断
    # ============================================================
    def get_stats(self) -> dict:
        """返回本体统计信息,用于健康检查和前端展示"""
        stats = {
            "object_type_count": len(self._object_types),
            "link_type_count": len(self._link_types),
            "action_type_count": len(self._action_types),
            "dynamic_relation_count": 0,
            "link_breakdown": {},
        }
        # 按 kind 统计 link_types
        for link in self._link_types:
            kind = link.get("kind", "unknown")
            stats["link_breakdown"][kind] = stats["link_breakdown"].get(kind, 0) + 1
        # 统计 entity_relations 表记录数
        try:
            from models.database import database
            conn = database._get_conn()
            row = conn.execute("SELECT COUNT(*) FROM entity_relations").fetchone()
            stats["dynamic_relation_count"] = row[0] if row else 0
        except sqlite3.Error as e:
            # Q2: 数据库操作错误
            logger.warning(f"[Ontology] get_stats DB error: {e}")
        except Exception as e:
            # Q2: 其他未预期异常兜底
            logger.warning(f"[Ontology] get_stats dynamic count failed: {e}")
        return stats
