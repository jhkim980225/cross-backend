import asyncio
import random
from datetime import datetime, timedelta, timezone

import httpx
from loguru import logger

from backend.crawlers.base import BaseCrawler
from backend.schemas.product import Platform, Product, SaleStatus

KST = timezone(timedelta(hours=9))
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)
BASE_URL = "https://www.daangn.com"
DATA_URL = f"{BASE_URL}/kr/buy-sell/s/"


class DanggeunCrawler(BaseCrawler):
    platform = "당근마켓"
    platform_id = "danggeun"

    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None

    async def _ensure_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                headers={"User-Agent": USER_AGENT},
                follow_redirects=True,
                timeout=15,
            )
        return self._client

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def search(self, keyword: str, page: int = 1) -> list[Product]:
        if page > 1:
            return []

        logger.info(f"[{self.platform_id}] 검색: {keyword}")
        client = await self._ensure_client()

        # 1) 기본 검색 (지역 없이) → 300건 + siblings 동 목록
        articles, regions = await self._initial_fetch(client, keyword)
        all_products: dict[str, Product] = {}
        for p in self._parse_articles(articles):
            all_products[p.id] = p

        logger.info(f"[{self.platform_id}] 기본 검색: {len(all_products)}건, {len(regions)}개 동 발견")

        # 2) 각 동별로 추가 수집
        if regions:
            batch_size = 3
            for i in range(0, len(regions), batch_size):
                batch = regions[i : i + batch_size]
                tasks = [self._fetch_articles(client, keyword, r) for r in batch]
                results = await asyncio.gather(*tasks, return_exceptions=True)

                for result in results:
                    if isinstance(result, Exception):
                        continue
                    for p in self._parse_articles(result):
                        if p.id not in all_products:
                            all_products[p.id] = p

                await asyncio.sleep(random.uniform(0.3, 0.7))

        products = list(all_products.values())
        logger.info(f"[{self.platform_id}] 총 {len(products)}건 수집")
        return products

    async def _initial_fetch(
        self, client: httpx.AsyncClient, keyword: str
    ) -> tuple[list[dict], list[str]]:
        """기본 검색 + 주변 동 목록 반환."""
        try:
            resp = await client.get(
                DATA_URL,
                params={"search": keyword, "_data": "routes/kr.buy-sell.s"},
            )
            resp.raise_for_status()
            data = resp.json()

            articles = data.get("allPage", {}).get("fleamarketArticles", [])

            # siblings에서 동 목록 추출
            regions = []
            ro = data.get("regionFilterOptions", {})
            for s in ro.get("siblingRegions", []):
                name = s.get("name3") or s.get("name2") or s.get("name")
                sid = s.get("id")
                if name and sid:
                    regions.append(f"{name}-{sid}")

            return articles, regions
        except Exception as e:
            logger.warning(f"[{self.platform_id}] 초기 검색 실패: {e}")
            return [], []

    async def _fetch_articles(
        self, client: httpx.AsyncClient, keyword: str, region: str
    ) -> list[dict]:
        try:
            resp = await client.get(
                DATA_URL,
                params={"search": keyword, "in": region, "_data": "routes/kr.buy-sell.s"},
            )
            resp.raise_for_status()
            data = resp.json()
            return data.get("allPage", {}).get("fleamarketArticles", [])
        except Exception:
            return []

    def _parse_articles(self, articles: list[dict]) -> list[Product]:
        products = []
        for a in articles:
            try:
                href = a.get("href", "")
                slug = href.rstrip("/").split("/")[-1]
                if not slug:
                    continue

                price_raw = a.get("price", "0")
                price = int(float(str(price_raw).replace(",", "") or "0"))

                status_raw = a.get("status", "")
                if status_raw == "SOLD_OUT":
                    status = SaleStatus.sold
                elif status_raw == "RESERVED":
                    status = SaleStatus.reserved
                else:
                    status = SaleStatus.on_sale

                category = a.get("category", {})
                cat_name = category.get("name") if isinstance(category, dict) else None
                location = a.get("locationName")
                created = a.get("createdAt", datetime.now(KST).isoformat())
                thumbnail = a.get("thumbnail")
                if isinstance(thumbnail, dict):
                    thumbnail = thumbnail.get("url")

                products.append(
                    Product(
                        id=f"danggeun_{slug}",
                        platform=Platform.danggeun,
                        title=a.get("title", ""),
                        price=price,
                        condition=None,
                        status=status,
                        category=cat_name,
                        image_url=thumbnail,
                        product_url=href if href.startswith("http") else f"{BASE_URL}{href}",
                        location=location,
                        seller_score=None,
                        posted_at=created,
                    )
                )
            except Exception:
                continue
        return products
