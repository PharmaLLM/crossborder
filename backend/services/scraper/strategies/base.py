from abc import ABC, abstractmethod
from typing import Optional


class Product:
    """商品数据模型"""
    def __init__(
        self,
        url: str,
        title: str,
        price: float,
        currency: str = "USD",
        rating: Optional[float] = None,
        reviews_count: Optional[int] = None,
        image_url: Optional[str] = None,
        raw_data: Optional[dict] = None,
    ):
        self.url = url
        self.title = title
        self.price = price
        self.currency = currency
        self.rating = rating
        self.reviews_count = reviews_count
        self.image_url = image_url
        self.raw_data = raw_data or {}

    def to_dict(self) -> dict:
        return {
            "url": self.url,
            "title": self.title,
            "price": self.price,
            "currency": self.currency,
            "rating": self.rating,
            "reviews_count": self.reviews_count,
            "image_url": self.image_url,
        }


class Review:
    """评论数据模型"""
    def __init__(
        self,
        author: str,
        content: str,
        rating: Optional[float] = None,
        date: Optional[str] = None,
        helpful_count: Optional[int] = None,
        raw_data: Optional[dict] = None,
    ):
        self.author = author
        self.content = content
        self.rating = rating
        self.date = date
        self.helpful_count = helpful_count
        self.raw_data = raw_data or {}

    def to_dict(self) -> dict:
        return {
            "author": self.author,
            "content": self.content,
            "rating": self.rating,
            "date": self.date,
            "helpful_count": self.helpful_count,
        }


class PriceData:
    """价格数据模型"""
    def __init__(
        self,
        url: str,
        current_price: float,
        original_price: Optional[float] = None,
        currency: str = "USD",
        discount: Optional[float] = None,
        raw_data: Optional[dict] = None,
    ):
        self.url = url
        self.current_price = current_price
        self.original_price = original_price
        self.currency = currency
        self.discount = discount
        self.raw_data = raw_data or {}

    def to_dict(self) -> dict:
        return {
            "url": self.url,
            "current_price": self.current_price,
            "original_price": self.original_price,
            "currency": self.currency,
            "discount": self.discount,
        }


class BaseStrategy(ABC):
    """基础策略抽象类 - 所有平台策略的基类"""

    def __init__(self, name: str):
        self.name = name

    @abstractmethod
    async def scrape_products(self, shop_url: str, max_products: int = 50) -> list[Product]:
        """抓取店铺商品信息"""
        pass

    @abstractmethod
    async def scrape_reviews(self, product_url: str, max_pages: int = 5) -> list[Review]:
        """抓取商品评论"""
        pass

    @abstractmethod
    async def scrape_prices(self, product_url: str) -> PriceData:
        """抓取商品价格"""
        pass

    def _clean_text(self, text: str) -> str:
        """清理文本"""
        if not text:
            return ""
        return " ".join(text.split())

    def _parse_price(self, price_str: str) -> float:
        """解析价格字符串为浮点数"""
        if not price_str:
            return 0.0
        cleaned = price_str.replace("$", "").replace("¥", "").replace(",", "").replace(" ", "")
        try:
            return float(cleaned)
        except ValueError:
            return 0.0

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}>"
