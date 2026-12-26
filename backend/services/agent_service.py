"""
数据服务层 - 提供 CommentService 和 ChatService

已移除 LangGraph Agent 依赖，改为使用 Orchestrator 统一路由。
CommentService 保留为纯数据访问层。
"""
import asyncio
from typing import Optional
from models.database import vector_store
from services.guardrails import guardrails
from services.memory import memory_manager, WorkingMemory
from loguru import logger
from utils.cache import stats_cache


MAX_CONTEXT_MESSAGES = 20
ConversationMemory = WorkingMemory


class CommentService:

    @staticmethod
    @stats_cache.cached(ttl=15, key_prefix="comments")
    def get_comments(platform: str = "all", sentiment: str = "all", limit: int = 50) -> list[dict]:
        """获取评论列表（纯数据访问）"""
        comments = vector_store.get_comments(platform=platform, sentiment=sentiment, limit=limit)
        return comments

    @staticmethod
    async def analyze_comment_async(comment_id: str, content: str, platform: str = "tiktok", language: str = "en") -> dict:
        """分析评论 - 通过 Orchestrator 路由到 CustomerServiceAgent（异步版本）"""
        try:
            from services.orchestrator import agent_router
            result = await _analyze_comment_async(content, platform, language)

            if result:
                vector_store.update_comment_reply(comment_id, result.get("reply_draft", ""))
                gr_result = guardrails.check_reply(result.get("reply_draft", ""), result.get("sentiment", "neutral"))
                if not gr_result.passed:
                    logger.info(f"Guardrails blocked reply for comment {comment_id}: {gr_result.reason}")
                    result["requires_human"] = True
                    result["reply_draft"] = f"[Guardrails: {gr_result.reason}]"

                if result.get("requires_human", False):
                    vector_store.log_agent_action("comment", "analyze", "review_needed", f"Comment {comment_id} needs human review")
                else:
                    vector_store.log_agent_action("comment", "analyze", "success", f"Analyzed comment {comment_id}")

                return {
                    "sentiment": result.get("sentiment", "neutral"),
                    "intent": result.get("intent", ""),
                    "reply_draft": result.get("reply_draft", ""),
                    "requires_human": result.get("requires_human", False),
                    "guardrails_passed": gr_result.passed if gr_result else True,
                }
        except Exception as e:
            logger.error(f"Comment analysis failed: {e}")
            return {
                "sentiment": "neutral",
                "intent": "",
                "reply_draft": "",
                "requires_human": True,
                "guardrails_passed": False,
            }

    @staticmethod
    def analyze_comment(comment_id: str, content: str, platform: str = "tiktok", language: str = "en") -> dict:
        """分析评论 - 同步包装（内部调用异步版本）"""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop is not None and loop.is_running():
            # 在已有事件循环中，使用 run_coroutine_threadsafe 避免嵌套事件循环
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                future = pool.submit(
                    asyncio.run,
                    CommentService.analyze_comment_async(comment_id, content, platform, language),
                )
                return future.result(timeout=30)
        else:
            return asyncio.run(CommentService.analyze_comment_async(comment_id, content, platform, language))

    @staticmethod
    def batch_analyze(comments: list[dict]) -> list[dict]:
        results = []
        for comment in comments:
            result = CommentService.analyze_comment(
                comment_id=comment.get("id", ""),
                content=comment.get("content", ""),
                platform=comment.get("platform", "tiktok"),
                language=comment.get("language", "en"),
            )
            result["comment_id"] = comment.get("id", "")
            results.append(result)
        return results

    @staticmethod
    def send_reply(comment_id: str, reply: Optional[str] = None) -> dict:
        if not vector_store.comment_exists(comment_id):
            return {"success": False, "error": "评论不存在"}
        if reply:
            vector_store.update_comment_reply(comment_id, reply)
        stats_cache.invalidate_pattern("comments")
        return {"success": False, "comment_id": comment_id, "status": "manual_required",
                "error": "回复草稿已保留，平台发送尚未接入；请复制回复并在平台人工发送"}


class ChatService:

    @staticmethod
    async def chat_async(user_message: str, agent_context: str = "", session_id: str = "default", user_id: str = "") -> dict:
        """对话服务 - 通过 Orchestrator 路由（异步版本）"""
        try:
            gr_result = guardrails.check_user_message(user_message)
            if not gr_result.passed:
                logger.warning(f"Guardrails blocked user message: {gr_result.reason}")
                return {"role": "assistant", "content": f"Your message was blocked: {gr_result.reason}"}

            vector_store.save_chat_message(session_id, "user", user_message)

            from services.orchestrator import agent_router
            agent_response = await agent_router.route(user_message, session_id=session_id)

            response_text = agent_response.summary if agent_response else "抱歉，处理请求时遇到问题。"

            vector_store.save_chat_message(session_id, "assistant", response_text)
            vector_store.log_agent_action("chat", "message", "success", f"Chat session {session_id}")

            # 使用独立的 user_id 参数，而非用 session_id 代替
            memory_manager.record_session_episode(
                user_id=user_id or session_id,
                session_id=session_id,
                query=user_message,
                response=response_text[:200],
                intent="chat",
            )

            return {"role": "assistant", "content": response_text}
        except Exception as e:
            logger.error(f"Chat service failed: {e}")
            return {"role": "assistant", "content": f"处理请求时遇到错误: {str(e)}"}

    @staticmethod
    def chat(user_message: str, agent_context: str = "", session_id: str = "default", user_id: str = "") -> dict:
        """对话服务 - 同步包装（内部调用异步版本）"""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop is not None and loop.is_running():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                future = pool.submit(
                    asyncio.run,
                    ChatService.chat_async(user_message, agent_context, session_id, user_id),
                )
                return future.result(timeout=60)
        else:
            return asyncio.run(ChatService.chat_async(user_message, agent_context, session_id, user_id))

    @staticmethod
    def get_history(session_id: str, limit: int = 20) -> list[dict]:
        return vector_store.get_chat_history(session_id, limit=limit)


async def _analyze_comment_async(content: str, platform: str, language: str) -> dict:
    """异步分析评论"""
    from services.orchestrator import agent_router
    from agents.base import IntentCategory
    prompt = f"请分析以下评论并生成回复：\n\n评论内容: {content}\n平台: {platform}\n语言: {language}"
    response = await agent_router.route(prompt)
    return {
        "sentiment": "neutral",
        "intent": response.intent,
        "reply_draft": response.summary,
        "requires_human": False,
    }
