from fastapi import APIRouter
from services.content_factory import content_factory_db
from utils.llm_client import get_llm_no_stream
from loguru import logger
from models.schemas import AIScriptRequest

router = APIRouter()

@router.get("/api/content-factory/topics")
async def get_content_topics(status: str = "all", limit: int = 50):
    return content_factory_db.get_topics(status, limit)

@router.post("/api/content-factory/topics")
async def add_content_topic(topic: str, platform: str = "", priority: str = "normal"):
    topic_id = content_factory_db.add_topic(topic, platform, priority)
    return {"topic_id": topic_id}

@router.get("/api/content-factory/scripts")
async def get_content_scripts(status: str = "all", limit: int = 50):
    return content_factory_db.get_scripts(status, limit)

@router.post("/api/content-factory/scripts")
async def add_content_script(topic_id: int, title: str, content: str, platform: str = "", format: str = "video"):
    script_id = content_factory_db.add_script(topic_id, title, content, platform, format)
    return {"script_id": script_id}

@router.post("/api/content-factory/scripts/ai-generate")
async def generate_content_script(req: AIScriptRequest):
    """使用 LLM 生成内容脚本"""
    prompt = (
        f"Create a compelling {req.format} content script for {req.platform} about: {req.topic}\n"
        f"Include: hook, main content, call-to-action.\n"
        f"Keep it engaging and suitable for the platform. Max 500 words."
    )
    try:
        llm = get_llm_no_stream()
        response = llm.invoke(prompt)
        script = response.content if hasattr(response, 'content') else str(response)
        return {"status": "ok", "script": script}
    except Exception as e:
        logger.error(f"Script AI generation failed: {e}")
        return {"error": str(e)}

@router.get("/api/content-factory/calendar")
async def get_content_calendar(limit: int = 30):
    return content_factory_db.get_calendar(limit)

@router.post("/api/content-factory/calendar")
async def add_calendar_event(script_id: int, platform: str, scheduled_at: str):
    event_id = content_factory_db.add_calendar_event(script_id, platform, scheduled_at)
    return {"event_id": event_id}

@router.get("/api/content-factory/stats")
async def get_content_factory_stats():
    return content_factory_db.get_stats()
