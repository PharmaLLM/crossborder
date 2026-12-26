"""
Amazon Selling Partner API (SP-API) 适配器

支持 AWS Signature V4 认证 + OAuth 2.0 令牌管理。
参考: https://developer-docs.amazon.com/sp-api/docs

注意: SP-API 需要AWS IAM角色 + Seller Central应用授权，配置较复杂。
本适配器提供完整的认证和API调用框架，未配置或读取失败时明确报错，不返回演示数据。
"""
import hashlib
import hmac
import json
import os
import time
import uuid
from datetime import datetime, timedelta
from typing import Optional

import httpx
from loguru import logger

from services.platform.base import PlatformConfig, PlatformAdapter, PlatformUnavailableError

# SP-API 端点
SP_API_ENDPOINTS = {
    "na": "https://sellingpartnerapi-na.amazon.com",
    "eu": "https://sellingpartnerapi-eu.amazon.com",
    "fe": "https://sellingpartnerapi-fe.amazon.com",
}

AMAZON_AUTH_URL = "https://sellercentral.amazon.com/apps/authorize/consent"
AMAZON_TOKEN_URL = "https://api.amazon.com/auth/o2/token"

# AWS 服务和区域
AWS_SERVICE = "execute-api"
AWS_REGION = "us-east-1"


