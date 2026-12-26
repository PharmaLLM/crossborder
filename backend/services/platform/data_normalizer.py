"""
数据标准化中间层

解决不同电商平台字段语义异构问题，将 Amazon SP-API、Shopify、Shopee 等平台的
数据格式统一映射为标准模型，供上层 Agent 和 Skill 统一消费。

统一商品/订单/库存等核心数据模型，解决字段命名差异和数据结构碎片化。
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field
from loguru import logger


# ── 标准数据模型 ──────────────────────────────────────────

class StandardProduct(BaseModel):
    """统一商品模型"""
    product_id: str
    platform: str
    name: str = ""
    sku: str = ""
    asin: Optional[str] = None  # Amazon 专有
    price: float = 0.0
    cost: float = 0.0
    currency: str = "USD"
    category: str = ""
    status: str = "active"
    stock: int = 0
    images: list[str] = Field(default_factory=list)
    vendor: str = ""
    rating: Optional[float] = None
    reviews_count: Optional[int] = None
    created_at: str = ""


class StandardOrder(BaseModel):
    """统一订单模型"""
    order_id: str
    platform: str
    status: str = ""
    total: float = 0.0
    currency: str = "USD"
    items: list[dict] = Field(default_factory=list)
    customer: str = ""
    created_at: str = ""
    updated_at: str = ""


class StandardInventory(BaseModel):
    """统一库存模型"""
    sku: str
    platform: str
    product_name: str = ""
    quantity: int = 0
    reorder_point: int = 20
    warehouse: str = ""
    status: str = "ok"
    cost: float = 0.0
    updated_at: str = ""


class StandardReview(BaseModel):
    """统一评论模型"""
    review_id: str
    platform: str
    product_id: str = ""
    author: str = ""
    content: str = ""
    rating: int = 0
    sentiment: str = "neutral"
    replied: bool = False
    timestamp: str = ""


class StandardAdCampaign(BaseModel):
    """统一广告活动模型"""
    campaign_id: str
    platform: str
    name: str = ""
    budget: float = 0.0
    status: str = "active"
    start_date: Optional[str] = None
    end_date: Optional[str] = None


class StandardAdMetrics(BaseModel):
    """统一广告指标模型"""
    campaign_id: str
    platform: str
    date: str = ""
    impressions: int = 0
    clicks: int = 0
    spend: float = 0.0
    conversions: int = 0
    revenue: float = 0.0
    acos: float = 0.0
    roas: float = 0.0
    ctr: float = 0.0


# ── 字段映射表 ────────────────────────────────────────────

# Amazon SP-API → 标准模型字段映射
AMAZON_PRODUCT_MAP = {
    "product_id": "asin",          # Amazon 用 ASIN 作为商品标识
    "asin": "asin",
    "name": "item_name",
    "sku": "seller_sku",
    "category": "product_type",
}

AMAZON_ORDER_MAP = {
    "order_id": "AmazonOrderId",
    "status": "OrderStatus",
    "total": ("OrderTotal", "Amount"),
    "currency": ("OrderTotal", "CurrencyCode"),
    "customer": "BuyerEmail",
    "created_at": "PurchaseDate",
    "updated_at": "LastUpdateDate",
}

AMAZON_INVENTORY_MAP = {
    "sku": "sellerSku",
    "product_name": "productName",
    "quantity": ("inventoryDetails", "fulfillableQuantity"),
    "fulfillment_channel": "fulfillmentChannel",
}

# Shopify → 标准模型字段映射
SHOPIFY_PRODUCT_MAP = {
    "product_id": "id",
    "name": "title",
    "sku": ("variants", 0, "sku"),
    "price": ("variants", 0, "price"),
    "cost": ("variants", 0, "cost"),
    "category": "product_type",
    "status": "status",
    "vendor": "vendor",
}

SHOPIFY_ORDER_MAP = {
    "order_id": "id",
    "status": "fulfillment_status",
    "total": "total_price",
    "currency": "currency",
    "customer": ("customer", "email"),
    "created_at": "created_at",
    "updated_at": "updated_at",
}

# Shopee → 标准模型字段映射
SHOPEE_PRODUCT_MAP = {
    "product_id": "item_id",
    "name": "item_name",
    "sku": "item_sku",
    "price": ("price_info", 0, "original_price"),
    "category": "category_path",
    "status": "item_status",
    "stock": ("stock_info", "normal_stock"),
}

SHOPEE_ORDER_MAP = {
    "order_id": "order_sn",
    "customer": "buyer_user_id",
    "total": "total_amount",
    "currency": "currency",
    "status": "order_status",
    "created_at": "create_time",
}


# ── 数据标准化器 ──────────────────────────────────────────

class DataNormalizer:
    """
    跨平台数据标准化器

    将各平台原始数据转换为统一标准模型，解决：
    1. 字段命名差异（如 Amazon 的 ASIN vs Shopify 的 product_id）
    2. 数据结构差异（如 Amazon 嵌套的 OrderTotal vs Shopify 的 total_price）
    3. 数据格式差异（如 Shopee 价格需要除以 100000）
    4. 缺失字段补全（如平台特有的字段在标准模型中为 None）
    """

    # 价格需要缩放的平台（Shopee 价格以分为单位）
    PRICE_SCALE_PLATFORMS = {"shopee": 100000}

    def normalize_product(self, raw: dict, platform: str) -> StandardProduct:
        """将平台原始商品数据标准化"""
        platform = platform.lower()

        if platform == "amazon":
            return self._normalize_amazon_product(raw)
        elif platform == "shopify":
            return self._normalize_shopify_product(raw)
        elif platform == "shopee":
            return self._normalize_shopee_product(raw)
        else:
            # 通用映射：尝试直接匹配
            return StandardProduct(
                product_id=str(raw.get("product_id", raw.get("id", ""))),
                platform=platform,
                name=raw.get("name", raw.get("title", "")),
                sku=raw.get("sku", ""),
                price=float(raw.get("price", 0)),
                cost=float(raw.get("cost", 0)),
                currency=raw.get("currency", "USD"),
                category=raw.get("category", ""),
                status=raw.get("status", "active"),
                stock=int(raw.get("stock", raw.get("quantity", 0))),
                images=raw.get("images", []),
                vendor=raw.get("vendor", ""),
                rating=raw.get("rating"),
                reviews_count=raw.get("reviews_count"),
                created_at=raw.get("created_at", ""),
            )

    def normalize_order(self, raw: dict, platform: str) -> StandardOrder:
        """将平台原始订单数据标准化"""
        platform = platform.lower()

        if platform == "amazon":
            return self._normalize_amazon_order(raw)
        elif platform == "shopify":
            return self._normalize_shopify_order(raw)
        elif platform == "shopee":
            return self._normalize_shopee_order(raw)
        else:
            return StandardOrder(
                order_id=str(raw.get("order_id", raw.get("id", ""))),
                platform=platform,
                status=raw.get("status", ""),
                total=float(raw.get("total", raw.get("total_amount", 0))),
                currency=raw.get("currency", "USD"),
                items=raw.get("items", []),
                customer=raw.get("customer", raw.get("customer_id", "")),
                created_at=raw.get("created_at", raw.get("order_date", "")),
                updated_at=raw.get("updated_at", ""),
            )

    def normalize_inventory(self, raw: dict, platform: str) -> StandardInventory:
        """将平台原始库存数据标准化"""
        platform = platform.lower()

        if platform == "shopee":
            price_scale = self.PRICE_SCALE_PLATFORMS.get(platform, 1)
            # Shopee 不返回 cost，其他字段直接映射
        else:
            price_scale = 1

        return StandardInventory(
            sku=raw.get("sku", ""),
            platform=platform,
            product_name=raw.get("product_name", ""),
            quantity=int(raw.get("quantity") or 0),
            reorder_point=int(raw.get("reorder_point") or 20),
            warehouse=raw.get("warehouse", ""),
            status=raw.get("status", "ok" if int(raw.get("quantity") or 0) > int(raw.get("reorder_point") or 20) else "low_stock"),
            cost=float(raw.get("cost") or 0),
            updated_at=raw.get("updated_at", ""),
        )

    def normalize_review(self, raw: dict, platform: str) -> StandardReview:
        """将平台原始评论数据标准化"""
        platform = platform.lower()
        rating = int(raw.get("rating", raw.get("rating_star", 0)))

        return StandardReview(
            review_id=str(raw.get("review_id", raw.get("comment_id", ""))),
            platform=platform,
            product_id=str(raw.get("product_id", raw.get("item_id", ""))),
            author=raw.get("author", raw.get("user_name", "")),
            content=raw.get("content", raw.get("comment", raw.get("body", ""))),
            rating=rating,
            sentiment="positive" if rating >= 4 else ("neutral" if rating >= 3 else "negative"),
            replied=bool(raw.get("replied", raw.get("reply_comment_id", False))),
            timestamp=raw.get("timestamp", raw.get("created_at", "")),
        )

    def normalize_products(self, raw_list: list[dict], platform: str) -> list[StandardProduct]:
        """批量标准化商品数据"""
        return [self.normalize_product(r, platform) for r in raw_list]

    def normalize_orders(self, raw_list: list[dict], platform: str) -> list[StandardOrder]:
        """批量标准化订单数据"""
        return [self.normalize_order(r, platform) for r in raw_list]

    def normalize_inventory_list(self, raw_list: list[dict], platform: str) -> list[StandardInventory]:
        """批量标准化库存数据"""
        return [self.normalize_inventory(r, platform) for r in raw_list]

    def normalize_reviews(self, raw_list: list[dict], platform: str) -> list[StandardReview]:
        """批量标准化评论数据"""
        return [self.normalize_review(r, platform) for r in raw_list]

    # ── 平台特定标准化 ──────────────────────────────────────

    def _normalize_amazon_product(self, raw: dict) -> StandardProduct:
        return StandardProduct(
            product_id=str(raw.get("product_id", raw.get("asin", ""))),
            platform="amazon",
            name=raw.get("name", ""),
            sku=raw.get("sku", ""),
            asin=raw.get("asin", ""),
            price=float(raw.get("price", 0)),
            cost=float(raw.get("cost", 0)),
            currency="USD",
            category=raw.get("category", ""),
            status=raw.get("status", "active"),
            stock=int(raw.get("stock", 0)),
            rating=raw.get("rating"),
            reviews_count=raw.get("reviews_count"),
            created_at=raw.get("created_at", ""),
        )

    def _normalize_amazon_order(self, raw: dict) -> StandardOrder:
        return StandardOrder(
            order_id=str(raw.get("order_id", "")),
            platform="amazon",
            status=raw.get("status", ""),
            total=float(raw.get("total", 0)),
            currency=raw.get("currency", "USD"),
            items=raw.get("items", []),
            customer=raw.get("customer", ""),
            created_at=raw.get("created_at", ""),
            updated_at=raw.get("updated_at", ""),
        )

    def _normalize_shopify_product(self, raw: dict) -> StandardProduct:
        return StandardProduct(
            product_id=str(raw.get("product_id", "")),
            platform="shopify",
            name=raw.get("name", ""),
            sku=raw.get("sku", ""),
            price=float(raw.get("price", 0)),
            cost=float(raw.get("cost", 0)),
            currency=raw.get("currency", "USD"),
            category=raw.get("category", ""),
            status=raw.get("status", "active"),
            stock=int(raw.get("stock", 0)),
            images=raw.get("images", []),
            vendor=raw.get("vendor", ""),
            created_at=raw.get("created_at", ""),
        )

    def _normalize_shopify_order(self, raw: dict) -> StandardOrder:
        return StandardOrder(
            order_id=str(raw.get("order_id", "")),
            platform="shopify",
            status=raw.get("status", "unfulfilled"),
            total=float(raw.get("total", 0)),
            currency=raw.get("currency", "USD"),
            items=raw.get("items", []),
            customer=raw.get("customer", ""),
            created_at=raw.get("created_at", ""),
            updated_at=raw.get("updated_at", ""),
        )

    def _normalize_shopee_product(self, raw: dict) -> StandardProduct:
        price = float(raw.get("price", 0))
        currency = raw.get("currency", "SGD")
        # 根据货币决定是否缩放：IDR/VND/KRW 等本身面值大，不缩放；其他货币若异常大则缩放
        high_value_currencies = {"IDR", "VND", "KRW", "CLP", "PYG", "UGX"}
        if currency.upper() not in high_value_currencies and price > 100000:
            price = price / 100000

        return StandardProduct(
            product_id=str(raw.get("product_id", "")),
            platform="shopee",
            name=raw.get("name", ""),
            sku=raw.get("sku", ""),
            price=price,
            currency=currency,
            category=raw.get("category", ""),
            status=raw.get("status", "active"),
            stock=int(raw.get("stock", 0)),
            images=raw.get("images", []),
            created_at=raw.get("created_at", ""),
        )

    def _normalize_shopee_order(self, raw: dict) -> StandardOrder:
        total = float(raw.get("total_amount", raw.get("total", 0)))
        currency = raw.get("currency", "SGD")
        high_value_currencies = {"IDR", "VND", "KRW", "CLP", "PYG", "UGX"}
        if currency.upper() not in high_value_currencies and total > 100000:
            total = total / 100000

        return StandardOrder(
            order_id=str(raw.get("order_id", "")),
            platform="shopee",
            status=raw.get("status", ""),
            total=total,
            currency=currency,
            items=raw.get("items", []),
            customer=raw.get("customer", ""),
            created_at=raw.get("created_at", raw.get("order_date", "")),
            updated_at=raw.get("updated_at", ""),
        )

    # ── 跨平台比较工具 ──────────────────────────────────────

    def compare_products(self, products: list[StandardProduct]) -> dict:
        """跨平台商品对比分析"""
        if not products:
            return {}

        by_platform = {}
        for p in products:
            by_platform.setdefault(p.platform, []).append(p)

        return {
            "total_products": len(products),
            "platforms": list(by_platform.keys()),
            "by_platform": {k: len(v) for k, v in by_platform.items()},
            "avg_price": sum(p.price for p in products) / len(products) if products else 0,
            "price_range": {
                "min": min(p.price for p in products if p.price > 0) if any(p.price > 0 for p in products) else 0,
                "max": max(p.price for p in products) if products else 0,
            },
        }


# 全局实例
data_normalizer = DataNormalizer()
