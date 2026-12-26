import json
from datetime import datetime

from fastapi import APIRouter, Query, HTTPException, Body
from loguru import logger

from models.database import database
from services.platform.base import PlatformConfig, PlatformUnavailableError
from services.platform.registry import platform_registry

router = APIRouter()


async def _read_verified(adapter, capability: str, call):
    """An unavailable connector is an expected data state, not a client error."""
    health = await adapter.health_check()
    supported = adapter.capabilities().get(capability, {}).get("implemented", False)
    if not health.get("connected") or not supported:
        return {"success": False, "unavailable": True, "data": [], "reason": "平台未连接、权限未验证或该读取能力尚未接入", "capability": capability}
    try:
        return {"success": True, "data": await call()}
    except PlatformUnavailableError as exc:
        return {"success": False, "unavailable": True, "data": [], "reason": str(exc), "capability": capability}


@router.get(
    "/api/platforms",
    tags=["platforms"],
    summary="获取可用平台列表及连接状态",
    description="返回所有已注册的电商平台及其连接状态。",
)
async def list_platforms():
    platforms = []
    for name in platform_registry.list_platforms():
        adapter = platform_registry.get(name)
        health = await adapter.health_check()
        platforms.append({
            "platform": name,
            "connected": health.get("connected", False),
            "status": health.get("status", "unknown"),
            "capabilities": adapter.capabilities(),
            "data_source": "platform_api",
        })
    return {"success": True, "data": platforms}


@router.post(
    "/api/platforms/{platform}/connect",
    tags=["platforms"],
    summary="发起平台 OAuth 连接",
    description="生成指定平台的 OAuth 授权 URL，引导用户完成授权流程。",
)
async def connect_platform(platform: str, redirect_uri: str = Query(default="", description="OAuth 回调地址")):
    adapter = platform_registry.get(platform)
    if adapter is None:
        raise HTTPException(status_code=404, detail=f"Platform '{platform}' not found")
    auth_url = await adapter.get_auth_url(redirect_uri=redirect_uri)
    if not auth_url:
        raise HTTPException(status_code=501, detail=f"OAuth for platform '{platform}' is not yet implemented")
    return {"success": True, "data": {"auth_url": auth_url, "platform": platform}}


@router.get(
    "/api/platforms/{platform}/status",
    tags=["platforms"],
    summary="检查平台连接健康状态",
    description="检测指定平台的 API 连接状态和凭证有效性。",
)
async def platform_status(platform: str):
    adapter = platform_registry.get(platform)
    if adapter is None:
        raise HTTPException(status_code=404, detail=f"Platform '{platform}' not found")
    health = await adapter.health_check()
    row = database._get_conn().execute("SELECT last_sync FROM platform_credentials WHERE platform = ?", (platform,)).fetchone()
    health.update({"capabilities": adapter.capabilities(), "data_source": "platform_api", "last_sync": row[0] if row else None})
    return {"success": True, "data": health}


@router.post(
    "/api/platforms/{platform}/sync",
    tags=["platforms"],
    summary="触发平台数据同步",
    description="从指定平台拉取最新数据（订单、产品、库存等）并写入本地数据库。",
)
async def sync_platform(platform: str):
    adapter = platform_registry.get(platform)
    if adapter is None:
        raise HTTPException(status_code=404, detail=f"Platform '{platform}' not found")
    health = await adapter.health_check()
    if not health.get("connected"):
        raise HTTPException(409, "平台未连接或连接验证失败，请先检查凭证")
    from services.data_pipeline import data_pipeline
    results = []
    for kind in ("orders", "products", "inventory"):
        job_id = data_pipeline.create_job(
            f"{platform} {kind} 手动同步", f"sync_{kind}", "platform_api", {"platform": platform, "limit": 50}
        )
        results.append({"kind": kind, **await data_pipeline.run_job(job_id)})
    complete = all(item["status"] == "completed" and item["items_failed"] == 0 for item in results)
    if complete:
        conn = database._get_conn()
        conn.execute(
            "INSERT INTO platform_credentials(platform,last_sync) VALUES (?,?) "
            "ON CONFLICT(platform) DO UPDATE SET last_sync = excluded.last_sync",
            (platform, datetime.utcnow().isoformat()),
        )
        conn.commit()
    return {"success": complete, "data": {"platform": platform, "synced": complete, "jobs": results,
            "scope": "最多读取每类 50 条，请在数据采集页配置完整同步"},
            "error": None if complete else "部分数据未同步成功，请在数据采集页查看失败记录"}


@router.get(
    "/api/platforms/{platform}/orders",
    tags=["platforms"],
    summary="获取平台订单",
    description="从指定平台获取订单数据，支持日期范围和状态筛选。",
)
async def get_platform_orders(
    platform: str,
    start_date: str = Query(default=None, description="开始日期 (YYYY-MM-DD)"),
    end_date: str = Query(default=None, description="结束日期 (YYYY-MM-DD)"),
    status: str = Query(default=None, description="订单状态筛选"),
    limit: int = Query(default=50, ge=1, le=200, description="返回条数上限"),
):
    adapter = platform_registry.get(platform)
    if adapter is None:
        raise HTTPException(status_code=404, detail=f"Platform '{platform}' not found")
    return await _read_verified(adapter, "get_orders", lambda: adapter.get_orders(start_date=start_date, end_date=end_date, status=status, limit=limit))


