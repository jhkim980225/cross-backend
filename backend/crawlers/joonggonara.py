import asyncio
import random
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import httpx
from bs4 import BeautifulSoup
from loguru import logger

from backend.crawlers.base import BaseCrawler
from backend.schemas.product import Platform, Product, SaleStatus

KST = timezone(timedelta(hours=9))
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)
BASE_URL = "https://web.joongna.com"


def _parse_status(text: str) -> SaleStatus:
    if "거래완료" in text or "판매완료" in text:
        return SaleStatus.sold
    if "예약중" in text or "예약" in text:
        return SaleStatus.reserved
    return SaleStatus.on_sale


class JoonggonaraCrawler(BaseCrawler):
    platform = "중고나라"
    platform_id = "joonggonara"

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
        logger.info(f"[{self.platform_id}] 검색: {keyword} (page={page})")
        products: list[Product] = []

        client = await self._ensure_client()
        url = f"{BASE_URL}/search?keyword={quote(keyword)}&page={page}"

        try:
            resp = await client.get(url)
            resp.raise_for_status()
        except Exception as e:
            logger.warning(f"[{self.platform_id}] HTTP 실패: {e}")
            raise

        soup = BeautifulSoup(resp.text, "html.parser")
        cards = soup.select('a[href*="/product/"]')

        for card in cards:
            try:
                href = card.get("href", "")
                pid_match = re.search(r"/product/(\d+)", href)
                if not pid_match:
                    continue
                pid = pid_match.group(1)

                img_el = card.select_one("img")
                image_url = img_el.get("src", "") if img_el else None

                text = card.get_text("\n", strip=True)
                lines = [l.strip() for l in text.split("\n") if l.strip()]
                if len(lines) < 2:
                    continue

                title = lines[0]

                # 가격: "10,000" + "원" 패턴
                price_text = lines[1] if len(lines) > 1 else "0"
                price = int("".join(c for c in price_text if c.isdigit()) or "0")

                status = _parse_status(text)
                product_url = f"{BASE_URL}/product/{pid}"

                products.append(
                    Product(
                        id=f"joonggonara_{pid}",
                        platform=Platform.joonggonara,
                        title=title,
                        price=price,
                        condition=None,
                        status=status,
                        category=None,
                        image_url=image_url,
                        product_url=product_url,
                        location=None,
                        seller_score=None,
                        posted_at=datetime.now(KST).isoformat(),
                    )
                )
            except Exception as e:
                logger.debug(f"[{self.platform_id}] 카드 파싱 실패: {e}")
                continue

        await asyncio.sleep(random.uniform(0.1, 0.3))
        logger.info(f"[{self.platform_id}] page={page} → {len(products)}건")
        return products
