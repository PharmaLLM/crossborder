import os
from typing import Optional
from loguru import logger

from services.platform.base import PlatformConfig, PlatformAdapter
from services.platform.amazon import AmazonAdapter
from services.platform.shopee import ShopeeAdapter
from services.platform.tiktok import TikTokAdapter
from services.platform.lazada import LazadaAdapter
from services.platform.shopify import ShopifyAdapter


class PlatformAdapterRegistry:
    def __init__(self):
        self._registry: dict[str, type[PlatformAdapter]] = {}
        self._instances: dict[str, PlatformAdapter] = {}

    def register(self, platform_name: str, adapter_class: type[PlatformAdapter]) -> None:
        self._registry[platform_name] = adapter_class
        logger.info(f"Registered platform adapter: {platform_name}")

    def get(self, platform_name: str, config: PlatformConfig = None) -> Optional[PlatformAdapter]:
        if platform_name in self._instances and config is None:
            return self._instances[platform_name]

        adapter_class = self._registry.get(platform_name)
        if adapter_class is None:
            logger.error(f"Platform adapter not found: {platform_name}")
            return None

        if config is None:
            config = self._load_config_from_env(platform_name)

        instance = adapter_class(config=config)
        self._instances[platform_name] = instance
        return instance

    def list_platforms(self) -> list[str]:
        return list(self._registry.keys())

    def get_connected_platforms(self) -> list[str]:
        connected = []
        for name in self._registry:
            adapter = self.get(name)
            if adapter and adapter.config.access_token:
                connected.append(name)
        return connected

    def _load_config_from_env(self, platform_name: str) -> PlatformConfig:
        prefix = platform_name.upper()
        return PlatformConfig(
            platform=platform_name,
            app_key=os.environ.get(f"{prefix}_APP_KEY", ""),
            app_secret=os.environ.get(f"{prefix}_APP_SECRET", ""),
            access_token=os.environ.get(f"{prefix}_ACCESS_TOKEN", ""),
            refresh_token=os.environ.get(f"{prefix}_REFRESH_TOKEN", ""),
            shop_id=os.environ.get(f"{prefix}_SHOP_ID", ""),
            region=os.environ.get(f"{prefix}_REGION", ""),
        )

    def remove(self, platform_name: str) -> None:
        self._registry.pop(platform_name, None)
        self._instances.pop(platform_name, None)

    def clear(self) -> None:
        self._registry.clear()
        self._instances.clear()


platform_registry = PlatformAdapterRegistry()

platform_registry.register("amazon", AmazonAdapter)
platform_registry.register("shopee", ShopeeAdapter)
platform_registry.register("tiktok", TikTokAdapter)
platform_registry.register("lazada", LazadaAdapter)
platform_registry.register("shopify", ShopifyAdapter)
