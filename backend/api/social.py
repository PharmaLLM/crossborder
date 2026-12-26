from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional
from services.social_publisher import social_publisher

router = APIRouter()


class AddAccountRequest(BaseModel):
    platform: str
    account_name: str
    access_token: str = ""
    config: Optional[dict] = None


class CreatePostRequest(BaseModel):
    account_id: int
    content_type: str
    title: str = ""
    body: str = ""
    media_urls: Optional[list] = None
    hashtags: Optional[list] = None
    scheduled_at: Optional[float] = None


class UpdatePostRequest(BaseModel):
    content_type: Optional[str] = None
    title: Optional[str] = None
    body: Optional[str] = None
    media_urls: Optional[list] = None
    hashtags: Optional[list] = None
    scheduled_at: Optional[float] = None
    status: Optional[str] = None


class SchedulePostRequest(BaseModel):
    scheduled_at: float


@router.post("/api/social/accounts")
async def add_account(req: AddAccountRequest):
    account_id = social_publisher.add_account(
        platform=req.platform,
        account_name=req.account_name,
        access_token=req.access_token,
        config=req.config,
    )
    return {"account_id": account_id}


@router.get("/api/social/accounts")
async def list_accounts(platform: str = None):
    return social_publisher.list_accounts(platform=platform)


@router.delete("/api/social/accounts/{account_id}")
async def remove_account(account_id: int):
    social_publisher.remove_account(account_id)
    return {"status": "ok"}


@router.post("/api/social/posts")
async def create_post(req: CreatePostRequest):
    post_id = social_publisher.create_post(
        account_id=req.account_id,
        content_type=req.content_type,
        title=req.title,
        body=req.body,
        media_urls=req.media_urls,
        hashtags=req.hashtags,
        scheduled_at=req.scheduled_at,
    )
    return {"post_id": post_id}


@router.put("/api/social/posts/{post_id}")
async def update_post(post_id: int, req: UpdatePostRequest):
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    social_publisher.update_post(post_id, **updates)
    return {"status": "ok"}


@router.delete("/api/social/posts/{post_id}")
async def delete_post(post_id: int):
    social_publisher.delete_post(post_id)
    return {"status": "ok"}


@router.post("/api/social/posts/{post_id}/publish")
async def publish_post(post_id: int):
    result = social_publisher.publish_post(post_id)
    return result


@router.post("/api/social/posts/{post_id}/schedule")
async def schedule_post(post_id: int, req: SchedulePostRequest):
    social_publisher.schedule_post(post_id, req.scheduled_at)
    return {"status": "ok"}


@router.post("/api/social/process-scheduled")
async def process_scheduled_posts():
    results = social_publisher.process_scheduled_posts()
    return {"processed": len(results), "results": results}


@router.get("/api/social/calendar")
async def get_publishing_calendar(days: int = 30):
    return social_publisher.get_publishing_calendar(days=days)


@router.get("/api/social/performance")
async def get_content_performance(account_id: int = None, days: int = 30):
    return social_publisher.get_content_performance(account_id=account_id, days=days)


@router.post("/api/social/posts/{post_id}/metrics")
async def fetch_metrics(post_id: int):
    return social_publisher.fetch_metrics(post_id)


@router.get("/api/social/metrics")
async def fetch_all_metrics(days: int = 7):
    return social_publisher.fetch_all_metrics(days=days)
