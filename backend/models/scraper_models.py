from enum import Enum
from pydantic import BaseModel, Field
from typing import Optional


class ScraperStrategy(str, Enum):
    HTTP = "http"
    PLAYWRIGHT = "playwright"
    CRAWL4AI = "crawl4ai"
    AUTO = "auto"


class ScraperRequest(BaseModel):
    url: str
    strategy: ScraperStrategy = ScraperStrategy.AUTO
    css_selector: Optional[str] = None
    js_code: Optional[str] = None
    output_format: str = "markdown"


class ScraperResponse(BaseModel):
    task_id: str
    url: str
    status: str
    result: Optional[dict] = None
    error: Optional[str] = None
    created_at: str


class BatchScraperRequest(BaseModel):
    urls: list[str]
    strategy: ScraperStrategy = ScraperStrategy.AUTO
    concurrency: int = 3


class ProductScraperRequest(BaseModel):
    platform: str
    shop_url: str
    max_products: int = 50
    extract_fields: list[str] = Field(
        default=["title", "price", "rating", "reviews_count"]
    )


class ReviewScraperRequest(BaseModel):
    platform: str
    product_url: str
    max_pages: int = 5
    language: str = "en"


class PriceMonitorRequest(BaseModel):
    platform: str
    product_urls: list[str]
    interval_seconds: int = 3600


class ScraperConfigUpdate(BaseModel):
    strategy: Optional[ScraperStrategy] = None
    concurrency: Optional[int] = None
    timeout: Optional[int] = None
    stealth_mode: Optional[bool] = None
    cache_enabled: Optional[bool] = None
