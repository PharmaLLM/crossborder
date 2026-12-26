from datetime import datetime, timedelta
from loguru import logger

from services.platform.base import PlatformConfig, PlatformAdapter, PlatformUnavailableError

TIKTOK_SHOP_API_BASE = "https://open-api.tiktokglobalshop.com"
TIKTOK_AUTH_URL = "https://services.tiktokshop.com/open/authorize"
TIKTOK_TOKEN_URL = "https://auth.tiktokshoptools.com/api/v2/token/get"


class TikTokAdapter(PlatformAdapter):
    supported_methods = frozenset([])
    @property
    def platform_name(self) -> str:
        return "tiktok"

    async def get_orders(self, start_date: str = None, end_date: str = None, status: str = None, limit: int = 50) -> list[dict]:
        raise PlatformUnavailableError("tiktok 的 get_orders 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_products(self, limit: int = 50) -> list[dict]:
        raise PlatformUnavailableError("tiktok 的 get_products 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_inventory(self, skus: list[str] = None) -> list[dict]:
        raise PlatformUnavailableError("tiktok 的 get_inventory 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_ad_campaigns(self, status: str = None) -> list[dict]:
        raise PlatformUnavailableError("tiktok 的 get_ad_campaigns 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_ad_metrics(self, campaign_ids: list[str] = None, start_date: str = None, end_date: str = None) -> list[dict]:
        raise PlatformUnavailableError("tiktok 的 get_ad_metrics 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_reviews(self, product_id: str = None, limit: int = 50) -> list[dict]:
        raise PlatformUnavailableError("tiktok 的 get_reviews 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def reply_review(self, review_id: str, reply_text: str) -> bool:
        raise PlatformUnavailableError("tiktok 的 reply_review 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def update_listing(self, product_id: str, data: dict) -> bool:
        raise PlatformUnavailableError("tiktok 的 update_listing 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def update_price(self, product_id: str, price: float) -> bool:
        raise PlatformUnavailableError("tiktok 的 update_price 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def health_check(self) -> dict:
        return {"platform": "tiktok", "status": "unsupported", "connected": False, "message": "平台连接尚未实现"}

    async def get_auth_url(self, redirect_uri: str = "") -> str:
        return ""

    async def exchange_token(self, code: str, redirect_uri: str = "") -> dict:
        logger.warning("Platform tiktok token exchange not yet implemented")
        return {"access_token": "", "refresh_token": "", "expires_in": 0}

    async def refresh_access_token(self) -> dict:
        logger.warning("Platform tiktok token refresh not yet implemented")
        return {"access_token": "", "expires_in": 0}
