from abc import ABC, abstractmethod
from typing import Optional
from pydantic import BaseModel
from loguru import logger


class PlatformUnavailableError(ValueError):
    """The connector cannot supply verified data; never substitute sample records."""


class PlatformConfig(BaseModel):
    platform: str
    app_key: str = ""
    app_secret: str = ""
    access_token: str = ""
    refresh_token: str = ""
    shop_id: str = ""
    region: str = ""


class PlatformAdapter(ABC):
    supported_methods: frozenset[str] = frozenset()

    def capabilities(self) -> dict:
        methods = ("get_orders", "get_products", "get_inventory", "get_reviews", "get_ad_campaigns",
                   "get_ad_metrics", "reply_review", "update_listing", "update_price")
        return {method: {"implemented": method in self.supported_methods,
                         "note": "接口已实现，需连接并验证权限" if method in self.supported_methods else "未接入，请人工处理或导入数据"}
                for method in methods}

    def __init__(self, config: PlatformConfig):
        self.config = config
        self._client = None

    @property
    @abstractmethod
    def platform_name(self) -> str: ...

    @abstractmethod
    async def get_orders(self, start_date: str = None, end_date: str = None, status: str = None, limit: int = 50) -> list[dict]: ...

    @abstractmethod
    async def get_products(self, limit: int = 50) -> list[dict]: ...

    @abstractmethod
    async def get_inventory(self, skus: list[str] = None) -> list[dict]: ...

    @abstractmethod
    async def get_ad_campaigns(self, status: str = None) -> list[dict]: ...

    @abstractmethod
    async def get_ad_metrics(self, campaign_ids: list[str] = None, start_date: str = None, end_date: str = None) -> list[dict]: ...

    @abstractmethod
    async def get_reviews(self, product_id: str = None, limit: int = 50) -> list[dict]: ...

    @abstractmethod
    async def reply_review(self, review_id: str, reply_text: str) -> bool: ...

    @abstractmethod
    async def update_listing(self, product_id: str, data: dict) -> bool: ...

    @abstractmethod
    async def update_price(self, product_id: str, price: float) -> bool: ...

    async def health_check(self) -> dict:
        return {"platform": self.platform_name, "status": "unknown", "connected": False}

    async def get_auth_url(self, redirect_uri: str = "") -> str:
        logger.warning(f"Platform {self.platform_name} OAuth not yet implemented")
        return ""

    async def exchange_token(self, code: str, redirect_uri: str = "") -> dict:
        logger.warning(f"Platform {self.platform_name} token exchange not yet implemented")
        return {}

    async def refresh_access_token(self) -> dict:
        logger.warning(f"Platform {self.platform_name} token refresh not yet implemented")
        return {}
