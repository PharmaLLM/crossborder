"""v2.1.0 Benchmark API:行业基准线查询与对比。

端点:
  GET  /api/benchmarks/list                列表查询
  GET  /api/benchmarks/get                 查询单条基准线
  GET  /api/benchmarks/compare             本店值 vs 基准对比
  POST /api/benchmarks/aggregate           手动触发聚合(测试用)
  GET  /api/benchmarks/categories          列出所有有数据的类目
  GET  /api/benchmarks/metrics             列出所有指标
"""
from fastapi import APIRouter, Query
from loguru import logger

from services.benchmark_service import benchmark_service

router = APIRouter()


@router.get("/api/benchmarks/list")
async def list_benchmarks(
    category_l3: str = Query("", description="按三级类目过滤"),
    region: str = Query("", description="按地域过滤"),
    metric_name: str = Query("", description="按指标过滤"),
    limit: int = Query(50, ge=1, le=500),
):
    """列表查询"""
    try:
        items = benchmark_service.list_benchmarks(
            category_l3=category_l3, region=region,
            metric_name=metric_name, limit=limit,
        )
        return {"success": True, "data": items, "count": len(items)}
    except Exception as e:
        logger.error(f"[Benchmark API] /list failed: {e}")
        return {"success": False, "error": str(e), "data": []}


@router.get("/api/benchmarks/get")
async def get_benchmark(
    category_l3: str = Query(..., description="三级类目"),
    metric_name: str = Query(..., description="指标名(ctr/cvr/acos/roas/cpc)"),
    region: str = Query("global", description="地域"),
    time_bucket: str = Query("monthly", description="时段(daily/weekly/monthly/Q1/prime_day)"),
):
    """查询单条基准线"""
    try:
        item = benchmark_service.get_benchmark(
            category_l3=category_l3, metric_name=metric_name,
            region=region, time_bucket=time_bucket,
        )
        if not item:
            return {"success": False, "error": "benchmark not found", "data": None}
        return {"success": True, "data": item}
    except Exception as e:
        logger.error(f"[Benchmark API] /get failed: {e}")
        return {"success": False, "error": str(e)}


@router.get("/api/benchmarks/compare")
async def compare(
    my_value: float = Query(..., description="本店指标值"),
    category_l3: str = Query(..., description="三级类目"),
    metric_name: str = Query(..., description="指标名"),
    region: str = Query("global", description="地域"),
    time_bucket: str = Query("monthly", description="时段"),
):
    """本店值 vs 基准对比,返回分位排名与判定"""
    try:
        result = benchmark_service.compare_with_benchmark(
            my_value=my_value, category_l3=category_l3,
            metric_name=metric_name, region=region, time_bucket=time_bucket,
        )
        return {"success": True, "data": result}
    except (ValueError, TypeError) as e:
        logger.warning(f"[Benchmark API] /compare invalid input: {e}")
        return {"success": False, "error": f"invalid input: {e}"}
    except Exception as e:
        logger.error(f"[Benchmark API] /compare failed: {e}")
        return {"success": False, "error": str(e)}


@router.post("/api/benchmarks/aggregate")
async def trigger_aggregate():
    """手动触发聚合(测试用)"""
    try:
        result = await benchmark_service.aggregate_daily()
        return {"success": True, "data": result}
    except Exception as e:
        logger.error(f"[Benchmark API] /aggregate failed: {e}")
        return {"success": False, "error": str(e)}


@router.get("/api/benchmarks/categories")
async def list_categories():
    """列出所有有数据的类目(供前端下拉)"""
    try:
        items = benchmark_service.list_categories()
        return {"success": True, "data": items}
    except Exception as e:
        logger.error(f"[Benchmark API] /categories failed: {e}")
        return {"success": False, "error": str(e), "data": []}


@router.get("/api/benchmarks/metrics")
async def list_metrics(category_l3: str = Query("", description="可选:按类目过滤")):
    """列出所有指标(供前端下拉)"""
    try:
        items = benchmark_service.list_metrics(category_l3)
        return {"success": True, "data": items}
    except Exception as e:
        logger.error(f"[Benchmark API] /metrics failed: {e}")
        return {"success": False, "error": str(e), "data": []}