class AmazonAdapter(PlatformAdapter):
    supported_methods = frozenset(['get_orders', 'get_products', 'get_inventory', 'update_listing', 'update_price'])
    def __init__(self, config: PlatformConfig):
        super().__init__(config)
        self._client_id = self.config.app_key or os.environ.get("AMAZON_CLIENT_ID", "")
        self._client_secret = self.config.app_secret or os.environ.get("AMAZON_CLIENT_SECRET", "")
        self._access_token = self.config.access_token or os.environ.get("AMAZON_ACCESS_TOKEN", "")
        self._refresh_token = self.config.refresh_token or os.environ.get("AMAZON_REFRESH_TOKEN", "")
        self._aws_access_key = os.environ.get("AMAZON_AWS_ACCESS_KEY", "")
        self._aws_secret_key = os.environ.get("AMAZON_AWS_SECRET_KEY", "")
        self._role_arn = os.environ.get("AMAZON_ROLE_ARN", "")
        self._region = self.config.region or os.environ.get("AMAZON_REGION", "na")
        self._base_url = SP_API_ENDPOINTS.get(self._region, SP_API_ENDPOINTS["na"])
        self._client = httpx.AsyncClient(timeout=30.0)
        self._token_expires_at = 0

    @property
    def platform_name(self) -> str:
        return "amazon"

    def _has_credentials(self) -> bool:
        return bool(self._access_token and self._aws_access_key and self._aws_secret_key)

    async def aclose(self):
        """关闭 httpx.AsyncClient，释放连接资源"""
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    # ── OAuth Token Management ─────────────────────────────

    async def get_auth_url(self, redirect_uri: str = "") -> str:
        if not self._client_id:
            logger.warning("Amazon client_id not configured")
            return ""
        state = uuid.uuid4().hex[:16]
        return (
            f"{AMAZON_AUTH_URL}"
            f"?application_id={self._client_id}"
            f"&redirect_uri={redirect_uri}"
            f"&state={state}"
            f"&version=beta"
        )

    async def exchange_token(self, code: str, redirect_uri: str = "") -> dict:
        if not self._client_id or not self._client_secret:
            logger.warning("Amazon OAuth credentials not configured")
            return {"access_token": "", "refresh_token": "", "expires_in": 0}
        try:
            body = {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "client_id": self._client_id,
                "client_secret": self._client_secret,
            }
            resp = await self._client.post(AMAZON_TOKEN_URL, data=body)
            data = resp.json()
            if "access_token" in data:
                self._access_token = data["access_token"]
                self._refresh_token = data.get("refresh_token", "")
                self._token_expires_at = time.time() + data.get("expires_in", 3600)
                self.config.access_token = self._access_token
                self.config.refresh_token = self._refresh_token
                return data
            logger.warning(f"Amazon token exchange failed: {data.get('error', data)}")
            return {"access_token": "", "refresh_token": "", "error": data.get("error", "unknown")}
        except Exception as e:
            logger.error(f"Amazon token exchange error: {e}")
            return {"access_token": "", "refresh_token": "", "error": str(e)}

    async def refresh_access_token(self) -> dict:
        if not self._client_id or not self._client_secret or not self._refresh_token:
            logger.warning("Amazon OAuth credentials or refresh_token not configured")
            return {"access_token": "", "expires_in": 0}
        try:
            body = {
                "grant_type": "refresh_token",
                "refresh_token": self._refresh_token,
                "client_id": self._client_id,
                "client_secret": self._client_secret,
            }
            resp = await self._client.post(AMAZON_TOKEN_URL, data=body)
            data = resp.json()
            if "access_token" in data:
                self._access_token = data["access_token"]
                self._token_expires_at = time.time() + data.get("expires_in", 3600)
                self.config.access_token = self._access_token
                return data
            logger.warning(f"Amazon token refresh failed: {data.get('error', data)}")
            return {"access_token": "", "expires_in": 0, "error": data.get("error", "unknown")}
        except Exception as e:
            logger.error(f"Amazon token refresh error: {e}")
            return {"access_token": "", "expires_in": 0, "error": str(e)}

    async def _ensure_token(self):
        """确保 access_token 有效，过期自动刷新"""
        if self._token_expires_at and time.time() > self._token_expires_at - 60:
            await self.refresh_access_token()

    # ── AWS Signature V4 ───────────────────────────────────

    def _sign_request(self, method: str, path: str, query: str = "",
                      headers: dict = None, body: str = "") -> dict:
        """生成 AWS Signature V4 签名头"""
        now = datetime.utcnow()
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")

        host = self._base_url.replace("https://", "")
        canonical_uri = path
        canonical_querystring = query

        payload_hash = hashlib.sha256(body.encode("utf-8")).hexdigest()

        canonical_headers = (
            f"host:{host}\n"
            f"x-amz-date:{amz_date}\n"
        )
        signed_headers = "host;x-amz-date"

        canonical_request = (
            f"{method}\n{canonical_uri}\n{canonical_querystring}\n"
            f"{canonical_headers}\n{signed_headers}\n{payload_hash}"
        )

        credential_scope = f"{date_stamp}/{AWS_REGION}/{AWS_SERVICE}/aws4_request"
        string_to_sign = (
            f"AWS4-HMAC-SHA256\n{amz_date}\n{credential_scope}\n"
            f"{hashlib.sha256(canonical_request.encode('utf-8')).hexdigest()}"
        )

        def _sign(key: bytes, msg: str) -> bytes:
            return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()

        signing_key = _sign(
            _sign(
                _sign(
                    _sign(f"AWS4{self._aws_secret_key}".encode("utf-8"), date_stamp),
                    AWS_REGION,
                ),
                AWS_SERVICE,
            ),
            "aws4_request",
        )

        signature = hmac.new(
            signing_key, string_to_sign.encode("utf-8"), hashlib.sha256
        ).hexdigest()

        auth_header = (
            f"AWS4-HMAC-SHA256 Credential={self._aws_access_key}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )

        return {
            "host": host,
            "x-amz-date": amz_date,
            "x-amz-content-sha256": payload_hash,
            "Authorization": auth_header,
        }

    async def _api_call(self, method: str, path: str, params: dict = None,
                        json_body: dict = None, restricted_data_token: str = "",
                        _retry_count: int = 0) -> dict:
        """执行 SP-API 请求"""
        if not self._has_credentials():
            return {"error": "not_configured", "message": "Amazon SP-API credentials not configured"}

        await self._ensure_token()

        url = f"{self._base_url}{path}"
        query_string = ""
        if params:
            query_string = "&".join(f"{k}={v}" for k, v in sorted(params.items()))
            url += f"?{query_string}"

        body_str = json.dumps(json_body) if json_body else ""
        sig_headers = self._sign_request(method, path, query_string, body=body_str)

        headers = {
            **sig_headers,
            "x-amz-access-token": restricted_data_token or self._access_token,
            "Content-Type": "application/json",
        }

        try:
            if method == "GET":
                resp = await self._client.get(url, headers=headers)
            elif method == "POST":
                resp = await self._client.post(url, headers=headers, content=body_str)
            elif method == "PUT":
                resp = await self._client.put(url, headers=headers, content=body_str)
            elif method == "PATCH":
                resp = await self._client.patch(url, headers=headers, content=body_str)
            else:
                resp = await self._client.request(method, url, headers=headers, content=body_str)

            if resp.status_code == 429:
                if _retry_count >= 3:
                    logger.warning(f"Amazon SP-API rate limited, max retries ({_retry_count}) exceeded")
                    return {"error": "rate_limited", "message": "Amazon SP-API rate limit exceeded after 3 retries"}
                retry_after = float(resp.headers.get("Retry-After", "2"))
                logger.warning(f"Amazon SP-API rate limited, retry after {retry_after}s (attempt {_retry_count + 1}/3)")
                import asyncio
                await asyncio.sleep(retry_after)
                return await self._api_call(method, path, params, json_body, restricted_data_token, _retry_count=_retry_count + 1)

            data = resp.json()
            if resp.status_code >= 400:
                errors = data.get("errors", [{}])
                error_msg = errors[0].get("message", str(data)) if errors else str(data)
                logger.warning(f"Amazon SP-API error on {path}: status={resp.status_code}, message={error_msg}")
                return {"error": f"http_{resp.status_code}", "message": error_msg}

            return data
        except Exception as e:
            logger.error(f"Amazon SP-API call failed: {method} {path} - {e}")
            return {"error": "request_failed", "message": str(e)}

    # ── Health Check ───────────────────────────────────────

    async def health_check(self) -> dict:
        connected = self._has_credentials()
        if not connected:
            return {"platform": self.platform_name, "status": "disconnected", "connected": False}
        try:
            result = await self._api_call("GET", "/sellers/v1/marketplaceParticipations")
            if "payload" in result or "marketplaceParticipations" in result:
                marketplaces = result.get("payload", result).get("marketplaceParticipations", [])
                return {
                    "platform": self.platform_name,
                    "status": "connected",
                    "connected": True,
                    "marketplaces": [mp.get("marketplace", {}).get("name", "") for mp in marketplaces],
                }
            return {"platform": self.platform_name, "status": "error", "connected": False, "message": result.get("error", "")}
        except Exception as e:
            return {"platform": self.platform_name, "status": "error", "connected": False, "message": str(e)}

    # ── Products (Catalog Items API) ───────────────────────

    def _unavailable_products(self, limit: int = 50) -> list[dict]:
        raise PlatformUnavailableError("amazon 的 products 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_products(self, limit: int = 50) -> list[dict]:
        if not self._has_credentials():
            logger.warning("Amazon SP-API not connected, product data unavailable")
            return self._unavailable_products(limit)
        try:
            result = await self._api_call("GET", "/catalog/2022-04-01/items", params={
                "marketplaceIds": os.environ.get("AMAZON_MARKETPLACE_ID", "ATVPDKIKX0DER"),
                "pageSize": min(limit, 20),
            })
            if "error" in result:
                logger.warning(f"Amazon get_products failed: {result.get('message')}, data unavailable")
                return self._unavailable_products(limit)

            items = result.get("items", [])
            products = []
            for item in items:
                summaries = item.get("summaries", [{}])
                summary = summaries[0] if summaries else {}
                attributes = item.get("attributes", {})

                products.append({
                    "product_id": item.get("asin", ""),
                    "platform": "amazon",
                    "name": attributes.get("item_name", [{}])[0].get("value", "") if attributes.get("item_name") else "",
                    "sku": attributes.get("seller_sku", [{}])[0].get("value", "") if attributes.get("seller_sku") else "",
                    "asin": item.get("asin", ""),
                    "category": summary.get("productType", ""),
                    "status": summary.get("status", [])[0] if summary.get("status") else "active",
                    "created_at": datetime.utcnow().isoformat(),
                })
            return products
        except Exception as e:
            logger.error(f"Amazon get_products error: {e}, data unavailable")
            return self._unavailable_products(limit)

    # ── Orders (Orders API) ────────────────────────────────

    def _unavailable_orders(self, limit: int = 50) -> list[dict]:
        raise PlatformUnavailableError("amazon 的 orders 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_orders(self, start_date: str = None, end_date: str = None,
                         status: str = None, limit: int = 50) -> list[dict]:
        if not self._has_credentials():
            logger.warning("Amazon SP-API not connected, order data unavailable")
            return self._unavailable_orders(limit)
        try:
            now = datetime.utcnow()
            created_after = start_date or (now - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
            params = {
                "MarketplaceIds": os.environ.get("AMAZON_MARKETPLACE_ID", "ATVPDKIKX0DER"),
                "CreatedAfter": created_after,
                "MaxResultsPerPage": min(limit, 100),
            }
            if status:
                params["OrderStatuses"] = status

            result = await self._api_call("GET", "/orders/v0/orders", params=params)
            if "error" in result:
                logger.warning(f"Amazon get_orders failed: {result.get('message')}, data unavailable")
                return self._unavailable_orders(limit)

            orders_raw = result.get("payload", result).get("Orders", [])
            orders = []
            for o in orders_raw:
                order_items = o.get("OrderItems", [])
                items = [
                    {
                        "sku": li.get("SellerSKU", ""),
                        "quantity": li.get("QuantityOrdered", 0),
                        "title": li.get("Title", ""),
                    }
                    for li in order_items
                ]
                orders.append({
                    "order_id": o.get("AmazonOrderId", ""),
                    "platform": "amazon",
                    "status": o.get("OrderStatus", ""),
                    "total": float(o.get("OrderTotal", {}).get("Amount", 0)),
                    "currency": o.get("OrderTotal", {}).get("CurrencyCode", "USD"),
                    "items": items,
                    "customer": o.get("BuyerEmail", ""),
                    "created_at": o.get("PurchaseDate", ""),
                    "updated_at": o.get("LastUpdateDate", ""),
                })
            return orders
        except Exception as e:
            logger.error(f"Amazon get_orders error: {e}, data unavailable")
            return self._unavailable_orders(limit)

    # ── Inventory (FBA Inventory API) ──────────────────────

    def _unavailable_inventory(self, skus: list[str] = None) -> list[dict]:
        raise PlatformUnavailableError("amazon 的 inventory 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_inventory(self, skus: list[str] = None) -> list[dict]:
        if not self._has_credentials():
            logger.warning("Amazon SP-API not connected, inventory data unavailable")
            return self._unavailable_inventory(skus)
        try:
            params = {
                "marketplaceIds": os.environ.get("AMAZON_MARKETPLACE_ID", "ATVPDKIKX0DER"),
            }
            if skus:
                params["sellerSkus"] = ",".join(skus)

            result = await self._api_call("GET", "/fba/inventory/v1/summaries", params=params)
            if "error" in result:
                logger.warning(f"Amazon get_inventory failed: {result.get('message')}, data unavailable")
                return self._unavailable_inventory(skus)

            inventory_raw = result.get("payload", result).get("inventorySummaries", [])
            inventory = []
            for item in inventory_raw:
                quantity = item.get("inventoryDetails", {}).get("fulfillableQuantity", 0)
                inventory.append({
                    "sku": item.get("sellerSku", ""),
                    "platform": "amazon",
                    "product_name": item.get("productName", ""),
                    "asin": item.get("asin", ""),
                    "quantity": quantity,
                    "reorder_point": 20,
                    "warehouse": "FBA",
                    "status": "ok" if quantity > 20 else "low_stock",
                    "fulfillment_channel": item.get("fulfillmentChannel", "FBA"),
                    "updated_at": datetime.utcnow().isoformat(),
                })
            return inventory
        except Exception as e:
            logger.error(f"Amazon get_inventory error: {e}, data unavailable")
            return self._unavailable_inventory(skus)

    # ── Ad Campaigns (Sponsored Products API - via Amazon Ads) ──

    async def get_ad_campaigns(self, status: str = None) -> list[dict]:
        raise PlatformUnavailableError("amazon 的 get_ad_campaigns 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_ad_metrics(self, campaign_ids: list[str] = None,
                             start_date: str = None, end_date: str = None) -> list[dict]:
        raise PlatformUnavailableError("amazon 的 get_ad_metrics 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    # ── Reviews ────────────────────────────────────────────

    def _unavailable_reviews(self, product_id: str = None, limit: int = 50) -> list[dict]:
        raise PlatformUnavailableError("amazon 的 reviews 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def get_reviews(self, product_id: str = None, limit: int = 50) -> list[dict]:
        raise PlatformUnavailableError("amazon 的 get_reviews 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    async def reply_review(self, review_id: str, reply_text: str) -> bool:
        raise PlatformUnavailableError("amazon 的 reply_review 当前未能提供真实结果，请检查接入或改用导入/人工处理")

    # ── Listing & Price Updates ────────────────────────────

    async def update_listing(self, product_id: str, data: dict) -> bool:
        if not self._has_credentials():
            logger.warning("Amazon SP-API not connected, cannot update listing")
            logger.info(f"Would update listing {product_id} on amazon with: {list(data.keys())}")
            return False
        try:
            result = await self._api_call("PATCH", f"/listings/2021-08-01/items/{product_id}", json_body={
                "productType": data.get("product_type", "PRODUCT"),
                "patches": [
                    {"op": "replace", "path": f"/attributes/{key}", "value": [value]}
                    for key, value in data.items()
                    if key not in ("product_type",)
                ],
            }, params={
                "marketplaceIds": os.environ.get("AMAZON_MARKETPLACE_ID", "ATVPDKIKX0DER"),
            })
            if "error" not in result:
                return True
            logger.warning(f"Amazon update_listing failed: {result.get('message')}")
            return False
        except Exception as e:
            logger.error(f"Amazon update_listing error: {e}")
            return False

    async def update_price(self, product_id: str, price: float) -> bool:
        if not self._has_credentials():
            logger.warning("Amazon SP-API not connected, cannot update price")
            logger.info(f"Would update price for {product_id} on amazon to {price}")
            return False
        try:
            result = await self._api_call("PATCH", f"/listings/2021-08-01/items/{product_id}", json_body={
                "productType": "PRODUCT",
                "patches": [
                    {"op": "replace", "path": "/attributes/purchase_price", "value": [{"value": price, "currency_code": "USD"}]},
                ],
            }, params={
                "marketplaceIds": os.environ.get("AMAZON_MARKETPLACE_ID", "ATVPDKIKX0DER"),
            })
            if "error" not in result:
                return True
            logger.warning(f"Amazon update_price failed: {result.get('message')}")
            return False
        except Exception as e:
            logger.error(f"Amazon update_price error: {e}")
            return False
