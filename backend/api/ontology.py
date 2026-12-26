"""N2: Palantir Ontology API

提供本体查询、图遍历、关系管理、推断触发的 HTTP 接口。
供前端实体关系图可视化和管理员使用。
"""
from fastapi import APIRouter, Query
from loguru import logger

from services.ontology import get_ontology
from services.agentic_landing import agentic_landing_service

router = APIRouter()


@router.get("/api/ontology/schema")
async def get_schema(entity_type: str = Query(default="", description="指定则返回该实体类型详情;空则返回全部类型概要")):
    """获取本体 schema(所有 Object Types / Link Types / Action Types 的声明)"""
    try:
        onto = get_ontology()
        if entity_type:
            schema = onto.get_object_type(entity_type)
            if not schema:
                return {"success": False, "error": f"unknown entity_type: {entity_type}"}
            return {
                "success": True,
                "data": {
                    "object_type": schema,
                    "outgoing_links": [
                        {"name": l.get("name"), "target": l.get("target"),
                         "display_name": l.get("display_name"), "kind": l.get("kind"),
                         "cardinality": l.get("cardinality"), "description": l.get("description", "")}
                        for l in onto.get_links_from(entity_type)
                    ],
                    "incoming_links": [
                        {"name": l.get("name"), "source": l.get("source"),
                         "display_name": l.get("display_name"), "kind": l.get("kind"),
                         "cardinality": l.get("cardinality"), "description": l.get("description", "")}
                        for l in onto.get_links_to(entity_type)
                    ],
                },
            }
        else:
            all_types = onto.get_object_types()
            summary = {
                name: {
                    "display_name": s.get("display_name", name),
                    "table": s.get("table"),
                    "primary_key": s.get("primary_key"),
                    "description": s.get("description", ""),
                }
                for name, s in all_types.items()
            }
            link_summary = [
                {"name": l.get("name"), "display_name": l.get("display_name"),
                 "source": l.get("source"), "target": l.get("target"),
                 "kind": l.get("kind"), "cardinality": l.get("cardinality")}
                for l in onto.get_link_types()
            ]
            return {
                "success": True,
                "data": {
                    "object_types": summary,
                    "link_types": link_summary,
                    "action_types": onto.get_action_types(),
                    "stats": onto.get_stats(),
                },
            }
    except Exception as e:
        logger.error(f"[Ontology API] /schema failed: {e}")
        return {"success": False, "error": str(e)}


@router.get("/api/ontology/graph")
async def get_graph(
    entity_type: str = Query(..., description="实体类型,如 product/order/customer"),
    entity_id: str = Query(..., description="实体主键值"),
    max_per_link: int = Query(default=10, ge=1, le=50, description="每条关系最多返回的邻居数"),
):
    """图查询:从指定实体出发,返回所有关联实体(供前端实体关系图可视化)"""
    try:
        onto = get_ontology()
        data = onto.get_neighbors(entity_type, entity_id, max_per_link=max_per_link)
        return {
            "success": True,
            "data": data,
            "summary": onto.graph_summary(entity_type, entity_id, max_per_link=max_per_link),
        }
    except Exception as e:
        logger.error(f"[Ontology API] /graph failed: {e}")
        return {"success": False, "error": str(e)}


@router.post("/api/ontology/relations")
async def add_relation(
    source_type: str,
    source_id: str,
    target_type: str,
    target_id: str,
    link_type: str,
    confidence: float = 1.0,
    source: str = "manual",
    reason: str = "",
):
    """手动添加一条动态关系(管理员/前端可视化用)"""
    try:
        onto = get_ontology()
        metadata = {"reason": reason} if reason else None
        ok = onto.add_relation(
            source_type=source_type, source_id=source_id,
            target_type=target_type, target_id=target_id,
            link_type=link_type, confidence=confidence,
            source=source, metadata=metadata,
        )
        return {"success": ok}
    except Exception as e:
        logger.error(f"[Ontology API] POST /relations failed: {e}")
        return {"success": False, "error": str(e)}