@router.get(
    "/api/platforms/{platform}/products",
    tags=["platforms"],
    summary="获取平台产品",
    description="从指定平台获取产品列表数据。",
)
async def get_platform_products(
    platform: str,
    limit: int = Query(default=50, ge=1, le=200, description="返回条数上限"),
):
    adapter = platform_registry.get(platform)
    if adapter is None:
        raise HTTPException(status_code=404, detail=f"Platform '{platform}' not found")
    return await _read_verified(adapter, "get_products", lambda: adapter.get_products(limit=limit))


@router.get(
    "/api/platforms/{platform}/inventory",
    tags=["platforms"],
    summary="获取平台库存",
    description="从指定平台获取库存数据，支持按 SKU 筛选。",
)
async def get_platform_inventory(
    platform: str,
    skus: str = Query(default=None, description="SKU 列表，逗号分隔"),
):
    adapter = platform_registry.get(platform)
    if adapter is None:
        raise HTTPException(status_code=404, detail=f"Platform '{platform}' not found")
    sku_list = skus.split(",") if skus else None
    return await _read_verified(adapter, "get_inventory", lambda: adapter.get_inventory(skus=sku_list))


@router.get(
    "/api/platforms/{platform}/reviews",
    tags=["platforms"],
    summary="获取平台评论",
    description="从指定平台获取产品评论数据，支持按产品 ID 筛选。",
)
async def get_platform_reviews(
    platform: str,
    product_id: str = Query(default=None, description="产品 ID"),
    limit: int = Query(default=50, ge=1, le=200, description="返回条数上限"),
):
    adapter = platform_registry.get(platform)
    if adapter is None:
        raise HTTPException(status_code=404, detail=f"Platform '{platform}' not found")
    return await _read_verified(adapter, "get_reviews", lambda: adapter.get_reviews(product_id=product_id, limit=limit))


@router.post(
    "/api/platforms/{platform}/test",
    tags=["platforms"],
    summary="测试平台连接",
    description="测试指定平台的 API 凭证是否有效。",
)
async def test_platform_connection(platform: str):
    adapter = platform_registry.get(platform)
    if adapter is None:
        raise HTTPException(status_code=404, detail=f"Platform '{platform}' not found")
    if hasattr(adapter, "check_connection"):
        result = await adapter.check_connection()
        return {"success": True, "data": result}
    health = await adapter.health_check()
    return {"success": True, "data": health}


@router.post(
    "/api/platforms/{platform}/credentials",
    tags=["platforms"],
    summary="保存平台凭证",
    description="保存指定平台的 API 凭证到数据库，并更新运行时适配器配置。",
)
async def save_platform_credentials(
    platform: str,
    credentials: dict = Body(..., description="平台凭证，如 partner_id, partner_key, shop_id 等"),
):
    adapter = platform_registry.get(platform)
    if adapter is None:
        raise HTTPException(status_code=404, detail=f"Platform '{platform}' not found")

    conn = database._get_conn()
    now = datetime.utcnow().isoformat()
    access_token = credentials.get("access_token", "")
    refresh_token = credentials.get("refresh_token", "")
    token_expires_at = credentials.get("token_expires_at", "")

    conn.execute(
        """INSERT INTO platform_credentials (platform, credentials, access_token, refresh_token, token_expires_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT(platform) DO UPDATE SET
               credentials = excluded.credentials,
               access_token = excluded.access_token,
               refresh_token = excluded.refresh_token,
               token_expires_at = excluded.token_expires_at,
               updated_at = excluded.updated_at""",
        (platform, json.dumps(credentials), access_token, refresh_token, token_expires_at, now)
    )
    conn.commit()

    new_config = PlatformConfig(
        platform=platform,
        app_key=str(credentials.get("partner_id", credentials.get("app_key", adapter.config.app_key))),
        app_secret=credentials.get("partner_key", credentials.get("app_secret", adapter.config.app_secret)),
        access_token=access_token or adapter.config.access_token,
        refresh_token=refresh_token or adapter.config.refresh_token,
        shop_id=str(credentials.get("shop_id", adapter.config.shop_id)),
        region=credentials.get("region", adapter.config.region),
    )
    adapter.config = new_config
    if hasattr(adapter, "_partner_id"):
        adapter._partner_id = int(new_config.app_key or "0")
    if hasattr(adapter, "_partner_key"):
        adapter._partner_key = new_config.app_secret or ""
    if hasattr(adapter, "_shop_id"):
        adapter._shop_id = int(new_config.shop_id or "0")
    if hasattr(adapter, "_access_token"):
        adapter._access_token = new_config.access_token or ""
    if hasattr(adapter, "_refresh_token"):
        adapter._refresh_token = new_config.refresh_token or ""

    return {"success": True, "data": {"platform": platform, "saved": True}}


@router.get(
    "/api/platforms/{platform}/credentials",
    tags=["platforms"],
    summary="获取平台凭证信息",
    description="获取指定平台的凭证状态（不含敏感信息）。",
)
async def get_platform_credentials(platform: str):
    conn = database._get_conn()
    cursor = conn.execute(
        "SELECT platform, access_token, refresh_token, token_expires_at, last_sync, updated_at FROM platform_credentials WHERE platform = ?",
        (platform,)
    )
    row = cursor.fetchone()
    if row is None:
        return {"success": True, "data": {"platform": platform, "configured": False}}
    columns = [desc[0] for desc in cursor.description]
    data = dict(zip(columns, row))
    data["configured"] = bool(data.get("access_token"))
    data["access_token"] = "***" if data.get("access_token") else ""
    data["refresh_token"] = "***" if data.get("refresh_token") else ""
    return {"success": True, "data": data}
