import random
import asyncio
import time
from typing import Optional
from dataclasses import dataclass, field
from enum import Enum
from loguru import logger


class ProxyStrategy(str, Enum):
    ROUND_ROBIN = "round_robin"
    RANDOM = "random"
    STICKY = "sticky"


@dataclass
class ProxyInfo:
    url: str
    strategy: str = "round_robin"
    enabled: bool = False
    last_used: float = 0.0
    fail_count: int = 0
    success_count: int = 0


class ProxyPool:
    """代理池管理器"""

    def __init__(
        self,
        proxies: list[str] = None,
        strategy: ProxyStrategy = ProxyStrategy.ROUND_ROBIN,
        max_fails: int = 3,
        cooldown: float = 60.0,
    ):
        self._proxies: list[ProxyInfo] = []
        self._strategy = strategy
        self._max_fails = max_fails
        self._cooldown = cooldown
        self._current_index = 0
        self._last_proxy: Optional[ProxyInfo] = None

        if proxies:
            for url in proxies:
                self.add_proxy(url)

    def add_proxy(self, url: str):
        proxy = ProxyInfo(url=url, strategy=self._strategy.value)
        self._proxies.append(proxy)
        logger.info(f"Proxy added: {url}")

    def remove_proxy(self, url: str) -> bool:
        for i, proxy in enumerate(self._proxies):
            if proxy.url == url:
                self._proxies.pop(i)
                logger.info(f"Proxy removed: {url}")
                return True
        return False

    def get_proxy(self) -> Optional[str]:
        available = self._get_available_proxies()
        if not available:
            logger.warning("No available proxies in pool")
            return None

        if self._strategy == ProxyStrategy.ROUND_ROBIN:
            proxy = available[self._current_index % len(available)]
            self._current_index += 1
        elif self._strategy == ProxyStrategy.RANDOM:
            proxy = random.choice(available)
        elif self._strategy == ProxyStrategy.STICKY:
            if self._last_proxy and self._last_proxy in available:
                proxy = self._last_proxy
            else:
                proxy = random.choice(available)
        else:
            proxy = random.choice(available)

        self._last_proxy = proxy
        proxy.last_used = time.time()
        return proxy.url

    def report_success(self, proxy_url: str):
        for proxy in self._proxies:
            if proxy.url == proxy_url:
                proxy.success_count += 1
                proxy.fail_count = 0
                logger.debug(f"Proxy success reported: {proxy_url}")
                break

    def report_failure(self, proxy_url: str):
        for proxy in self._proxies:
            if proxy.url == proxy_url:
                proxy.fail_count += 1
                if proxy.fail_count >= self._max_fails:
                    logger.warning(f"Proxy {proxy_url} marked as failed (fails={proxy.fail_count})")
                break

    def _get_available_proxies(self) -> list[ProxyInfo]:
        now = time.time()
        available = []
        for proxy in self._proxies:
            if proxy.fail_count >= self._max_fails:
                if now - proxy.last_used < self._cooldown:
                    continue
                proxy.fail_count = 0
            available.append(proxy)
        return available

    def status(self) -> dict:
        return {
            "total": len(self._proxies),
            "available": len(self._get_available_proxies()),
            "strategy": self._strategy.value,
            "proxies": [
                {
                    "url": p.url,
                    "success": p.success_count,
                    "fails": p.fail_count,
                }
                for p in self._proxies
            ],
        }


class FingerprintRotator:
    """指纹轮换器"""

    USER_AGENTS = [
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    ]

    SCREEN_SIZES = [
        {"width": 1920, "height": 1080},
        {"width": 1366, "height": 768},
        {"width": 1536, "height": 864},
        {"width": 1440, "height": 900},
        {"width": 2560, "height": 1440},
    ]

    LANGUAGES = [
        "en-US,en;q=0.9",
        "en-GB,en;q=0.9",
        "zh-CN,zh;q=0.9,en;q=0.8",
        "ja-JP,ja;q=0.9,en;q=0.8",
    ]

    TIMEZONES = [
        "America/New_York",
        "America/Los_Angeles",
        "Europe/London",
        "Asia/Tokyo",
        "Asia/Shanghai",
    ]

    def get_fingerprint(self) -> dict:
        return {
            "user_agent": random.choice(self.USER_AGENTS),
            "screen": random.choice(self.SCREEN_SIZES),
            "language": random.choice(self.LANGUAGES),
            "timezone": random.choice(self.TIMEZONES),
        }

    def get_headers(self) -> dict:
        fp = self.get_fingerprint()
        return {
            "User-Agent": fp["user_agent"],
            "Accept-Language": fp["language"],
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Encoding": "gzip, deflate, br",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
        }