@router.delete("/api/ontology/relations")
async def remove_relation(
    source_type: str,
    source_id: str,
    target_type: str,
    target_id: str,
    link_type: str,
):
    """删除一条动态关系"""
    try:
        onto = get_ontology()
        ok = onto.remove_relation(
            source_type=source_type, source_id=source_id,
            target_type=target_type, target_id=target_id,
            link_type=link_type,
        )
        return {"success": ok}
    except Exception as e:
        logger.error(f"[Ontology API] DELETE /relations failed: {e}")
        return {"success": False, "error": str(e)}


@router.post("/api/ontology/infer")
async def infer_relations(relation_kind: str = "all"):
    """触发本体关系推断(从已有业务数据派生动态关系)"""
    try:
        onto = get_ontology()
        result = {"product_supplier": 0, "product_ad_campaign": 0}
        if relation_kind in ("all", "product_supplier"):
            result["product_supplier"] = onto.infer_product_supplier_relations()
        if relation_kind in ("all", "product_ad_campaign"):
            result["product_ad_campaign"] = onto.infer_product_ad_campaign_relations()
        return {
            "success": True,
            "data": {
                "relation_kind": relation_kind,
                "inferred_counts": result,
                "total_new_relations": sum(result.values()),
            },
        }
    except Exception as e:
        logger.error(f"[Ontology API] /infer failed: {e}")
        return {"success": False, "error": str(e)}


@router.get("/api/ontology/stats")
async def get_stats():
    """获取本体统计信息(实体类型数、关系数、动态关系总数等)"""
    try:
        onto = get_ontology()
        return {"success": True, "data": onto.get_stats()}
    except Exception as e:
        logger.error(f"[Ontology API] /stats failed: {e}")
        return {"success": False, "error": str(e)}


@router.post("/api/ontology/reload")
async def reload_ontology():
    """重新加载 ontology.yaml(配置更新后调用)"""
    try:
        onto = get_ontology()
        ok = onto.reload()
        return {"success": ok, "stats": onto.get_stats() if ok else None}
    except Exception as e:
        logger.error(f"[Ontology API] /reload failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================
# v2.1.0 新增:Agentic Landing Page 端点
# 注意:静态路径(landing-pages / landing-page/generate)必须在动态路径
# (landing-page/{product_id})之前声明,否则会被 FastAPI 当作 product_id 匹配。
# ============================================================

@router.get("/api/ontology/landing-pages")
async def list_landings(limit: int = Query(50, ge=1, le=200)):
    """列出所有 Landing Page(按生成时间倒序)"""
    try:
        items = agentic_landing_service.list_landings(limit)
        return {"success": True, "data": items, "count": len(items)}
    except Exception as e:
        logger.error(f"[Ontology API] list_landings failed: {e}")
        return {"success": False, "error": str(e), "data": []}


@router.post("/api/ontology/landing-page/generate")
async def generate_landing(
    product_id: str = Query(..., description="商品 ID"),
    target_audience: str = Query("", description="目标受众描述(可选)"),
):
    """生成商品的 Agentic Landing Page(JSON-LD + 自然语言打标 + FAQ)"""
    try:
        result = await agentic_landing_service.generate_landing(product_id, target_audience)
        return {"success": True, "data": result}
    except ValueError as e:
        logger.warning(f"[Ontology API] generate_landing invalid: {e}")
        return {"success": False, "error": f"invalid input: {e}"}
    except Exception as e:
        logger.error(f"[Ontology API] generate_landing failed: {e}")
        return {"success": False, "error": str(e)}


@router.get("/api/ontology/landing-page/{product_id}")
async def get_landing(
    product_id: str,
    version: int = Query(0, ge=0, description="版本号(0 表示最新)"),
):
    """获取商品的 Landing Page(version=0 返回最新版本)"""
    try:
        item = agentic_landing_service.get_landing(product_id, version)
        if not item:
            return {"success": False, "error": "not found", "data": None}
        return {"success": True, "data": item}
    except Exception as e:
        logger.error(f"[Ontology API] get_landing failed: {e}")
        return {"success": False, "error": str(e)}


@router.delete("/api/ontology/landing-page/{landing_id}")
async def delete_landing(landing_id: str):
    """删除一条 Landing Page"""
    try:
        ok = agentic_landing_service.delete_landing(landing_id)
        return {"success": ok}
    except Exception as e:
        logger.error(f"[Ontology API] delete_landing failed: {e}")
        return {"success": False, "error": str(e)}