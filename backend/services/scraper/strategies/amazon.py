import asyncio
from typing import Optional
from loguru import logger

from .base import BaseStrategy, Product, Review, PriceData


class AmazonStrategy(BaseStrategy):
    """
    Amazon 策略

    特点:
    - 反爬最强，需要 undetected Chrome
    - 使用 Crawl4AI undetected 模式
    - 严格的请求频率控制
    """

    def __init__(self):
        super().__init__("amazon")

    async def scrape_products(self, shop_url: str, max_products: int = 50) -> list[Product]:
        """抓取 Amazon 商品列表"""
        from ..crawl4ai_service import Crawl4AIService

        service = Crawl4AIService(stealth=True)
        try:
            await asyncio.sleep(2)

            js_scroll = """
            (async () => {
                let previousHeight = 0;
                let attempts = 0;
                while (document.body.scrollHeight > previousHeight && attempts < 15) {
                    previousHeight = document.body.scrollHeight;
                    window.scrollTo(0, previousHeight);
                    await new Promise(r => setTimeout(r, 3000));
                    attempts++;
                }
            })();
            """

            result = await service.scrape_with_js(
                url=shop_url,
                js_code=js_scroll,
                wait_for="[data-component-type='s-search-result']",
            )

            products = self._extract_products_from_html(result.get("html", ""), shop_url)
            return products[:max_products]
        finally:
            await service.close()

    async def scrape_reviews(self, product_url: str, max_pages: int = 5) -> list[Review]:
        """抓取 Amazon 商品评论"""
        from ..crawl4ai_service import Crawl4AIService

        service = Crawl4AIService(stealth=True)
        try:
            review_url = self._get_review_url(product_url)

            reviews = []
            for page in range(1, max_pages + 1):
                page_url = f"{review_url}&pageNumber={page}" if page > 1 else review_url

                await asyncio.sleep(3)

                result = await service.scrape_single(url=page_url)
                page_reviews = self._extract_reviews_from_html(result.get("html", ""))
                reviews.extend(page_reviews)

                if not page_reviews:
                    break

            return reviews
        finally:
            await service.close()

    async def scrape_prices(self, product_url: str) -> PriceData:
        """抓取 Amazon 商品价格"""
        from ..crawl4ai_service import Crawl4AIService

        service = Crawl4AIService(stealth=True)
        try:
            await asyncio.sleep(2)
            result = await service.scrape_single(url=product_url)
            return self._extract_price_from_html(result.get("html", ""), product_url)
        finally:
            await service.close()

    def _get_review_url(self, product_url: str) -> str:
        """构造评论页 URL"""
        import re

        asin_match = re.search(r"/dp/([A-Z0-9]{10})", product_url)
        if asin_match:
            asin = asin_match.group(1)
            return f"https://www.amazon.com/product-reviews/{asin}"
        return product_url + "/reviews"

    def _extract_products_from_html(self, html: str, base_url: str) -> list[Product]:
        """从 HTML 提取商品信息"""
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")
        products = []

        items = soup.select("[data-component-type='s-search-result']")
        for item in items:
            try:
                asin = item.get("data-asin", "")
                title_elem = item.select_one("h2 a, .a-link-normal h2")
                price_elem = item.select_one(".a-price .a-offscreen, .a-price-whole")
                rating_elem = item.select_one(".a-icon-star-small .a-icon-alt")
                reviews_elem = item.select_one("[data-csa-c-func-deps='aui-da-atf-reviews'] span")

                title = self._clean_text(title_elem.get_text()) if title_elem else ""
                price_str = price_elem.get_text() if price_elem else "0"
                price = self._parse_price(price_str)

                rating_text = rating_elem.get_text() if rating_elem else ""
                rating = float(rating_text.split()[0]) if rating_text else None

                reviews_text = reviews_elem.get_text() if reviews_elem else ""
                reviews_count = int(reviews_text.replace(",", "").replace("(", "").replace(")", "")) if reviews_text else None

                url = f"https://www.amazon.com/dp/{asin}" if asin else ""

                products.append(Product(
                    url=url,
                    title=title,
                    price=price,
                    currency="USD",
                    rating=rating,
                    reviews_count=reviews_count,
                ))
            except Exception as e:
                logger.debug(f"Error extracting Amazon product: {e}")

        return products

    def _extract_reviews_from_html(self, html: str) -> list[Review]:
        """从 HTML 提取评论信息"""
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")
        reviews = []

        items = soup.select("#cm_cr-review_list .review")
        for item in items:
            try:
                author_elem = item.select_one(".a-profile-name")
                title_elem = item.select_one(".review-title span")
                content_elem = item.select_one(".review-text span")
                rating_elem = item.select_one(".review-rating .a-icon-alt")
                date_elem = item.select_one(".review-date")
                helpful_elem = item.select_one(".cr-vote")

                reviews.append(Review(
                    author=self._clean_text(author_elem.get_text()) if author_elem else "匿名",
                    content=self._clean_text(content_elem.get_text()) if content_elem else "",
                    rating=self._extract_rating(rating_elem) if rating_elem else None,
                    date=self._clean_text(date_elem.get_text()) if date_elem else None,
                ))
            except Exception as e:
                logger.debug(f"Error extracting Amazon review: {e}")

        return reviews

    def _extract_price_from_html(self, html: str, url: str) -> PriceData:
        """从 HTML 提取价格信息"""
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")
        current_price = 0.0
        original_price = None
        discount = None

        price_elem = soup.select_one("#priceblock_ourprice, .a-price .a-offscreen, #priceInsideBuyBox")
        if price_elem:
            current_price = self._parse_price(price_elem.get_text())

        list_elem = soup.select_one("#listPrice, .a-text-price.a-price-deal")
        if list_elem:
            original_price = self._parse_price(list_elem.get_text())
            if original_price and original_price > current_price:
                discount = round((1 - current_price / original_price) * 100, 1)

        return PriceData(
            url=url,
            current_price=current_price,
            original_price=original_price,
            discount=discount,
        )

    def _extract_rating(self, element) -> Optional[float]:
        """从评分元素提取数值"""
        if not element:
            return None
        text = element.get_text()
        import re
        match = re.search(r"(\d\.?\d?)", text)
        return float(match.group(1)) if match else None
