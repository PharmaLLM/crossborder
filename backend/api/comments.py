from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field
from models.database import vector_store
from services.agent_service import CommentService, ChatService
from models.schemas import CommentInput, ChatInput, HumanReviewInput

router = APIRouter()


class ReplyInput(BaseModel):
    reply: str | None = Field(default=None, description="回复内容，None 表示使用 AI 生成的草稿")


@router.get(
    "/api/comments",
    tags=["comments"],
    summary="获取评论列表",
    description="按平台和情感筛选评论。支持 TikTok、Shopee、Amazon 三平台数据。",
)
async def get_comments(
    platform: str = Query(default="all", description="平台筛选: all/tiktok/shopee/amazon"),
    sentiment: str = Query(default="all", description="情感筛选: all/positive/neutral/negative"),
):
    comments = CommentService.get_comments(platform=platform, sentiment=sentiment)
    return {"success": True, "data": comments}


@router.post(
    "/api/comments/analyze",
    tags=["comments"],
    summary="AI 分析单条评论",
    description="对单条评论进行情感分析、意图识别并生成 AI 回复草稿。通过安全护栏检测。",
)
async def analyze_comment(comment: CommentInput):
    result = CommentService.analyze_comment(
        comment_id=comment.id,
        content=comment.content,
        platform=comment.platform,
        language=getattr(comment, 'language', 'en'),
    )
    return {"success": True, "data": result}


@router.post(
    "/api/comments/batch-analyze",
    tags=["comments"],
    summary="批量 AI 分析评论",
    description="批量分析多条评论，并行执行情感分析和回复生成。适用于定时任务批量处理。",
)
async def batch_analyze_comments(comments: list[CommentInput]):
    comment_dicts = [c.model_dump() for c in comments]
    results = CommentService.batch_analyze(comment_dicts)
    return {"success": True, "data": results}


@router.post(
    "/api/comments/{comment_id}/reply",
    tags=["comments"],
    summary="回复评论",
    description="对指定评论执行回复操作。可使用 AI 生成的草稿或自定义回复内容。",
)
async def reply_comment(comment_id: str, reply_input: ReplyInput):
    result = CommentService.send_reply(comment_id, reply_input.reply)
    return {"success": result.get("success", False), "data": result, "error": result.get("error")}


@router.post(
    "/api/chat",
    tags=["chat"],
    summary="AI 对话（统一路由）",
    description="通过 UnifiedAgentRouter 处理用户消息，自动进行意图分类、Agent 调度和 LLM 增强。",
)
async def chat(chat_input: ChatInput, request: Request):
    from api.runs import chat_and_wait, run_owner
    return await chat_and_wait(chat_input.content, run_owner(request))


@router.get(
    "/api/chat/history",
    tags=["chat"],
    summary="获取对话历史",
    description="按会话 ID 获取最近的对话历史记录。",
)
async def get_chat_history(
    session_id: str = Query(default="default", description="会话 ID"),
    limit: int = Query(default=20, description="返回条数上限"),
):
    history = ChatService.get_history(session_id, limit=limit)
    return {"success": True, "data": history}


@router.post(
    "/api/comments/{comment_id}/review",
    tags=["comments"],
    summary="人工审核评论回复",
    description="对 AI 生成的评论回复进行人工审核：approve 批准或 reject 拒绝。",
)
async def human_review_comment(comment_id: str, review: HumanReviewInput):
    if review.action == "approve":
        vector_store.update_comment_reply(comment_id, review.reply)
        vector_store.log_agent_action("comment", "human_review", "approved", f"Human approved reply for comment {comment_id}")
        return {"success": True, "action": "approved_draft", "comment_id": comment_id, "message": "草稿已批准，尚未发送"}
    elif review.action == "reject":
        vector_store.log_agent_action("comment", "human_review", "rejected", f"Human rejected reply for comment {comment_id}")
        return {"success": True, "action": "rejected", "comment_id": comment_id}
    return {"success": False, "error": "Invalid action"}


@router.get(
    "/api/audit-logs",
    tags=["events"],
    summary="审计日志",
    description="获取 Agent 操作审计日志，按 Agent 筛选。记录所有 AI 驱动的操作便于审计追溯。",
)
async def get_audit_logs(
    agent: str = Query(default="all", description="Agent 名称筛选: all/customer_service/marketing/content/supply_chain/analytics/general"),
    limit: int = Query(default=50, description="返回条数上限"),
):
    logs = vector_store.get_agent_logs(agent=agent, limit=limit)
    return {"success": True, "total": len(logs), "logs": logs}
