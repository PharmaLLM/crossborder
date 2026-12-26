import asyncio
import os
from typing import Optional
from loguru import logger

os.environ["CRAWL4AI_DB_DIR"] = os.path.expanduser("~/.crawl4ai")

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode


class Crawl4AIService:
    """Crawl4AI 服务 - 用于 LLM 友好的内容提取"""

    def __init__(
        self,
        stealth: bool = True,
        verbose: bool = False,
        cache_enabled: bool = False,
    ):
        self.stealth = stealth
        self.verbose = verbose
        self.cache_enabled = cache_enabled
        self._crawler: Optional[AsyncWebCrawler] = None

    async def _get_crawler(self) -> AsyncWebCrawler:
        if self._crawler is None:
            browser_cfg = BrowserConfig(
                browser_type="undetected" if self.stealth else "chromium",
                headless=True,
                verbose=self.verbose,
                extra_args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            self._crawler = AsyncWebCrawler(config=browser_cfg)
            await self._crawler.start()
            logger.info("Crawl4AI crawler initialized")
        return self._crawler

    async def scrape_single(
        self,
        url: str,
        css_selector: Optional[str] = None,
        word_count_threshold: int = 10,
        bypass_cache: bool = True,
    ) -> dict:
        """抓取单个页面，返回 LLM 友好的 Markdown"""
        crawler = await self._get_crawler()
        run_cfg = CrawlerRunConfig(
            css_selector=css_selector,
            word_count_threshold=word_count_threshold,
            cache_mode=CacheMode.BYPASS if bypass_cache else CacheMode.ENABLED,
        )

        try:
            result = await crawler.arun(url, config=run_cfg)
            logger.info(f"Scraped {url}: HTML={len(result.cleaned_html)}, MD={len(result.markdown)}")
            return {
                "url": url,
                "markdown": result.markdown,
                "html": result.cleaned_html,
                "metadata": {
                    "title": result.metadata.get("title", ""),
                    "description": result.metadata.get("description", ""),
                    "success": result.success,
                    "status_code": result.status_code,
                },
            }
        except Exception as e:
            logger.error(f"Failed to scrape {url}: {e}")
            return {
                "url": url,
                "markdown": "",
                "html": "",
                "metadata": {"success": False, "error": str(e)},
            }

    async def scrape_batch(
        self,
        urls: list[str],
        css_selector: Optional[str] = None,
        concurrency: int = 3,
    ) -> list[dict]:
        """批量抓取多个页面"""
        crawler = await self._get_crawler()
        run_cfg = CrawlerRunConfig(
            css_selector=css_selector,
            cache_mode=CacheMode.BYPASS,
        )

        try:
            results = await crawler.arun_many(urls, config=run_cfg)
            output = []
            for result in results:
                output.append({
                    "url": result.url,
                    "markdown": result.markdown,
                    "html": result.cleaned_html,
                    "metadata": {
                        "title": result.metadata.get("title", ""),
                        "success": result.success,
                    },
                })
            logger.info(f"Batch scraped {len(output)} pages")
            return output
        except Exception as e:
            logger.error(f"Failed to batch scrape: {e}")
            return []

    async def scrape_with_js(
        self,
        url: str,
        js_code: Optional[str] = None,
        wait_for: Optional[str] = None,
    ) -> dict:
        """抓取需要 JS 执行的页面"""
        crawler = await self._get_crawler()
        run_cfg = CrawlerRunConfig(
            js_code=js_code,
            wait_for=wait_for,
            cache_mode=CacheMode.BYPASS,
        )

        try:
            result = await crawler.arun(url, config=run_cfg)
            return {
                "url": url,
                "markdown": result.markdown,
                "html": result.cleaned_html,
                "metadata": {"success": result.success},
            }
        except Exception as e:
            logger.error(f"Failed to scrape with JS {url}: {e}")
            return {"url": url, "markdown": "", "html": "", "metadata": {"success": False, "error": str(e)}}

    async def close(self):
        """关闭爬虫"""
        if self._crawler:
            await self._crawler.close()
            self._crawler = None
            logger.info("Crawl4AI crawler closed")
