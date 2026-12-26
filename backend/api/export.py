import asyncio
from fastapi import APIRouter, Query
from fastapi.responses import Response
from loguru import logger
from services.data_export import data_exporter

router = APIRouter(prefix="/api/export", tags=["export"])


def _build_csv_response(content: str, filename: str) -> Response:
    encoded = content.encode("utf-8-sig")
    return Response(
        content=encoded,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/products")
async def export_products(
    format: str = Query(default="csv", description="导出格式: csv/json"),
    platform: str = Query(default="all", description="平台筛选: all/tiktok/shopee/amazon"),
    category: str = Query(default="all", description="类目筛选"),
):
    loop = asyncio.get_running_loop()
    content = await loop.run_in_executor(
        None, lambda: data_exporter.export_products(format=format, platform=platform, category=category)
    )
    if format == "csv":
        return _build_csv_response(content, "products.csv")
    return {"success": True, "data": content}


@router.get("/orders")
async def export_orders(
    format: str = Query(default="csv", description="导出格式: csv/json"),
    platform: str = Query(default="all", description="平台筛选"),
    status: str = Query(default="all", description="订单状态: all/pending/completed/cancelled"),
    days: int = Query(default=30, description="最近天数"),
):
    loop = asyncio.get_running_loop()
    content = await loop.run_in_executor(
        None, lambda: data_exporter.export_orders(format=format, platform=platform, status=status, days=days)
    )
    if format == "csv":
        return _build_csv_response(content, "orders.csv")
    return {"success": True, "data": content}


@router.get("/reviews")
async def export_reviews(
    format: str = Query(default="csv", description="导出格式: csv/json"),
    platform: str = Query(default="all", description="平台筛选: all/tiktok/shopee/amazon"),
    sentiment: str = Query(default="all", description="情感筛选: all/positive/neutral/negative"),
    days: int = Query(default=30, description="最近天数"),
):
    loop = asyncio.get_running_loop()
    content = await loop.run_in_executor(
        None, lambda: data_exporter.export_reviews(format=format, platform=platform, sentiment=sentiment, days=days)
    )
    if format == "csv":
        return _build_csv_response(content, "reviews.csv")
    return {"success": True, "data": content}


@router.get("/ads")
async def export_ads(
    format: str = Query(default="csv", description="导出格式: csv/json"),
    platform: str = Query(default="all", description="平台筛选"),
    days: int = Query(default=30, description="最近天数"),
):
    loop = asyncio.get_running_loop()
    content = await loop.run_in_executor(
        None, lambda: data_exporter.export_ads(format=format, platform=platform, days=days)
    )
    if format == "csv":
        return _build_csv_response(content, "ads.csv")
    return {"success": True, "data": content}


@router.get("/knowledge-base")
async def export_knowledge_base(
    format: str = Query(default="csv", description="导出格式: csv/json"),
):
    loop = asyncio.get_running_loop()
    content = await loop.run_in_executor(
        None, lambda: data_exporter.export_knowledge_base(format=format)
    )
    if format == "csv":
        return _build_csv_response(content, "knowledge_base.csv")
    return {"success": True, "data": content}


@router.get("/dashboard")
async def export_dashboard(
    format: str = Query(default="json", description="导出格式: csv/json"),
    days: int = Query(default=7, description="统计天数"),
):
    loop = asyncio.get_running_loop()
    content = await loop.run_in_executor(
        None, lambda: data_exporter.export_dashboard_summary(format=format, days=days)
    )
    if format == "csv":
        return _build_csv_response(content, "dashboard_summary.csv")
    return {"success": True, "data": content}


@router.get("/report")
async def generate_report(
    report_type: str = Query(default="daily", description="报告类型: daily/weekly/competitor/attribution/quality"),
    format: str = Query(default="json", description="导出格式: csv/json"),
    days: int = Query(default=7, description="统计天数"),
):
    loop = asyncio.get_running_loop()
    content = await loop.run_in_executor(
        None, lambda: data_exporter.generate_report(report_type=report_type, format=format, days=days)
    )
    if format == "csv":
        return _build_csv_response(content, f"{report_type}_report.csv")
    return {"success": True, "data": content}
