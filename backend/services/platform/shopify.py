"""
Shopify 平台适配器

支持 Shopify Admin REST API (2024-01) + OAuth 2.0 认证。
参考: https://shopify.dev/docs/api/admin-rest
"""
import os
import time
from datetime import datetime, timedelta
from typing import Optional

import httpx
from loguru import logger

from services.platform.base import PlatformConfig, PlatformAdapter, PlatformUnavailableError

SHOPIFY_ADMIN_API_VERSION = "2024-01"
SHOPIFY_AUTH_URL = "https://{shop}.myshopify.com/admin/oauth/authorize"
SHOPIFY_TOKEN_URL = "https://{shop}.myshopify.com/admin/oauth/access_token"


class ShopifyAdapter(PlatformAdapter):
    supported_methods = frozenset(['get_orders', 'get_products', 'get_inventory', 'update_listing', 'update_price'])
    def __init__(self, config: PlatformConfig):
        super().__init__(config)
        self._shop_domain = self.config.shop_id or os.environ.get("SHOPIFY_SHOP_DOMAIN", "")
        self._access_token = self.config.access_token or os.environ.get("SHOPIFY_ACCESS_TOKEN", "")
        self._api_key = self.config.app_key or os.environ.get("SHOPIFY_API_KEY", "")
        self._api_secret = self.config.app_secret or os.environ.get("SHOPIFY_API_SECRET", "")
        self._base_url = f"https://{self._shop_domain}.myshopify.com/admin/api/{SHOPIFY_ADMIN_API_VERSION}" if self._shop_domain else ""
        self._client = httpx.AsyncClient(timeout=30.0)

    @property
    def platform_name(self) -> str:
        return "shopify"

    def _has_credentials(self) -> bool:
        return bool(self._shop_domain and self._access_token)

    async def aclose(self):
        """关闭 httpx.AsyncClient，释放连接资源"""
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    def _headers(self) -> dict:
        return {
            "X-Shopify-Access-Token": self._access_token,
            "Content-Type": "application/json",
        }

    async def _api_call(self, method: str, path: str, params: dict = None, json_body: dict = None, _retry_count: int = 0) -> dict:
        if not self._base_url:
            return {"error": "no_shop_domain", "message": "Shopify shop domain not configured"}

        url = f"{self._base_url}{path}"
        try:
            if method == "GET":
                resp = await self._client.get(url, headers=self._headers(), params=params)
            elif method == "POST":
                resp = await self._client.post(url, headers=self._headers(), json=json_body)
            elif method == "PUT":
                resp = await self._client.put(url, headers=self._headers(), json=json_body)
            else:
                resp = await self._client.request(method, url, headers=self._headers(), json=json_body)

            if resp.status_code == 429:
                if _retry_count >= 3:
                    logger.warning(f"Shopify rate limited, max retries ({_retry_count}) exceeded")
                    return {"error": "rate_limited", "message": "Shopify API rate limit exceeded after 3 retries"}
                retry_after = float(resp.headers.get("Retry-After", "2"))
                logger.warning(f"Shopify rate limited, retry after {retry_after}s (attempt {_retry_count + 1}/3)")
                await asyncio_sleep(retry_after)
                return await self._api_call(method, path, params, json_body, _retry_count=_retry_count + 1)

            data = resp.json()
            if resp.status_code >= 400:
                errors = data.get("errors", data)
                logger.warning(f"Shopify API error on {path}: status={resp.status_code}, errors={errors}")
                return {"error": f"http_{resp.status_code}", "message": str(errors)}
            return data
        except Exception as e:
            logger.error(f"Shopify API call failed: {method} {path} - {e}")
            return {"error": "request_failed", "message": str(e)}

    # ── OAuth ──────────────────────────────────────────────

    async def get_auth_url(self, redirect_uri: str = "") -> str:
        if not self._api_key or not self._shop_domain:
            logger.warning("Shopify API key or shop domain not configured")
            return ""
        scopes = "read_products,write_products,read_orders,write_orders,read_inventory,write_inventory"
        return (
            f"https://{self._shop_domain}.myshopify.com/admin/oauth/authorize"
            f"?client_id={self._api_key}"
            f"&scope={scopes}"
            f"&redirect_uri={redirect_uri}"
            f"&response_type=code"
        )

    async def exchange_token(self, code: str, redirect_uri: str = "") -> dict:
        if not self._api_key or not self._api_secret or not self._shop_domain:
            logger.warning("Shopify credentials not configured, cannot exchange token")
            return {"access_token": "", "scope": "", "expires_in": 0}
        try:
            url = f"https://{self._shop_domain}.myshopify.com/admin/oauth/access_token"
            body = {
                "client_id": self._api_key,
                "client_secret": self._api_secret,
                "code": code,
            }
            if redirect_uri:
                body["redirect_uri"] = redirect_uri
            resp = await self._client.post(url, json=body)
            data = resp.json()
            if "access_token" in data:
                self._access_token = data["access_token"]
                self.config.access_token = self._access_token
                return data
            logger.warning(f"Shopify token exchange failed: {data}")
            return {"access_token": "", "scope": "", "error": data.get("error", "unknown")}
        except Exception as e:
            logger.error(f"Shopify token exchange error: {e}")
            return {"access_token": "", "scope": "", "error": str(e)}

    async def refresh_access_token(self) -> dict:
        # Shopify offline access tokens don't expire, online tokens refresh via re-auth
        logger.info("Shopify offline access tokens do not expire. Re-auth required for online tokens.")
        return {"access_token": self._access_token, "expires_in": 0}

    # ── Health Check ───────────────────────────────────────

    async def health_check(self) -> dict:
        if not self._has_credentials():
            return {"platform": self.platform_name, "status": "disconnected", "connected": False}
        try:
            result = await self._api_call("GET", "/shop.json")
            if "shop" in result:
                shop = result["shop"]
                return {
                    "platform": self.platform_name,
                    "status": "connected",
                    "connected": True,
                    "shop_name": shop.get("name", ""),
                    "domain": shop.get("domain", ""),
                    "currency": shop.get("currency", ""),
                }
            return {"platform": self.platform_name, "status": "error", "connected": False, "message": result.get("error", "")}
        except Exception as e:
            return {"platform": self.platform_name, "status": "error", "connected": False, "message": str(e)}

    # ── Products ───────────────────────────────────────────

    def _unavailable_products(self, limit: int = 50) -> list[dict]:
        raise PlatformUnavailableError("shopify 的 products 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_products(self, limit: int = 50) -> list[dict]:
        if not self._has_credentials():
            logger.warning("Shopify API not connected, product data unavailable")
            return self._unavailable_products(limit)
        try:
            result = await self._api_call("GET", "/products.json", params={"limit": min(limit, 250), "status": "active"})
            if "error" in result:
                logger.warning(f"Shopify get_products failed: {result.get('message')}, data unavailable")
                return self._unavailable_products(limit)

            products_raw = result.get("products", [])
            products = []
            for p in products_raw:
                variants = p.get("variants", [{}])
                first_variant = variants[0] if variants else {}
                images = p.get("images", [])
                products.append({
                    "product_id": str(p.get("id", "")),
                    "platform": "shopify",
                    "name": p.get("title", ""),
                    "sku": first_variant.get("sku", ""),
                    "price": float(first_variant.get("price", 0)),
                    "cost": float(first_variant.get("cost", 0)),
                    "category": p.get("product_type", ""),
                    "status": p.get("status", "active"),
                    "stock": sum(v.get("inventory_quantity", 0) for v in variants),
                    "images": [img.get("src", "") for img in images[:3]],
                    "vendor": p.get("vendor", ""),
                    "created_at": p.get("created_at", ""),
                })
            return products
        except Exception as e:
            logger.error(f"Shopify get_products error: {e}, data unavailable")
            return self._unavailable_products(limit)

    # ── Orders ─────────────────────────────────────────────

    def _unavailable_orders(self, limit: int = 50) -> list[dict]:
        raise PlatformUnavailableError("shopify 的 orders 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_orders(self, start_date: str = None, end_date: str = None, status: str = None, limit: int = 50) -> list[dict]:
        if not self._has_credentials():
            logger.warning("Shopify API not connected, order data unavailable")
            return self._unavailable_orders(limit)
        try:
            params = {"limit": min(limit, 250), "status": status or "any"}
            if start_date:
                params["created_at_min"] = f"{start_date}T00:00:00Z"
            if end_date:
                params["created_at_max"] = f"{end_date}T23:59:59Z"

            result = await self._api_call("GET", "/orders.json", params=params)
            if "error" in result:
                logger.warning(f"Shopify get_orders failed: {result.get('message')}, data unavailable")
                return self._unavailable_orders(limit)

            orders_raw = result.get("orders", [])
            orders = []
            for o in orders_raw:
                line_items = o.get("line_items", [])
                items = [
                    {
                        "sku": li.get("sku", ""),
                        "quantity": li.get("quantity", 0),
                        "title": li.get("title", ""),
                    }
                    for li in line_items
                ]
                customer = o.get("customer", {}) or {}
                orders.append({
                    "order_id": str(o.get("id", "")),
                    "platform": "shopify",
                    "status": o.get("fulfillment_status") or "unfulfilled",
                    "total": float(o.get("total_price", 0)),
                    "currency": o.get("currency", "USD"),
                    "items": items,
                    "customer": customer.get("email", ""),
                    "created_at": o.get("created_at", ""),
                    "updated_at": o.get("updated_at", ""),
                })
            return orders
        except Exception as e:
            logger.error(f"Shopify get_orders error: {e}, data unavailable")
            return self._unavailable_orders(limit)

    # ── Inventory ──────────────────────────────────────────

    def _unavailable_inventory(self, skus: list[str] = None) -> list[dict]:
        raise PlatformUnavailableError("shopify 的 inventory 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_inventory(self, skus: list[str] = None) -> list[dict]:
        if not self._has_credentials():
            logger.warning("Shopify API not connected, inventory data unavailable")
            return self._unavailable_inventory(skus)
        try:
            params = {"limit": 250}
            if skus:
                params["sku"] = ",".join(skus)

            result = await self._api_call("GET", "/inventory_items.json", params=params)
            if "error" in result:
                logger.warning(f"Shopify get_inventory failed: {result.get('message')}, data unavailable")
                return self._unavailable_inventory(skus)

            items_raw = result.get("inventory_items", [])
            # 批量查询所有 inventory levels，避免 N+1 调用
            all_item_ids = [str(item.get("id", "")) for item in items_raw if item.get("id")]
            levels_by_item = {}
            if all_item_ids:
                inv_result = await self._api_call("GET", "/inventory_levels.json", params={
                    "inventory_item_ids": ",".join(all_item_ids),
                })
                for level in inv_result.get("inventory_levels", []):
                    item_id = str(level.get("inventory_item_id", ""))
                    levels_by_item.setdefault(item_id, 0)
                    levels_by_item[item_id] += level.get("available", 0)

            inventory = []
            for item in items_raw:
                sku = item.get("sku", str(item.get("id", "")))
                available = levels_by_item.get(str(item.get("id", "")), 0)

                inventory.append({
                    "sku": sku,
                    "platform": "shopify",
                    "product_name": item.get("title", sku),
                    "quantity": available,
                    "reorder_point": 20,
                    "warehouse": "US-West",
                    "status": "ok" if available > 20 else "low_stock",
                    "cost": float(item.get("cost", 0)),
                    "updated_at": datetime.utcnow().isoformat(),
                })
            return inventory
        except Exception as e:
            logger.error(f"Shopify get_inventory error: {e}, data unavailable")
            return self._unavailable_inventory(skus)

    # ── Ad Campaigns (Stub - Shopify doesn't have native ads API) ──

    async def get_ad_campaigns(self, status: str = None) -> list[dict]:
        raise PlatformUnavailableError("shopify 的 get_ad_campaigns 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_ad_metrics(self, campaign_ids: list[str] = None, start_date: str = None, end_date: str = None) -> list[dict]:
        raise PlatformUnavailableError("shopify 的 get_ad_metrics 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    # ── Reviews ────────────────────────────────────────────

    def _unavailable_reviews(self, product_id: str = None, limit: int = 50) -> list[dict]:
        raise PlatformUnavailableError("shopify 的 reviews 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_reviews(self, product_id: str = None, limit: int = 50) -> list[dict]:
        raise PlatformUnavailableError("shopify 的 get_reviews 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def reply_review(self, review_id: str, reply_text: str) -> bool:
        raise PlatformUnavailableError("shopify 的 reply_review 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    # ── Listing & Price Updates ────────────────────────────

    async def update_listing(self, product_id: str, data: dict) -> bool:
        if not self._has_credentials():
            logger.warning("Shopify API not connected, cannot update listing")
            logger.info(f"Would update listing {product_id} on shopify with: {list(data.keys())}")
            return False
        try:
            result = await self._api_call("PUT", f"/products/{product_id}.json", json_body={"product": data})
            if "error" not in result:
                return True
            logger.warning(f"Shopify update_listing failed: {result.get('message')}")
            return False
        except Exception as e:
            logger.error(f"Shopify update_listing error: {e}")
            return False

    async def update_price(self, product_id: str, price: float) -> bool:
        if not self._has_credentials():
            logger.warning("Shopify API not connected, cannot update price")
            logger.info(f"Would update price for {product_id} on shopify to {price}")
            return False
        try:
            # First get the product to find the first variant ID
            product_result = await self._api_call("GET", f"/products/{product_id}.json")
            if "error" in product_result:
                logger.warning(f"Shopify get product for price update failed: {product_result.get('message')}")
                return False

            variants = product_result.get("product", {}).get("variants", [])
            if not variants:
                logger.warning(f"No variants found for product {product_id}")
                return False

            variant_id = variants[0].get("id")
            if not variant_id:
                logger.warning(f"No variant ID found for product {product_id}")
                return False
            result = await self._api_call("PUT", f"/variants/{variant_id}.json", json_body={
                "variant": {"id": variant_id, "price": str(price)},
            })
            if "error" not in result:
                return True
            logger.warning(f"Shopify update_price failed: {result.get('message')}")
            return False
        except Exception as e:
            logger.error(f"Shopify update_price error: {e}")
            return False


async def asyncio_sleep(seconds: float):
    import asyncio
    await asyncio.sleep(seconds)
