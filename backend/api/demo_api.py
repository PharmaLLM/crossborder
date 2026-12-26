"""演示数据 / 主动扫描 接口。

用于在空库环境下快速验证 A/B/C 三类前端能力：
- POST /api/demo/seed : 重置演示数据（含低 ROAS 广告、低库存、评论舆情样本）
- POST /api/demo/scan : 立即触发一次主动预警扫描并广播到前端

仅用于演示/测试，不影响生产路由。
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/api/demo", tags=["demo"])


class DemoResult(BaseModel):
    ok: bool
    message: str
    detail: dict = {}


@router.post("/seed", response_model=DemoResult)
async def seed_demo():
    """重置演示数据。复用 backend/seed_demo_data.py 的全量种子逻辑。"""
    raise HTTPException(status_code=403, detail="业务工作区不允许重置示例数据。请使用独立演示数据库运行种子脚本。")


@router.post("/scan", response_model=DemoResult)
async def scan_alerts():
    """立即触发一次主动预警扫描并经 WebSocket 广播。"""
    try:
        from services.proactive import PROACTIVE_ENABLED, proactive_scan_handler
        if not PROACTIVE_ENABLED:
            return DemoResult(
                ok=False,
                message="主动预警未启用（PROACTIVE_ENABLED=False），无预警可扫描。",
                detail={"enabled": False},
            )
        result = await proactive_scan_handler()
        return DemoResult(
            ok=True,
            message=f"主动扫描完成，命中预警 {result.get('alerts', 0)} 条，已推送到前端。",
            detail=result,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"scan failed: {e}")
