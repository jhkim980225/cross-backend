import asyncio

from loguru import logger

from backend.crawlers.base import BaseCrawler
from backend.crawlers.bungae import BungaeCrawler
from backend.crawlers.danggeun import DanggeunCrawler
from backend.crawlers.joonggonara import JoonggonaraCrawler
from backend.schemas.product import Product

ALL_CRAWLERS: dict[str, type[BaseCrawler]] = {
    "bungae": BungaeCrawler,
    "danggeun": DanggeunCrawler,
    "joonggonara": JoonggonaraCrawler,
}


class CrawlerManager:
    def __init__(self, platforms: list[str] | None = None) -> None:
        ids = platforms if platforms else list(ALL_CRAWLERS.keys())
        self.crawlers = [ALL_CRAWLERS[p]() for p in ids if p in ALL_CRAWLERS]

    async def search_all(
        self, keyword: str
    ) -> tuple[list[Product], list[str]]:
        tasks = [
            self._crawl_all_pages(c, keyword) for c in self.crawlers
        ]
        results = await asyncio.gather(*tasks)

        all_items: list[Product] = []
        failed: list[str] = []
        for crawler, (items, error) in zip(self.crawlers, results):
            if error:
                failed.append(crawler.platform_id)
                logger.warning(f"[{crawler.platform_id}] 최종 실패: {error}")
            else:
                all_items.extend(items)
        return all_items, failed

    async def _crawl_all_pages(
        self, crawler: BaseCrawler, keyword: str
    ) -> tuple[list[Product], Exception | None]:
        all_items: list[Product] = []
        seen_ids: set[str] = set()
        page = 1

        try:
            while True:
                try:
                    items = await asyncio.wait_for(
                        crawler.search(keyword, page), timeout=120.0
                    )
                except asyncio.TimeoutError:
                    logger.info(f"[{crawler.platform_id}] page={page} 타임아웃, 수집 중단")
                    break
                except Exception as e:
                    logger.info(f"[{crawler.platform_id}] page={page} 실패: {e}, 수집 중단")
                    break

                if not items:
                    logger.info(f"[{crawler.platform_id}] page={page} 결과 없음, 수집 완료")
                    break

                new_count = 0
                for item in items:
                    if item.id not in seen_ids:
                        seen_ids.add(item.id)
                        all_items.append(item)
                        new_count += 1

                if new_count == 0:
                    logger.info(f"[{crawler.platform_id}] page={page} 중복만 있음, 수집 완료")
                    break

                logger.info(f"[{crawler.platform_id}] page={page} → {new_count}건 (누적 {len(all_items)}건)")
                page += 1

            logger.info(f"[{crawler.platform_id}] 수집 완료: 총 {len(all_items)}건")
            return all_items, None
        except Exception as e:
            return all_items if all_items else [], e
        finally:
            await crawler.close()
