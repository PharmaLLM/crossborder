from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from typing import Optional
from services.orchestrator import agent_router, QUICK_WORKFLOWS
from services.workflow_engine import workflow_engine

router = APIRouter()


class ApproveStepRequest(BaseModel):
    step_id: str
    approved: bool = True
    comment: str = ""


@router.get(
    "/api/workflows",
    tags=["workflows"],
    summary="获取快捷工作流列表",
    description="返回所有预定义的快捷工作流（一键广告优化、30秒差评回复、库存预警、竞品日报、智能内容生成）。",
)
async def get_workflows():
    return {"success": True, "data": [{"id": k, **v} for k, v in QUICK_WORKFLOWS.items()]}


@router.post(
    "/api/workflows/{workflow_id}/execute",
    tags=["workflows"],
    summary="执行快捷工作流",
    description="通过 UnifiedAgentRouter 执行指定的快捷工作流。例如 ad_optimize → 扫描低 ROAS 广告并生成优化建议。",
)
async def execute_workflow(workflow_id: str, request: Request):
    if workflow_id not in QUICK_WORKFLOWS:
        return {"success": False, "error": f"工作流 {workflow_id} 不存在"}
    workflow = QUICK_WORKFLOWS[workflow_id]
    from api.runs import chat_and_wait, run_owner
    result = await chat_and_wait(workflow["prompt"], run_owner(request))
    return {"success": True, "data": result}


@router.get(
    "/api/workflows/definitions",
    tags=["workflows"],
    summary="获取工作流定义",
    description="返回所有声 明式工作流定义（差评处理工作流、广告优化周期、库存补货工作流）。",
)
async def get_workflow_definitions():
    return {"success": True, "data": workflow_engine.get_workflow_definitions()}


@router.get(
    "/api/workflows/executions",
    tags=["workflows"],
    summary="获取工作流执行历史",
    description="查询工作流的历史执行记录，按状态筛选。",
)
async def get_workflow_executions(
    status: str = Query(default=None, description="状态筛选: pending/running/completed/failed"),
):
    return {"success": True, "data": workflow_engine.get_executions(status)}


@router.get("/api/workflows/executions/{execution_id}", tags=["workflows"])
async def get_workflow_execution(execution_id: str):
    execution = workflow_engine.get_execution(execution_id)
    if not execution:
        raise HTTPException(404, "工作流记录不存在")
    return {"success": True, "data": execution.to_dict()}


@router.post(
    "/api/workflows/automation/{workflow_id}/execute",
    tags=["workflows"],
    summary="执行自动化工作流",
    description="手动触发一个自动化工作流（差评处理、广告优化、库存补货）。使用 WorkflowEngine 执行声明式步骤。",
)
async def execute_automation_workflow(workflow_id: str):
    execution = await workflow_engine.execute_workflow(workflow_id, trigger="manual")
    return {"success": True, "data": execution.to_dict()}


@router.post(
    "/api/workflows/executions/{execution_id}/approve",
    tags=["workflows"],
    summary="审批工作流步骤",
    description="批准或拒绝等待审批的工作流步骤（关键操作二次确认）。",
)
async def approve_workflow_step(execution_id: str, request: ApproveStepRequest):
    result = await workflow_engine.approve_step(
        execution_id=execution_id,
        step_id=request.step_id,
        approved=request.approved,
        comment=request.comment,
    )
    if "error" in result:
        return {"success": False, "error": result["error"]}
    return {"success": True, "data": result}


@router.post(
    "/api/workflows/executions/{execution_id}/resume",
    tags=["workflows"],
    summary="从检查点恢复工作流",
    description="从最近的检查点恢复暂停或失败的工作流执行（Checkpoint/Restart 机制）。",
)
async def resume_workflow_execution(execution_id: str):
    result = await workflow_engine.resume_workflow(execution_id)
    if "error" in result:
        return {"success": False, "error": result["error"]}
    return {"success": True, "data": result}
