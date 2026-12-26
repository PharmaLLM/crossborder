"""v2.1.0 Agentic Landing Page 生成服务。

给 AI Agent 看的商品信息页,
通过 JSON-LD 结构化数据 + 自然语言打标,让 AI Agent 能精准理解商品卖点与适用场景,
从而在 AEO(AI Engine Optimization)中获得更好曝光。

输入:product_id(从 products 表读取商品信息 + 从 customer_messages 读取评论)
处理(4 个 LLM 子任务并发):
  1. 卖点提取(_extract_selling_points):从正面评论 + 商品描述中 LLM 提取
  2. 自然语言打标(_generate_natural_tags):LLM 生成 5-10 个短句标签
  3. FAQ 预测(_predict_faqs):LLM 预测 AI Agent 可能问的问题及答案
  4. 图片描述解构(_describe_images):若 LLM 不支持多模态,回退到基于 name/description 生成
输出:完整 Landing Page 记录(含 schema.org/Product JSON-LD + 自然语言字段)

异常策略:
- 任一 LLM 子任务失败,该字段返回 [],不阻塞整体生成
- 严格异常分层:ValueError/asyncio.TimeoutError/json.JSONDecodeError/sqlite3.Error 优先于 Exception
"""
import asyncio
import json
import sqlite3
import threading
import time
import uuid
from typing import Optional

from loguru import logger
from langchain_core.messages import SystemMessage, HumanMessage

from utils.llm_client import get_llm_no_stream
from services.memory_base import BaseMemoryStore


