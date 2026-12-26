import asyncio
from typing import Optional
from loguru import logger

from .base import BaseStrategy, Product, Review, PriceData


class ShopeeStrategy(BaseStrategy):
    """
    Shopee 策略

    特点:
    - 反爬中等，列表页需分页处理
    - 使用 Crawlee 分页 + Crawl4AI 详情提取
    """

    def __init__(self):
        super().__init__("shopee")

    async def scrape_products(self, shop_url: str, max_products: int = 50) -> list[Product]:
        """抓取 Shopee 店铺商品（带分页）"""
        from ..crawllee_service import CrawleeService

        service = CrawleeService(max_requests=max_products)
        try:
            results = await service.scrape_with_pagination(
                start_url=shop_url,
                next_page_selector=".shopee-pagination__item--next a, .next a",
                item_selector=".product-item, .shopee-item",
                max_pages=max(1, max_products // 20),
            )
            products = []
            for item in results:
                if item.get("type") == "item":
                    product = self._extract_product_from_html(item.get("html", ""), item.get("url", ""))
                    if product:
                        products.append(product)
            return products[:max_products]
        finally:
            pass

    async def scrape_reviews(self, product_url: str, max_pages: int = 5) -> list[Review]:
        """抓取 Shopee 商品评论"""
        from ..crawl4ai_service import Crawl4AIService

        service = Crawl4AIService(stealth=True)
        try:
            js_scroll_reviews = """
            (async () => {
                const tabs = document.querySelectorAll('.tab, [data-tabs]');
                for (const tab of tabs) {
                    if (tab.textContent.includes('评论') || tab.textContent.includes('Reviews')) {
                        tab.click();
                        break;
                    }
                }
                let page = 0;
                while (page < """ + str(max_pages) + """) {
                    window.scrollTo(0, document.body.scrollHeight);
                    await new Promise(r => setTimeout(r, 2000));
                    const nextBtn = document.querySelector('.shopee-pagination__item--next a');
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
                js_code=js_scroll_reviews,
                wait_for=".review-item, .rating__content",
            )

            return self._extract_reviews_from_html(result.get("html", ""))
        finally:
            await service.close()

    async def scrape_prices(self, product_url: str) -> PriceData:
        """抓取 Shopee 商品价格"""
        from ..crawl4ai_service import Crawl4AIService

        service = Crawl4AIService(stealth=False)
        try:
            result = await service.scrape_single(url=product_url)
            html = result.get("html", "")
            return self._extract_price_from_html(html, product_url)
        finally:
            await service.close()

    def _extract_product_from_html(self, html: str, url: str) -> Optional[Product]:
        """从 HTML 提取商品信息"""
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")
        try:
            title_elem = soup.select_one(".product-title, .item-name, .product-item-name")
            price_elem = soup.select_one(".price, ._aUF8, .product-price")
            original_price_elem = soup.select_one("._1WKLmq, .original-price")
            rating_elem = soup.select_one(".rating__score, .shopee-product-rating__score")
            sold_elem = soup.select_one(".item-label--sold, .shopee-product-sold-count")

            title = self._clean_text(title_elem.get_text()) if title_elem else ""
            price = self._parse_price(price_elem.get_text()) if price_elem else 0.0
            rating = float(rating_elem.get_text()) if rating_elem else None

            sold_text = self._clean_text(sold_elem.get_text()) if sold_elem else ""
            sold = int("".join(filter(str.isdigit, sold_text))) if sold_text else None

            return Product(
                url=url,
                title=title,
                price=price,
                currency="USD",
                rating=rating,
                reviews_count=sold,
            )
        except Exception as e:
            logger.debug(f"Error extracting Shopee product: {e}")
            return None

    def _extract_reviews_from_html(self, html: str) -> list[Review]:
        """从 HTML 提取评论信息"""
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")
        reviews = []

        items = soup.select(".review-item, .rating__item, [data-review-id]")
        for item in items:
            try:
                author_elem = item.select_one(".username, .review-author")
                content_elem = item.select_one(".review-content, .rating__comment")
                date_elem = item.select_one(".review-date, .rating__date")

                reviews.append(Review(
                    author=self._clean_text(author_elem.get_text()) if author_elem else "匿名",
                    content=self._clean_text(content_elem.get_text()) if content_elem else "",
                    date=self._clean_text(date_elem.get_text()) if date_elem else None,
                ))
            except Exception as e:
                logger.debug(f"Error extracting Shopee review: {e}")

        return reviews

    def _extract_price_from_html(self, html: str, url: str) -> PriceData:
        """从 HTML 提取价格信息"""
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")
        current_price = 0.0
        original_price = None
        discount = None

        price_elem = soup.select_one(".price, ._aUF8, .product-current-price")
        if price_elem:
            current_price = self._parse_price(price_elem.get_text())

        original_elem = soup.select_one("._1WKLmq, .product-original-price")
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
