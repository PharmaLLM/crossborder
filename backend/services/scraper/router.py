from typing import Optional
from .config import ScraperConfig, ScraperStrategy
from loguru import logger

try:
    from .crawlee_service import CrawleeService
except ImportError:
    CrawleeService = None

try:
    from .crawl4ai_service import Crawl4AIService
except ImportError:
    Crawl4AIService = None


class ScraperRouter:
    """爬虫策略路由器 - 根据策略选择合适的爬虫服务"""

    def __init__(self, config: Optional[ScraperConfig] = None):
        self.config = config or ScraperConfig()
        self._crawlee: Optional[CrawleeService] = None
        self._crawl4ai: Optional[Crawl4AIService] = None

    @property
    def crawlee(self) -> "CrawleeService":
        if CrawleeService is None:
            raise RuntimeError("crawlee package not installed. Install with: pip install crawlee")
        if self._crawlee is None:
            self._crawlee = CrawleeService(
                max_requests=500,
                max_concurrency=self.config.DEFAULT_CONCURRENCY,
            )
        return self._crawlee

    @property
    def crawl4ai(self) -> "Crawl4AIService":
        if Crawl4AIService is None:
            raise RuntimeError("crawl4ai package not installed. Install with: pip install crawl4ai")
        if self._crawl4ai is None:
            self._crawl4ai = Crawl4AIService(
                stealth=self.config.STEALTH_MODE,
                cache_enabled=self.config.CACHE_ENABLED,
            )
        return self._crawl4ai

    async def scrape(
        self,
        url: str,
        strategy: ScraperStrategy = ScraperStrategy.AUTO,
        css_selector: Optional[str] = None,
        js_code: Optional[str] = None,
    ) -> dict:
        """根据策略执行爬取"""
        if strategy == ScraperStrategy.AUTO:
            strategy = self._auto_detect_strategy(url)

        logger.info(f"Scraping {url} with strategy: {strategy}")

        if strategy == ScraperStrategy.CRAWL4AI:
            if js_code:
                return await self.crawl4ai.scrape_with_js(url, js_code=js_code)
            return await self.crawl4ai.scrape_single(url, css_selector=css_selector)
        elif strategy == ScraperStrategy.PLAYWRIGHT:
            return await self.crawlee.scrape_products([url])
        elif strategy == ScraperStrategy.HTTP:
            return await self.crawl4ai.scrape_single(url, css_selector=css_selector)
        else:
            return await self.crawl4ai.scrape_single(url, css_selector=css_selector)

    async def scrape_batch(
        self,
        urls: list[str],
        strategy: ScraperStrategy = ScraperStrategy.AUTO,
        concurrency: int = 3,
    ) -> list[dict]:
        """批量爬取"""
        if strategy == ScraperStrategy.CRAWL4AI:
            return await self.crawl4ai.scrape_batch(urls, concurrency=concurrency)
        else:
            return await self.crawlee.scrape_products(urls)

    def _auto_detect_strategy(self, url: str) -> ScraperStrategy:
        """自动检测最佳策略"""
        if "shopee" in url or "amazon" in url:
            return ScraperStrategy.CRAWL4AI
        elif "tiktok" in url:
            return ScraperStrategy.CRAWL4AI
        else:
            return ScraperStrategy.CRAWL4AI

    async def close(self):
        """关闭所有爬虫服务"""
        if self._crawlee:
            await self._crawlee.close()
        if self._crawl4ai:
            await self._crawl4ai.close()
        logger.info("All scraper services closed")
