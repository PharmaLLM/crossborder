from fastapi import APIRouter
from pydantic import BaseModel, Field
from services.hook_generator import hook_generator_db
from services.trend_aware_content import trend_aware_service
from utils.llm_client import get_llm_no_stream
from loguru import logger

router = APIRouter()


class HookGenerateRequest(BaseModel):
    topic: str = Field(..., description="主题/产品关键词", min_length=1)
    platform: str = Field(default="tiktok", description="目标平台 tiktok/instagram/youtube/facebook/amazon/shopify")
    tone: str = Field(default="professional", description="语气风格 professional/witty/urgent/controversial/humorous/inspirational/curiosity")
    num_variants: int = Field(default=5, ge=1, le=15, description="生成 Hook 变体数量")
    use_trend_context: bool = Field(default=True, description="是否使用趋势数据增强生成")


class HookSaveRequest(BaseModel):
    topic: str = Field(..., description="主题")
    hook_text: str = Field(..., description="Hook 文案")
    platform: str = Field(default="", description="平台")
    tone: str = Field(default="professional", description="语气")
    script_starter: str = Field(default="", description="脚本开头")


class HookABTestRequest(BaseModel):
    hook: str = Field(..., description="原始 Hook")
    platform: str = Field(default="tiktok", description="平台")
    tone: str = Field(default="professional", description="语气")
    num_variants: int = Field(default=3, ge=2, le=8, description="A/B 测试变体数量")


@router.post("/api/content-factory/hooks/generate", tags=["content-factory"])
async def generate_hooks(req: HookGenerateRequest):
    """生成 Hook 变体（支持平台选择、语气选择、多版本生成、趋势增强）"""
    trend_context = ""
    if req.use_trend_context:
        trend_context = trend_aware_service.get_trend_context_for_generation(platform=req.platform)

    trend_instruction = ""
    if trend_context:
        trend_instruction = f"""
## 当前趋势参考
以下内容正在流行，请结合这些趋势生成 Hook：
{trend_context}
"""

    prompt = (
        f"请为以下产品/主题生成 {req.num_variants} 个 Hook 变体：\n\n"
        f"**主题**: {req.topic}\n"
        f"**目标平台**: {req.platform}\n"
        f"**语气风格**: {req.tone}\n"
        f"{trend_instruction}\n"
        f"要求:\n"
        f"1. 每个 Hook 必须独特，不要重复\n"
        f"2. 突出核心卖点和差异化\n"
        f"3. 符合 {req.platform} 的平台调性\n"
        f"4. 使用 {req.tone} 的语气风格\n"
        f"5. 返回纯 JSON 数组格式，每个元素包含:\n"
        f"   - hook: 钩子文案(一句话，不超过30字)\n"
        f"   - script_starter: 脚本开头(3-5句话，建立 momentum)\n"
        f"   - emotion_trigger: 主要情绪触发点\n"
        f"   - suitable_for: 最适合的平台\n"
        f"6. 不要包含其他文字，只返回 JSON 数组"
    )

    try:
        llm = get_llm_no_stream()
        response = llm.invoke(prompt)
        content = response.content if hasattr(response, 'content') else str(response)

        result = {
            "status": "ok",
            "hooks_raw": content,
            "platform": req.platform,
            "tone": req.tone,
            "num_variants": req.num_variants,
            "trend_context_used": bool(trend_context),
        }

        if trend_context:
            result["trend_context"] = trend_context

        return result
    except Exception as e:
        logger.error(f"Hook generation failed: {e}")
        return {"error": str(e)}


@router.post("/api/content-factory/hooks/ab-test", tags=["content-factory"])
async def generate_ab_test_variants(req: HookABTestRequest):
    """为 Hook 生成 A/B 测试变体"""
    variants = trend_aware_service.generate_ab_test_variants(
        hook=req.hook, platform=req.platform, tone=req.tone, num_variants=req.num_variants
    )
    return {"status": "ok", "variants": variants, "original_hook": req.hook}


@router.post("/api/content-factory/hooks/script-starter", tags=["content-factory"])
async def generate_script_starter(hook: str, platform: str = "tiktok",
                                   tone: str = "professional", topic: str = ""):
    """基于 Hook 生成 Script Starter（脚本开头段落）"""
    starter = trend_aware_service.generate_script_starter(
        hook=hook, platform=platform, tone=tone, topic=topic
    )
    return {"status": "ok", "script_starter": starter, "hook": hook}


@router.get("/api/content-factory/hooks", tags=["content-factory"])
async def get_hooks(topic: str = "", platform: str = "", tone: str = "", limit: int = 50):
    """获取已保存的 Hook 列表"""
    return hook_generator_db.get_hooks(topic=topic, platform=platform, tone=tone, limit=limit)


@router.post("/api/content-factory/hooks", tags=["content-factory"])
async def save_hook(req: HookSaveRequest):
    """保存 Hook 到数据库"""
    hook_id = hook_generator_db.add_hook_variant(
        topic=req.topic,
        hook_text=req.hook_text,
        platform=req.platform,
        tone=req.tone,
        variant_index=0,
        script_starter=req.script_starter,
    )
    return {"hook_id": hook_id}


@router.put("/api/content-factory/hooks/{hook_id}/status", tags=["content-factory"])
async def update_hook_status(hook_id: int, status: str):
    """更新 Hook 状态 (draft/selected/archived)"""
    success = hook_generator_db.update_hook_status(hook_id, status)
    return {"success": success, "hook_id": hook_id, "status": status}


@router.delete("/api/content-factory/hooks/{hook_id}", tags=["content-factory"])
async def delete_hook(hook_id: int):
    """删除 Hook"""
    success = hook_generator_db.delete_hook(hook_id)
    return {"success": success, "hook_id": hook_id}


@router.get("/api/content-factory/hooks/stats", tags=["content-factory"])
async def get_hook_stats():
    """获取 Hook 统计信息"""
    return hook_generator_db.get_stats()


@router.get("/api/content-factory/trends", tags=["content-factory"])
async def get_trending_keywords(platform: str = "", limit: int = 20):
    """获取趋势关键词（用于 Hook 生成参考）"""
    return trend_aware_service.get_trending_keywords(platform=platform, limit=limit)
