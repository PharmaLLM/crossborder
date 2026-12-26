from .base import BaseStrategy, Product, Review, PriceData
from .tiktok import TikTokStrategy
from .shopee import ShopeeStrategy
from .amazon import AmazonStrategy
from .lazada import LazadaStrategy


class StrategyRegistry:
    """平台策略注册表"""

    _registry: dict[str, BaseStrategy] = {}

    @classmethod
    def register(cls, strategy: BaseStrategy):
        """注册策略"""
        cls._registry[strategy.name.lower()] = strategy

    @classmethod
    def get(cls, platform: str) -> BaseStrategy:
        """获取策略"""
        platform = platform.lower()
        if platform not in cls._registry:
            raise ValueError(f"Unknown platform: {platform}. Available: {list(cls._registry.keys())}")
        return cls._registry[platform]

    @classmethod
    def list_platforms(cls) -> list[str]:
        """列出所有可用平台"""
        return list(cls._registry.keys())


StrategyRegistry.register(TikTokStrategy())
StrategyRegistry.register(ShopeeStrategy())
StrategyRegistry.register(AmazonStrategy())
StrategyRegistry.register(LazadaStrategy())

__all__ = [
    "BaseStrategy",
    "Product",
    "Review",
    "PriceData",
    "TikTokStrategy",
    "ShopeeStrategy",
    "AmazonStrategy",
    "LazadaStrategy",
    "StrategyRegistry",
]
