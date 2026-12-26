import hashlib
import hmac
import json
import os
import time
from datetime import datetime, timedelta

import httpx
from loguru import logger

from services.platform.base import PlatformConfig, PlatformAdapter, PlatformUnavailableError

SHOPEE_API_BASE = "https://partner.shopeemobile.com"
SHOPEE_SANDBOX_BASE = "https://partner.test-stable.shopeemobile.com"


class ShopeeAdapter(PlatformAdapter):
    supported_methods = frozenset(['get_orders', 'get_products', 'get_inventory', 'update_listing', 'update_price', 'get_reviews', 'reply_review'])
    def __init__(self, config: PlatformConfig):
        super().__init__(config)
        self._partner_id = int(self.config.app_key or "0")
        self._partner_key = self.config.app_secret or ""
        self._shop_id = int(self.config.shop_id or "0")
        self._access_token = self.config.access_token or ""
        self._refresh_token = self.config.refresh_token or ""
        self._base_url = os.environ.get("SHOPEE_API_BASE_URL", SHOPEE_API_BASE)
        self._client = httpx.AsyncClient(timeout=30.0)

    @property
    def platform_name(self) -> str:
        return "shopee"

    def _has_credentials(self) -> bool:
        return bool(self._partner_id and self._partner_key)

    def _sign(self, path: str, timestamp: int, access_token: str = "", shop_id: int = 0) -> str:
        base = f"{self._partner_id}{path}{timestamp}"
        if access_token:
            base += access_token
        if shop_id:
            base += str(shop_id)
        return hmac.new(
            self._partner_key.encode(), base.encode(), hashlib.sha256
        ).hexdigest()

    def _common_params(self, path: str) -> dict:
        timestamp = int(time.time())
        sign = self._sign(path, timestamp, self._access_token, self._shop_id)
        return {
            "partner_id": self._partner_id,
            "timestamp": timestamp,
            "sign": sign,
            "access_token": self._access_token,
            "shop_id": self._shop_id,
        }

    async def _api_call(self, method: str, path: str, params: dict = None, json_body: dict = None) -> dict:
        url = f"{self._base_url}{path}"
        common = self._common_params(path)
        if method == "GET":
            if params:
                common.update(params)
            resp = await self._client.get(url, params=common)
        else:
            resp = await self._client.post(url, params=common, json=json_body or {})
        data = resp.json()
        if data.get("error"):
            logger.warning(f"Shopee API error on {path}: error={data.get('error')}, message={data.get('message')}")
        return data

    async def check_connection(self) -> dict:
        if not self._has_credentials():
            return {
                "platform": self.platform_name,
                "connected": False,
                "status": "disconnected",
                "message": "No credentials configured",
            }
        try:
            result = await self._api_call("GET", "/api/v2/shop/get_shop_info")
            if result.get("error") == 0 or result.get("response"):
                shop_info = result.get("response", {})
                return {
                    "platform": self.platform_name,
                    "connected": True,
                    "status": "connected",
                    "shop_name": shop_info.get("shop_name", ""),
                    "region": shop_info.get("region", ""),
                }
            return {
                "platform": self.platform_name,
                "connected": False,
                "status": "error",
                "message": f"API error: {result.get('message', result.get('error', 'unknown'))}",
            }
        except Exception as e:
            return {
                "platform": self.platform_name,
                "connected": False,
                "status": "error",
                "message": str(e),
            }

    async def health_check(self) -> dict:
        connected = bool(self._access_token and self._shop_id)
        return {
            "platform": self.platform_name,
            "status": "connected" if connected else "disconnected",
            "connected": connected,
        }

    async def get_auth_url(self, redirect_uri: str = "") -> str:
        if not self._has_credentials():
            logger.warning("Shopee credentials not configured, returning placeholder auth URL")
            return f"{self._base_url}/api/v2/shop/auth_partner?partner_id={self._partner_id}&redirect={redirect_uri}"
        path = "/api/v2/shop/auth_partner"
        timestamp = int(time.time())
        sign = self._sign(path, timestamp)
        return f"{self._base_url}{path}?partner_id={self._partner_id}&redirect={redirect_uri}&sign={sign}&timestamp={timestamp}"

    async def exchange_token(self, code: str, redirect_uri: str = "") -> dict:
        if not self._has_credentials():
            logger.warning("Shopee credentials not configured, cannot exchange token")
            return {"access_token": "", "refresh_token": "", "expires_in": 0}
        try:
            path = "/api/v2/auth/token/get"
            timestamp = int(time.time())
            sign = self._sign(path, timestamp)
            url = f"{self._base_url}{path}"
            body = {
                "partner_id": self._partner_id,
                "code": code,
                "shop_id": self._shop_id,
                "sign": sign,
                "timestamp": timestamp,
            }
            if redirect_uri:
                body["redirect_uri"] = redirect_uri
            resp = await self._client.post(url, json=body)
            data = resp.json()
            if data.get("error") == 0 or data.get("response"):
                token_data = data.get("response", {})
                self._access_token = token_data.get("access_token", "")
                self._refresh_token = token_data.get("refresh_token", "")
                self.config.access_token = self._access_token
                self.config.refresh_token = self._refresh_token
                return token_data
            logger.warning(f"Shopee token exchange failed: {data.get('message', data.get('error'))}")
            return {"access_token": "", "refresh_token": "", "expires_in": 0, "error": data.get("error"), "message": data.get("message", "")}
        except Exception as e:
            logger.error(f"Shopee token exchange error: {e}")
            return {"access_token": "", "refresh_token": "", "expires_in": 0, "error": str(e)}

    async def refresh_access_token(self) -> dict:
        if not self._has_credentials() or not self._refresh_token:
            logger.warning("Shopee credentials or refresh_token not configured")
            return {"access_token": "", "expires_in": 0}
        try:
            path = "/api/v2/auth/access_token/get"
            timestamp = int(time.time())
            sign = self._sign(path, timestamp, self._access_token, self._shop_id)
            url = f"{self._base_url}{path}"
            body = {
                "partner_id": self._partner_id,
                "refresh_token": self._refresh_token,
                "shop_id": self._shop_id,
                "sign": sign,
                "timestamp": timestamp,
            }
            resp = await self._client.post(url, json=body)
            data = resp.json()
            if data.get("error") == 0 or data.get("response"):
                token_data = data.get("response", {})
                self._access_token = token_data.get("access_token", "")
                self._refresh_token = token_data.get("refresh_token", "")
                self.config.access_token = self._access_token
                self.config.refresh_token = self._refresh_token
                return token_data
            logger.warning(f"Shopee token refresh failed: {data.get('message', data.get('error'))}")
            return {"access_token": "", "expires_in": 0, "error": data.get("error"), "message": data.get("message", "")}
        except Exception as e:
            logger.error(f"Shopee token refresh error: {e}")
            return {"access_token": "", "expires_in": 0, "error": str(e)}

    def _unavailable_products(self, limit: int = 50) -> list[dict]:
        raise PlatformUnavailableError("shopee 的 products 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_products(self, limit: int = 50) -> list[dict]:
        if not self._has_credentials() or not self._access_token:
            logger.warning("Shopee API not connected, product data unavailable")
            return self._unavailable_products(limit)
        try:
            list_result = await self._api_call("GET", "/api/v2/product/get_item_list", params={
                "offset": 0,
                "page_size": min(limit, 50),
                "item_status": "NORMAL",
            })
            if list_result.get("error") and list_result.get("error") != 0:
                logger.warning(f"Shopee get_item_list failed: {list_result.get('message')}, data unavailable")
                return self._unavailable_products(limit)

            item_list = list_result.get("response", {}).get("item", [])
            if not item_list:
                return []

            item_ids = [item.get("item_id") for item in item_list if item.get("item_id")]
            if not item_ids:
                return []

            detail_result = await self._api_call("POST", "/api/v2/product/get_item_base_info", json_body={
                "item_id_list": item_ids,
            })
            if detail_result.get("error") and detail_result.get("error") != 0:
                logger.warning(f"Shopee get_item_base_info failed: {detail_result.get('message')}, data unavailable")
                return self._unavailable_products(limit)

            items = detail_result.get("response", {}).get("item_list", [])
            products = []
            for item in items:
                price_info = item.get("price_info", [{}])
                original_price = price_info[0].get("original_price", 0) if price_info else 0
                products.append({
                    "product_id": str(item.get("item_id", "")),
                    "platform": "shopee",
                    "name": item.get("item_name", ""),
                    "sku": item.get("item_sku", ""),
                    "price": original_price / 100000 if original_price else 0,
                    "category": item.get("category_path", ""),
                    "status": item.get("item_status", ""),
                    "stock": item.get("stock_info", {}).get("normal_stock", 0) if isinstance(item.get("stock_info"), dict) else 0,
                    "images": item.get("image", {}).get("image_url_list", []) if isinstance(item.get("image"), dict) else [],
                    "created_at": datetime.utcnow().isoformat(),
                })
            return products
        except Exception as e:
            logger.error(f"Shopee get_products error: {e}, data unavailable")
            return self._unavailable_products(limit)

    def _unavailable_orders(self, limit: int = 50) -> list[dict]:
        raise PlatformUnavailableError("shopee 的 orders 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_orders(self, start_date: str = None, end_date: str = None, status: str = None, limit: int = 50) -> list[dict]:
        if not self._has_credentials() or not self._access_token:
            logger.warning("Shopee API not connected, order data unavailable")
            return self._unavailable_orders(limit)
        try:
            now = int(time.time())
            time_from = now - 30 * 24 * 3600
            time_to = now
            if start_date:
                time_from = int(datetime.fromisoformat(start_date).timestamp())
            if end_date:
                time_to = int(datetime.fromisoformat(end_date).timestamp())

            list_result = await self._api_call("GET", "/api/v2/order/get_order_list", params={
                "time_range_field": "create_time",
                "time_from": time_from,
                "time_to": time_to,
                "page_size": min(limit, 50),
                "order_status": status or "ALL",
            })
            if list_result.get("error") and list_result.get("error") != 0:
                logger.warning(f"Shopee get_order_list failed: {list_result.get('message')}, data unavailable")
                return self._unavailable_orders(limit)

            order_list = list_result.get("response", {}).get("order_list", [])
            if not order_list:
                return []

            order_sn_list = [o.get("order_sn") for o in order_list if o.get("order_sn")]
            if not order_sn_list:
                return []

            detail_result = await self._api_call("POST", "/api/v2/order/get_order_detail", json_body={
                "order_sn_list": order_sn_list,
            })
            if detail_result.get("error") and detail_result.get("error") != 0:
                logger.warning(f"Shopee get_order_detail failed: {detail_result.get('message')}, data unavailable")
                return self._unavailable_orders(limit)

            orders = detail_result.get("response", {}).get("order_list", [])
            result = []
            for o in orders:
                items = o.get("item_list", [{}])
                first_item = items[0] if items else {}
                payment_info = o.get("payment_method", "")
                result.append({
                    "order_id": o.get("order_sn", ""),
                    "platform": "shopee",
                    "customer_id": o.get("buyer_user_id", ""),
                    "product_name": first_item.get("item_name", ""),
                    "quantity": first_item.get("model_quantity_purchased", 1),
                    "total_amount": o.get("total_amount", 0) / 100000 if o.get("total_amount") else 0,
                    "currency": o.get("currency", "SGD"),
                    "status": o.get("order_status", ""),
                    "order_date": datetime.fromtimestamp(o.get("create_time", 0)).isoformat() if o.get("create_time") else "",
                })
            return result
        except Exception as e:
            logger.error(f"Shopee get_orders error: {e}, data unavailable")
            return self._unavailable_orders(limit)

    def _unavailable_inventory(self, skus: list[str] = None) -> list[dict]:
        raise PlatformUnavailableError("shopee 的 inventory 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_inventory(self, skus: list[str] = None) -> list[dict]:
        if not self._has_credentials() or not self._access_token:
            logger.warning("Shopee API not connected, inventory data unavailable")
            return self._unavailable_inventory(skus)
        try:
            result = await self._api_call("GET", "/api/v2/product/get_item_list", params={
                "offset": 0,
                "page_size": 50,
                "item_status": "NORMAL",
            })
            if result.get("error") and result.get("error") != 0:
                logger.warning(f"Shopee get_stock failed: {result.get('message')}, data unavailable")
                return self._unavailable_inventory(skus)

            item_list = result.get("response", {}).get("item", [])
            if not item_list:
                return []

            item_ids = [item.get("item_id") for item in item_list if item.get("item_id")]
            if not item_ids:
                return []

            detail_result = await self._api_call("POST", "/api/v2/product/get_item_base_info", json_body={
                "item_id_list": item_ids,
            })
            if detail_result.get("error") and detail_result.get("error") != 0:
                return self._unavailable_inventory(skus)

            items = detail_result.get("response", {}).get("item_list", [])
            inventory = []
            for item in items:
                stock_info = item.get("stock_info", {})
                normal_stock = stock_info.get("normal_stock", 0) if isinstance(stock_info, dict) else 0
                inventory.append({
                    "sku": item.get("item_sku", str(item.get("item_id", ""))),
                    "platform": "shopee",
                    "product_name": item.get("item_name", ""),
                    "quantity": normal_stock,
                    "reorder_point": 15,
                    "warehouse": "SG-West",
                    "status": "ok" if normal_stock > 15 else "low_stock",
                    "updated_at": datetime.utcnow().isoformat(),
                })
            return inventory
        except Exception as e:
            logger.error(f"Shopee get_inventory error: {e}, data unavailable")
            return self._unavailable_inventory(skus)

    def _unavailable_reviews(self, product_id: str = None, limit: int = 50) -> list[dict]:
        raise PlatformUnavailableError("shopee 的 reviews 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_reviews(self, product_id: str = None, limit: int = 50) -> list[dict]:
        if not self._has_credentials() or not self._access_token:
            logger.warning("Shopee API not connected, returning stub review data")
            return self._unavailable_reviews(product_id, limit)
        try:
            params = {
                "page_size": min(limit, 50),
            }
            if product_id:
                params["item_id"] = int(product_id) if product_id.isdigit() else product_id

            result = await self._api_call("GET", "/api/v2/comment/get_comment_list", params=params)
            if result.get("error") and result.get("error") != 0:
                logger.warning(f"Shopee get_comment_list failed: {result.get('message')}, data unavailable")
                return self._unavailable_reviews(product_id, limit)

            comments = result.get("response", {}).get("comment_list", [])
            reviews = []
            for c in comments:
                reviews.append({
                    "review_id": str(c.get("comment_id", "")),
                    "platform": "shopee",
                    "product_id": str(c.get("item_id", product_id or "")),
                    "author": c.get("user_name", ""),
                    "content": c.get("comment", ""),
                    "rating": c.get("rating_star", 0),
                    "sentiment": "positive" if c.get("rating_star", 0) >= 4 else ("neutral" if c.get("rating_star", 0) >= 3 else "negative"),
                    "replied": bool(c.get("reply_comment_id")),
                    "timestamp": datetime.fromtimestamp(c.get("ctime", 0)).isoformat() if c.get("ctime") else "",
                })
            return reviews
        except Exception as e:
            logger.error(f"Shopee get_reviews error: {e}, data unavailable")
            return self._unavailable_reviews(product_id, limit)

    async def reply_review(self, review_id: str, reply_text: str) -> bool:
        if not self._has_credentials() or not self._access_token:
            logger.warning("Shopee API not connected, cannot reply to review")
            logger.info(f"Would reply to review {review_id} on shopee: {reply_text[:50]}")
            return False
        try:
            result = await self._api_call("POST", "/api/v2/comment/reply_comment", json_body={
                "comment_id": int(review_id) if review_id.isdigit() else review_id,
                "comment": reply_text,
            })
            if result.get("error") == 0 or result.get("response"):
                return True
            logger.warning(f"Shopee reply_comment failed: {result.get('message')}")
            return False
        except Exception as e:
            logger.error(f"Shopee reply_review error: {e}")
            return False

    async def get_ad_campaigns(self, status: str = None) -> list[dict]:
        raise PlatformUnavailableError("shopee 的 get_ad_campaigns 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_ad_metrics(self, campaign_ids: list[str] = None, start_date: str = None, end_date: str = None) -> list[dict]:
        raise PlatformUnavailableError("shopee 的 get_ad_metrics 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def update_listing(self, product_id: str, data: dict) -> bool:
        if not self._has_credentials() or not self._access_token:
            logger.warning("Shopee API not connected, cannot update listing")
            logger.info(f"Would update listing {product_id} on shopee with: {list(data.keys())}")
            return False
        try:
            result = await self._api_call("POST", "/api/v2/product/update_item", json_body={
                "item_id": int(product_id) if product_id.isdigit() else product_id,
                **data,
            })
            if result.get("error") == 0 or result.get("response"):
                return True
            logger.warning(f"Shopee update_item failed: {result.get('message')}")
            return False
        except Exception as e:
            logger.error(f"Shopee update_listing error: {e}")
            return False

    async def update_price(self, product_id: str, price: float) -> bool:
        if not self._has_credentials() or not self._access_token:
            logger.warning("Shopee API not connected, cannot update price")
            logger.info(f"Would update price for {product_id} on shopee to {price}")
            return False
        try:
            result = await self._api_call("POST", "/api/v2/product/update_price", json_body={
                "item_id": int(product_id) if product_id.isdigit() else product_id,
                "price_list": [{"original_price": int(price * 100000)}],
            })
            if result.get("error") == 0 or result.get("response"):
                return True
            logger.warning(f"Shopee update_price failed: {result.get('message')}")
            return False
        except Exception as e:
            logger.error(f"Shopee update_price error: {e}")
            return False