class AgenticLandingService(BaseMemoryStore):
    """Agentic Landing Page 生成服务:为商品生成 AI Agent 友好的结构化商品页。"""

    _table_name = "agentic_landing_pages"
    # 表已在 models/database.py 中创建,ensure_table 为 no-op
    TABLE_SQL = ""
    _lock = threading.Lock()

    # ============================================================
    # 主流程:生成 Landing Page
    # ============================================================
    @classmethod
    async def generate_landing(cls, product_id: str, target_audience: str = "",
                                tenant_id: str = "default") -> dict:
        """为指定商品生成 Agentic Landing Page。

        Args:
            product_id: 商品 ID(对应 products.product_id)
            target_audience: 目标受众描述(可选,LLM 会用此引导打标)
            tenant_id: 租户 ID

        Returns:
            完整 Landing Page 记录 dict
        """
        # 1. 读取 product
        product = cls._query_one(
            "SELECT * FROM products WHERE product_id = ?",
            (product_id,),
        )
        if not product:
            raise ValueError(f"product not found: {product_id}")

        # 2. 读取该商品相关评论(通过 orders 关联 customer_messages)
        comments = cls._query(
            """SELECT cm.content, cm.language, cm.session_id
               FROM customer_messages cm
               JOIN orders o ON o.customer_id = cm.session_id
               WHERE o.product_id = ? AND cm.role = 'customer'
               ORDER BY cm.created_at DESC LIMIT 20""",
            (product_id,),
        )

        # 3. 并发执行 4 个 LLM 子任务(任一失败返回默认值,不阻塞)
        try:
            selling_points, natural_tags, faqs, image_descriptions = await asyncio.gather(
                cls._safe_call(cls._extract_selling_points(product, comments), []),
                cls._safe_call(cls._generate_natural_tags(product, target_audience), []),
                cls._safe_call(cls._predict_faqs(product, target_audience), []),
                cls._safe_call(cls._describe_images(product), []),
            )
        except asyncio.TimeoutError:
            logger.warning(f"[AgenticLanding] LLM gather timeout for {product_id}")
            selling_points, natural_tags, faqs, image_descriptions = [], [], [], []

        # 4. 构建 JSON-LD
        jsonld = cls._build_jsonld(product, selling_points, image_descriptions)

        # 5. 计算版本号 + INSERT
        landing_id = f"LP-{uuid.uuid4().hex[:12]}"
        now = time.time()

        try:
            with cls.db_conn() as conn:
                # 查询当前最大版本号
                cursor = conn.execute(
                    "SELECT MAX(version) FROM agentic_landing_pages WHERE product_id = ?",
                    (product_id,),
                )
                row = cursor.fetchone()
                current_max = row[0] if row and row[0] is not None else 0
                new_version = current_max + 1

                conn.execute(
                    """INSERT INTO agentic_landing_pages
                       (landing_id, tenant_id, product_id, structured_jsonld,
                        natural_language_tags, image_descriptions, target_audience,
                        primary_selling_points, secondary_selling_points, usage_scenarios,
                        faqs, version, generated_by, generated_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        landing_id, tenant_id, product_id, json.dumps(jsonld, ensure_ascii=False),
                        json.dumps(natural_tags, ensure_ascii=False),
                        json.dumps(image_descriptions, ensure_ascii=False),
                        target_audience,
                        json.dumps(selling_points, ensure_ascii=False),
                        json.dumps([], ensure_ascii=False),  # secondary_selling_points
                        json.dumps([], ensure_ascii=False),  # usage_scenarios
                        json.dumps(faqs, ensure_ascii=False),
                        new_version, "llm", now, now,
                    ),
                )
                conn.commit()
        except sqlite3.Error as e:
            logger.error(f"[AgenticLanding] INSERT failed: {e}")
            raise

        logger.info(
            f"[AgenticLanding] generated landing_id={landing_id} "
            f"product_id={product_id} version={new_version}"
        )

        return {
            "landing_id": landing_id,
            "product_id": product_id,
            "structured_jsonld": jsonld,
            "natural_language_tags": natural_tags,
            "image_descriptions": image_descriptions,
            "target_audience": target_audience,
            "primary_selling_points": selling_points,
            "secondary_selling_points": [],
            "usage_scenarios": [],
            "faqs": faqs,
            "version": new_version,
            "generated_by": "llm",
            "generated_at": now,
            "updated_at": now,
        }

    # ============================================================
    # 查询
    # ============================================================
    @classmethod
    def get_landing(cls, product_id: str, version: int = 0,
                    tenant_id: str = "default") -> Optional[dict]:
        """获取商品的 Landing Page。

        Args:
            product_id: 商品 ID
            version: 版本号(0 表示最新)
            tenant_id: 租户 ID

        Returns:
            Landing Page dict(字段已 JSON 解码)或 None
        """
        if version == 0:
            row = cls._query_one(
                """SELECT * FROM agentic_landing_pages
                   WHERE tenant_id = ? AND product_id = ?
                   ORDER BY version DESC LIMIT 1""",
                (tenant_id, product_id),
            )
        else:
            row = cls._query_one(
                """SELECT * FROM agentic_landing_pages
                   WHERE tenant_id = ? AND product_id = ? AND version = ?""",
                (tenant_id, product_id, version),
            )
        return cls._decode_row(row) if row else None

    @classmethod
    def list_landings(cls, limit: int = 50, tenant_id: str = "default") -> list[dict]:
        """列出所有 Landing Page,按 generated_at 倒序。"""
        rows = cls._query(
            """SELECT * FROM agentic_landing_pages
               WHERE tenant_id = ?
               ORDER BY generated_at DESC LIMIT ?""",
            (tenant_id, limit),
        )
        return [cls._decode_row(r) for r in rows]

    @classmethod
    def delete_landing(cls, landing_id: str, tenant_id: str = "default") -> bool:
        """删除一条 Landing Page。"""
        try:
            with cls.db_conn() as conn:
                cursor = conn.execute(
                    "DELETE FROM agentic_landing_pages WHERE landing_id = ? AND tenant_id = ?",
                    (landing_id, tenant_id),
                )
                conn.commit()
                return cursor.rowcount > 0
        except sqlite3.Error as e:
            logger.warning(f"[AgenticLanding] delete failed: {e}")
            return False

    # ============================================================
    # LLM 子任务(并发执行)
    # ============================================================
    @classmethod
    async def _extract_selling_points(cls, product: dict, comments: list[dict]) -> list[str]:
        """LLM 提取核心卖点(从正面评论 + 商品描述)。"""
        comments_text = "\n".join(
            f"- {c.get('content', '')[:200]}"
            for c in comments[:10]
            if c.get("content")
        ) or "(暂无评论数据)"

        system_prompt = """你是跨境电商卖点提炼专家。
基于商品信息和真实买家评论,提取 5-8 个核心卖点,每个卖点一句话,聚焦用户痛点和差异化优势。
仅输出 JSON 数组,不要其他文字。示例:["5 分钟快速出杯","便携折叠设计","食品级不锈钢内胆"]"""

        human_prompt = f"""商品名称:{product.get('name', '')}
商品描述:品类={product.get('category', '')} 价格={product.get('price', '')} 评分={product.get('rating', '')}
买家评论:
{comments_text}

请提取核心卖点(JSON 数组):"""

        return await cls._invoke_llm_for_json(system_prompt, human_prompt, default=[])

    @classmethod
    async def _generate_natural_tags(cls, product: dict, target_audience: str = "") -> list[str]:
        """LLM 生成 5-10 个自然语言短句标签(供 AI Agent 检索)。"""
        audience_hint = f"\n目标受众:{target_audience}" if target_audience else ""

        system_prompt = """你是 AI Agent 友好的商品打标专家。
生成 5-10 个自然语言短句标签,每个标签 5-15 字,描述商品的适用场景、人群、卖点。
标签要像真人说话,不要广告腔。仅输出 JSON 数组。示例:["适合加州户外露营","办公室咖啡自由","露营装备清单"]"""

        human_prompt = f"""商品名称:{product.get('name', '')}
品类:{product.get('category', '')}
价格:{product.get('price', '')}{audience_hint}

请生成自然语言标签(JSON 数组):"""

        return await cls._invoke_llm_for_json(system_prompt, human_prompt, default=[])

    @classmethod
    async def _predict_faqs(cls, product: dict, target_audience: str = "") -> list[dict]:
        """LLM 预测 AI Agent 可能问的 5 个 FAQ 及答案。"""
        audience_hint = f"\n目标受众:{target_audience}" if target_audience else ""

        system_prompt = """你是 AI 搜索引擎 FAQ 预测专家。
预测 AI Agent(如 ChatGPT/Perplexity)在用户询问此类商品时可能提出的 5 个问题,并给出该商品的精准答案。
仅输出 JSON 数组,每项为 {{"question": "...", "answer": "..."}},answer 控制在 50 字以内。"""

        human_prompt = f"""商品名称:{product.get('name', '')}
品类:{product.get('category', '')}
价格:{product.get('price', '')}
评分:{product.get('rating', '')}{audience_hint}

请预测 5 个 FAQ(JSON 数组):"""

        return await cls._invoke_llm_for_json(system_prompt, human_prompt, default=[])

    @classmethod
    async def _describe_images(cls, product: dict) -> list[dict]:
        """图片描述解构。

        若 LLM 支持多模态可传入图片 URL,本实现采用降级策略:
        基于商品 name/category 生成占位描述,保证流程不阻塞。
        未来接入多模态时,可在此方法扩展真实图片分析。
        """
        name = product.get("name", "")
        category = product.get("category", "")

        # 降级:基于商品信息生成 1-2 条占位图片描述
        return [
            {
                "url": "",
                "desc": f"{name} 主图:展示{category}类商品的整体外观与包装",
                "objects": [name] if name else [],
            }
        ]

    # ============================================================
    # JSON-LD 构建(schema.org/Product)
    # ============================================================
    @classmethod
    def _build_jsonld(cls, product: dict, selling_points: list[str],
                      image_descriptions: list[dict]) -> dict:
        """构建 schema.org/Product JSON-LD。"""
        # 模拟 aggregateRating(若无评论数则省略)
        rating = product.get("rating")
        reviews_count = product.get("reviews_count")

        jsonld = {
            "@context": "https://schema.org/",
            "@type": "Product",
            "name": product.get("name", ""),
            "category": product.get("category", ""),
            "description": " | ".join(selling_points[:5]) if selling_points else product.get("name", ""),
        }
        if product.get("brand"):
            jsonld["brand"] = {"@type": "Brand", "name": product["brand"]}
        price = product.get("price")
        if price is not None and product.get("currency"):
            offer = {"@type": "Offer", "price": str(price), "priceCurrency": product["currency"]}
            if product.get("stock") is not None:
                offer["availability"] = "https://schema.org/InStock" if product["stock"] > 0 else "https://schema.org/OutOfStock"
            jsonld["offers"] = offer

        # aggregateRating(评分信息)
        if rating is not None and reviews_count:
            try:
                jsonld["aggregateRating"] = {
                    "@type": "AggregateRating",
                    "ratingValue": str(rating),
                    "reviewCount": str(reviews_count),
                }
            except (TypeError, ValueError):
                pass

        # 图片描述(若有)
        if image_descriptions:
            jsonld["image"] = [img.get("url", "") for img in image_descriptions if img.get("url")]

        # 附加卖点作为 additionalProperty(供 AI Agent 检索)
        if selling_points:
            jsonld["additionalProperty"] = [
                {
                    "@type": "PropertyValue",
                    "name": "selling_point",
                    "value": sp,
                }
                for sp in selling_points
            ]

        return jsonld

    # ============================================================
    # 辅助方法
    # ============================================================
    @classmethod
    async def _invoke_llm_for_json(cls, system_prompt: str, human_prompt: str,
                                    default: list) -> list:
        """调用 LLM 并解析 JSON 数组,失败返回 default。"""
        try:
            llm = get_llm_no_stream()
            response = await llm.ainvoke([
                SystemMessage(content=system_prompt),
                HumanMessage(content=human_prompt),
            ])
            content = response.content if hasattr(response, "content") else str(response)

            # 容错:LLM 可能包裹 ```json ... ``` 标记
            content = content.strip()
            if content.startswith("```"):
                # 去掉首尾 ``` 标记
                lines = content.split("\n")
                if lines[0].startswith("```"):
                    lines = lines[1:]
                if lines and lines[-1].startswith("```"):
                    lines = lines[:-1]
                content = "\n".join(lines).strip()

            result = json.loads(content)
            if isinstance(result, list):
                return result
            logger.warning(f"[AgenticLanding] LLM returned non-list JSON: {type(result)}")
            return default
        except json.JSONDecodeError as e:
            logger.warning(f"[AgenticLanding] LLM JSON parse failed: {e}")
            return default
        except asyncio.TimeoutError:
            logger.warning("[AgenticLanding] LLM invoke timeout")
            return default
        except Exception as e:
            logger.warning(f"[AgenticLanding] LLM invoke failed: {e}")
            return default

    @classmethod
    async def _safe_call(cls, coroutine, default):
        """包装协程,失败时返回 default,不阻塞整体 gather。"""
        try:
            return await coroutine
        except Exception as e:
            logger.warning(f"[AgenticLanding] sub-task failed: {e}")
            return default

    @classmethod
    def _decode_row(cls, row: dict) -> dict:
        """把 DB 行的 JSON 字段解码为 Python 对象。"""
        if not row:
            return {}
        result = dict(row)
        # 解码 JSON 字段
        for field in ("natural_language_tags", "image_descriptions",
                      "primary_selling_points", "secondary_selling_points",
                      "usage_scenarios", "faqs"):
            value = result.get(field)
            if isinstance(value, str):
                try:
                    result[field] = json.loads(value)
                except json.JSONDecodeError:
                    result[field] = []
            elif value is None:
                result[field] = []
        # structured_jsonld 保留为字符串(前端可 JSON.parse)
        return result


agentic_landing_service = AgenticLandingService()
