from typing import Optional
from urllib.parse import urljoin
from crawlee.crawlers import PlaywrightCrawler, PlaywrightCrawlingContext
from crawlee import ConcurrencySettings
from loguru import logger


class CrawleeService:
    """Crawlee 服务 - 用于大规模结构化爬取"""

    def __init__(
        self,
        max_requests: int = 500,
        max_concurrency: int = 5,
    ):
        self.max_requests = max_requests
        self.max_concurrency = max_concurrency

    async def scrape_products(
        self,
        start_urls: list[str],
        selector: str = "body",
        max_depth: int = 2,
    ) -> list[dict]:
        """抓取商品列表/详情页"""
        results = []

        async def request_handler(context: PlaywrightCrawlingContext):
            """处理每个页面"""
            page = context.page
            url = context.request.url

            try:
                title = await page.title()
                content = await page.content()

                results.append({
                    "url": url,
                    "title": title,
                    "html": content,
                    "status": "success",
                })

                logger.info(f"Scraped: {url} - {title}")
            except Exception as e:
                logger.error(f"Failed to scrape {url}: {e}")
                results.append({
                    "url": url,
                    "title": "",
                    "html": "",
                    "status": f"error: {e}",
                })

        crawler = PlaywrightCrawler(
            request_handler=request_handler,
            max_requests_per_crawl=self.max_requests,
            concurrency_settings=ConcurrencySettings(
                max_concurrency=self.max_concurrency,
            ),
            headless=True,
            browser_launch_options={
                "args": ["--no-sandbox", "--disable-dev-shm-usage"],
            },
        )

        await crawler.run(start_urls)
        logger.info(f"Crawlee completed: {len(results)} pages")
        return results

    async def scrape_with_pagination(
        self,
        start_url: str,
        next_page_selector: str = "a.next",
        item_selector: str = ".item",
        max_pages: int = 10,
    ) -> list[dict]:
        """抓取带分页的列表页"""
        results = []
        pages_visited = 0

        async def request_handler(context: PlaywrightCrawlingContext):
            nonlocal pages_visited
            page = context.page
            url = context.request.url

            try:
                items = await page.query_selector_all(item_selector)
                for item in items:
                    item_html = await item.inner_html()
                    results.append({
                        "url": url,
                        "html": item_html,
                        "type": "item",
                    })

                if pages_visited < max_pages:
                    next_link = await page.query_selector(next_page_selector)
                    if next_link:
                        href = await next_link.get_attribute("href")
                        if href:
                            href = urljoin(url, href)
                            await context.add_requests([href])

                pages_visited += 1
                logger.info(f"Visited page {pages_visited}: {url}, found {len(items)} items")
            except Exception as e:
                logger.error(f"Failed to scrape {url}: {e}")

        crawler = PlaywrightCrawler(
            request_handler=request_handler,
            max_requests_per_crawl=max_pages,
            headless=True,
            browser_launch_options={
                "args": ["--no-sandbox", "--disable-dev-shm-usage"],
            },
        )

        await crawler.run([start_url])
        logger.info(f"Pagination scraping completed: {len(results)} items")
        return results

    async def close(self):
        """关闭 Crawlee 服务资源"""
        logger.info("CrawleeService closed")
