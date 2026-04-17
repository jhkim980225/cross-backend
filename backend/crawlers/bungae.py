import asyncio
import random
from datetime import datetime, timedelta, timezone

from loguru import logger
from playwright.async_api import Browser, Page, async_playwright

from backend.crawlers.base import BaseCrawler
from backend.schemas.product import Condition, Platform, Product, SaleStatus

KST = timezone(timedelta(hours=9))
USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Mobile Safari/537.36"
)

CONDITION_MAP = {
    "NEW": Condition.new,
    "LIKE_NEW": Condition.like_new,
    "GOOD": Condition.good,
    "USED": Condition.fair,
}

STATUS_MAP = {
    "ON_SALE": SaleStatus.on_sale,
    "RESERVED": SaleStatus.reserved,
    "SOLD_OUT": SaleStatus.sold,
}

API_URL = "https://api.bunjang.co.kr/api/search/v6/products-web"
API_SIZE = 100


class BungaeCrawler(BaseCrawler):
    platform = "번개장터"
    platform_id = "bungae"

    def __init__(self) -> None:
        self._pw = None
        self._browser: Browser | None = None
        self._page: Page | None = None
        self.total_pages: int | None = None

    async def _ensure_page(self) -> Page:
        if self._page is None:
            self._pw = await async_playwright().start()
            self._browser = await self._pw.chromium.launch(headless=True)
            ctx = await self._browser.new_context(user_agent=USER_AGENT)
            self._page = await ctx.new_page()
            await self._page.goto(
                "https://m.bunjang.co.kr/search/products?q=init",
                wait_until="networkidle",
                timeout=30_000,
            )
        return self._page

    async def close(self) -> None:
        if self._browser:
            await self._browser.close()
            self._browser = None
            self._page = None
        if self._pw:
            await self._pw.stop()
            self._pw = None

    async def search(self, keyword: str, page: int = 1) -> list[Product]:
        logger.info(f"[{self.platform_id}] 검색: {keyword} (page={page})")

        # total_pages를 이미 알고 있으면 초과 페이지 요청 차단
        if self.total_pages is not None and page > self.total_pages:
            return []

        pw_page = await self._ensure_page()
        api_page = page - 1  # API는 0-based

        result = await pw_page.evaluate(
            """async ({url, q, page, size}) => {
                const resp = await fetch(
                    `${url}?ref=search&q=${encodeURIComponent(q)}&page=${page}&size=${size}&filters=true`
                );
                return await resp.json();
            }""",
            {"url": API_URL, "q": keyword, "page": api_page, "size": API_SIZE},
        )

        # 첫 호출 시 총 페이지 수 기록
        if self.total_pages is None:
            tp = result.get("totalPages")
            if tp is not None:
                self.total_pages = int(tp)
                logger.info(f"[{self.platform_id}] 총 {self.total_pages}페이지, ~{result.get('totalElements', '?')}건")

        items = result.get("data", [])
        products: list[Product] = []

        for item in items:
            try:
                if item.get("ad"):
                    continue

                pid = str(item["pid"])
                status_raw = item.get("status", "ON_SALE")
                condition_raw = item.get("condition")
                category = item.get("category", {})
                cat_name = category.get("name") if isinstance(category, dict) else None
                img = item.get("productImage")
                created = item.get("createdAt", datetime.now(KST).isoformat())

                products.append(
                    Product(
                        id=f"bungae_{pid}",
                        platform=Platform.bungae,
                        title=item["name"],
                        price=int(item.get("price", 0)),
                        condition=CONDITION_MAP.get(condition_raw),
                        status=STATUS_MAP.get(status_raw, SaleStatus.on_sale),
                        category=cat_name,
                        image_url=img,
                        product_url=f"https://m.bunjang.co.kr/products/{pid}",
                        location=None,
                        seller_score=None,
                        posted_at=created,
                    )
                )
            except Exception as e:
                logger.debug(f"[{self.platform_id}] 아이템 파싱 실패: {e}")
                continue

        await asyncio.sleep(random.uniform(0.2, 0.5))
        logger.info(f"[{self.platform_id}] page={page} → {len(products)}건")
        return products
