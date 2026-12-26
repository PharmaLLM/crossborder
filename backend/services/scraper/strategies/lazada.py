import asyncio
from typing import Optional
from loguru import logger

from .base import BaseStrategy, Product, Review, PriceData


class LazadaStrategy(BaseStrategy):
    """
    Lazada 策略

    特点:
    - 反爬中等偏上
    - SPA 应用，需要 JS 渲染
    - 使用 Crawl4AI undetected 模式
    """

    def __init__(self):
        super().__init__("lazada")

    async def scrape_products(self, shop_url: str, max_products: int = 50) -> list[Product]:
        """抓取 Lazada 店铺商品"""
        from ..crawl4ai_service import Crawl4AIService

        service = Crawl4AIService(stealth=True)
        try:
            js_scroll = """
            (async () => {
                let previousHeight = 0;
                let attempts = 0;
                while (document.body.scrollHeight > previousHeight && attempts < 15) {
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
                wait_for=".product-item, .c16H9d",
            )

            products = self._extract_products_from_html(result.get("html", ""), shop_url)
            return products[:max_products]
        finally:
            await service.close()

    async def scrape_reviews(self, product_url: str, max_pages: int = 5) -> list[Review]:
        """抓取 Lazada 商品评论"""
        from ..crawl4ai_service import Crawl4AIService

        service = Crawl4AIService(stealth=True)
        try:
            js_load_reviews = """
            (async () => {
                const reviewTab = Array.from(document.querySelectorAll('[class*="tab"]'))
                    .find(el => el.textContent.includes('评论') || el.textContent.includes('Reviews'));
                if (reviewTab) reviewTab.click();

                let page = 0;
                while (page < """ + str(max_pages) + """) {
                    window.scrollTo(0, document.body.scrollHeight);
                    await new Promise(r => setTimeout(r, 2000));
                    const nextBtn = document.querySelector('.next-btn, .pagination-next');
                    if (nextBtn) {
                        nextBtn.click();
                        await new Promise(r => setTimeout(r, 3000));
                    }
                    page++;
                }
            })();
            """

            result = await service.scrape_with_js(
                url=product_url,
                js_code=js_load_reviews,
                wait_for=".review-item, .item-content",
            )

            return self._extract_reviews_from_html(result.get("html", ""))
        finally:
            await service.close()

    async def scrape_prices(self, product_url: str) -> PriceData:
        """抓取 Lazada 商品价格"""
        from ..crawl4ai_service import Crawl4AIService

        service = Crawl4AIService(stealth=False)
        try:
            result = await service.scrape_single(url=product_url)
            return self._extract_price_from_html(result.get("html", ""), product_url)
        finally:
            await service.close()

    def _extract_products_from_html(self, html: str, base_url: str) -> list[Product]:
        """从 HTML 提取商品信息"""
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")
        products = []

        items = soup.select(".c16H9d, .product-item, [data-sku]")
        for item in items:
            try:
                title_elem = item.select_one(".c16H9d .title, .product-title, .c13VH6")
                price_elem = item.select_one(".c3gUW0gz, .price, .product-price")
                original_elem = item.select_one(".c13VTW9X, .original-price")
                rating_elem = item.select_one(".c3X7GDeh, .rating")
                sold_elem = item.select_one(".c3Ofe1be, .sold-count")

                title = self._clean_text(title_elem.get_text()) if title_elem else ""
                price = self._parse_price(price_elem.get_text()) if price_elem else 0.0
                original_price = self._parse_price(original_elem.get_text()) if original_elem else None
                rating = float(rating_elem.get_text()) if rating_elem else None

                link = item.select_one("a")
                url = link.get("href", "") if link else ""
                if url and not url.startswith("http"):
                    url = f"https://www.lazada.com{url}"

                products.append(Product(
                    url=url,
                    title=title,
                    price=price,
                    currency="USD",
                    rating=rating,
                    reviews_count=None,
                ))
            except Exception as e:
                logger.debug(f"Error extracting Lazada product: {e}")

        return products

    def _extract_reviews_from_html(self, html: str) -> list[Review]:
        """从 HTML 提取评论信息"""
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")
        reviews = []

        items = soup.select(".review-item, .item-content, [data-review-id]")
        for item in items:
            try:
                author_elem = item.select_one(".username, .review-author, .c213YXKu")
                content_elem = item.select_one(".review-content, .item-content, .c213YXKv")
                rating_elem = item.select_one(".rating-score, .star-rating")
                date_elem = item.select_one(".review-date, .date")

                reviews.append(Review(
                    author=self._clean_text(author_elem.get_text()) if author_elem else "匿名",
                    content=self._clean_text(content_elem.get_text()) if content_elem else "",
                    rating=float(rating_elem.get_text()) if rating_elem else None,
                    date=self._clean_text(date_elem.get_text()) if date_elem else None,
                ))
            except Exception as e:
                logger.debug(f"Error extracting Lazada review: {e}")

        return reviews

    def _extract_price_from_html(self, html: str, url: str) -> PriceData:
        """从 HTML 提取价格信息"""
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")
        current_price = 0.0
        original_price = None
        discount = None

        price_elem = soup.select_one(".c3gUW0gz, .product-price-current, .special-price")
        if price_elem:
            current_price = self._parse_price(price_elem.get_text())

        original_elem = soup.select_one(".c13VTW9X, .product-price-original")
        if original_elem:
            original_price = self._parse_price(original_elem.get_text())
            if original_price and original_price > current_price:
                discount = round((1 - current_price / original_price) * 100, 1)

        return PriceData(
            url=url,
            current_price=current_price,
            original_price=original_price,
            discount=discount,
        )
