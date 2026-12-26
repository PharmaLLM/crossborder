import asyncio
from typing import Optional
from loguru import logger

from .base import BaseStrategy, Product, Review, PriceData


class TikTokStrategy(BaseStrategy):
    """
    TikTok Shop 策略

    特点:
    - 评论通过 API 动态加载，需要 JS 渲染
    - 使用 Crawl4AI + JS 注入滚动
    - 反爬较强，需要 undetected 模式
    """

    def __init__(self):
        super().__init__("tiktok")

    async def scrape_products(self, shop_url: str, max_products: int = 50) -> list[Product]:
        """抓取 TikTok Shop 店铺商品"""
        from ..crawl4ai_service import Crawl4AIService

        service = Crawl4AIService(stealth=True)
        try:
            js_scroll = """
            (async () => {
                let previousHeight = 0;
                let attempts = 0;
                while (document.body.scrollHeight > previousHeight && attempts < 10) {
                    previousHeight = document.body.scrollHeight;
                    window.scrollTo(0, previousHeight);
                    await new Promise(r => setTimeout(r, 2000));
                    attempts++;
                }
            })();
            """

            result = await service.scrape_with_js(
                url=shop_url,
                js_code=js_scroll,
                wait_for=".product-item, .shop-item",
            )

            products = []
            html = result.get("html", "")
            if not html:
                return products

            products = self._extract_products_from_html(result.get("html", ""), shop_url)
            return products[:max_products]
        finally:
            await service.close()

    async def scrape_reviews(self, product_url: str, max_pages: int = 5) -> list[Review]:
        """抓取 TikTok 商品评论"""
        from ..crawl4ai_service import Crawl4AIService

        service = Crawl4AIService(stealth=True)
        try:
            js_load_reviews = """
            (async () => {
                let page = 0;
                const maxPages = """ + str(max_pages) + """;
                while (page < maxPages) {
                    window.scrollTo(0, document.body.scrollHeight);
                    await new Promise(r => setTimeout(r, 3000));
                    const loadMoreBtn = document.querySelector('.load-more, .show-more');
                    if (loadMoreBtn) {
                        loadMoreBtn.click();
                        await new Promise(r => setTimeout(r, 2000));
                    }
                    page++;
                }
            })();
            """

            result = await service.scrape_with_js(
                url=product_url,
                js_code=js_load_reviews,
                wait_for=".review-item, .comment",
            )

            reviews = self._extract_reviews_from_html(result.get("html", ""))
            return reviews
        finally:
            await service.close()

    async def scrape_prices(self, product_url: str) -> PriceData:
        """抓取 TikTok 商品价格"""
        from ..crawl4ai_service import Crawl4AIService

        service = Crawl4AIService(stealth=True)
        try:
            result = await service.scrape_single(url=product_url)
            markdown = result.get("markdown", "")
            price = self._extract_price_from_markdown(markdown)
            return PriceData(url=product_url, current_price=price)
        finally:
            await service.close()

    def _extract_products_from_html(self, html: str, base_url: str) -> list[Product]:
        """从 HTML 提取商品信息"""
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")
        products = []

        items = soup.select(".product-item, .shop-item, [data-product]")
        for item in items:
            try:
                title_elem = item.select_one(".product-title, .item-title, h3, a")
                price_elem = item.select_one(".price, .product-price, .current-price")
                rating_elem = item.select_one(".rating, .stars")
                reviews_elem = item.select_one(".reviews-count, .review-num")

                title = self._clean_text(title_elem.get_text()) if title_elem else ""
                price = self._parse_price(price_elem.get_text()) if price_elem else 0.0
                rating = float(rating_elem.get_text()) if rating_elem else None
                reviews_count = int(reviews_elem.get_text()) if reviews_elem else None

                link = item.select_one("a")
                url = link.get("href", "") if link else ""
                if url and not url.startswith("http"):
                    url = f"https://www.tiktok.com{url}"

                products.append(Product(
                    url=url,
                    title=title,
                    price=price,
                    currency="USD",
                    rating=rating,
                    reviews_count=reviews_count,
                ))
            except Exception as e:
                logger.debug(f"Error extracting product: {e}")

        return products

    def _extract_reviews_from_html(self, html: str) -> list[Review]:
        """从 HTML 提取评论信息"""
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")
        reviews = []

        items = soup.select(".review-item, .comment, [data-review]")
        for item in items:
            try:
                author_elem = item.select_one(".author, .username, .reviewer-name")
                content_elem = item.select_one(".content, .review-text, .comment-body")
                rating_elem = item.select_one(".rating, .star-rating")
                date_elem = item.select_one(".date, .review-date, .time")

                reviews.append(Review(
                    author=self._clean_text(author_elem.get_text()) if author_elem else "匿名",
                    content=self._clean_text(content_elem.get_text()) if content_elem else "",
                    rating=float(rating_elem.get_text()) if rating_elem else None,
                    date=self._clean_text(date_elem.get_text()) if date_elem else None,
                ))
            except Exception as e:
                logger.debug(f"Error extracting review: {e}")

        return reviews

    def _extract_price_from_markdown(self, markdown: str) -> float:
        """从 Markdown 提取价格"""
        import re

        patterns = [
            r"\$[\s]?([\d,]+\.?\d*)",
            r"¥[\s]?([\d,]+\.?\d*)",
            r"US[\s]?[\$]?[\s]?([\d,]+\.?\d*)",
        ]
        for pattern in patterns:
            match = re.search(pattern, markdown)
            if match:
                return self._parse_price(match.group(0))
        return 0.0
