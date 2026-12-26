from fastapi import APIRouter, Query
from pydantic import BaseModel
from services.data_pipeline import data_pipeline

router = APIRouter(prefix="/api/pipeline", tags=["pipeline"])


class CreateJobRequest(BaseModel):
    job_name: str
    job_type: str
    source: str
    config: dict = None
    schedule: str = ''


class AddQualityRuleRequest(BaseModel):
    rule_name: str
    rule_type: str
    field_path: str
    condition: str = ''
    severity: str = 'warning'


@router.post("/jobs")
async def create_job(req: CreateJobRequest):
    job_id = data_pipeline.create_job(
        job_name=req.job_name,
        job_type=req.job_type,
        source=req.source,
        config=req.config,
        schedule=req.schedule,
    )
    return {"success": True, "data": {"job_id": job_id}}


@router.get("/jobs")
async def list_jobs():
    jobs = data_pipeline.list_jobs()
    return {"success": True, "data": jobs}


@router.post("/jobs/{job_id}/run")
async def run_job(job_id: int):
    result = await data_pipeline.run_job(job_id)
    return {"success": True, "data": result}


@router.post("/run-all")
async def run_all():
    results = await data_pipeline.run_all_pending()
    return {"success": True, "data": results}


@router.get("/jobs/{job_id}/history")
async def get_job_history(job_id: int, limit: int = Query(default=20, ge=1, le=100)):
    history = data_pipeline.get_job_history(job_id=job_id, limit=limit)
    return {"success": True, "data": history}


@router.get("/quality-rules")
async def list_quality_rules():
    rules = data_pipeline.list_quality_rules()
    return {"success": True, "data": rules}


@router.post("/quality-rules")
async def add_quality_rule(req: AddQualityRuleRequest):
    rule_id = data_pipeline.add_quality_rule(
        rule_name=req.rule_name,
        rule_type=req.rule_type,
        field_path=req.field_path,
        condition=req.condition,
        severity=req.severity,
    )
    return {"success": True, "data": {"rule_id": rule_id}}


@router.get("/quality-report")
async def get_quality_report():
    report = data_pipeline.get_quality_report()
    return {"success": True, "data": report}


@router.get("/lineage")
async def get_lineage(
    table_name: str = Query(default=None),
    record_id: str = Query(default=None),
):
    lineage = data_pipeline.get_data_lineage(table_name=table_name, record_id=record_id)
    return {"success": True, "data": lineage}
