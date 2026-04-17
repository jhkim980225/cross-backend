import asyncio

from loguru import logger
from sqlalchemy import select

from backend.core.config import settings
from backend.core.database import AsyncSessionLocal
from backend.crawlers.manager import CrawlerManager
from backend.models.brand import Brand
from backend.services.brand import match_brands
from backend.services.search import _save_to_db

_task = None


async def start_scheduler() -> None:
    global _task
    _task = asyncio.create_task(_run_loop())
    logger.info(f"자동 크롤링 스케줄러 시작 (간격: {settings.crawl_interval}초)")


async def stop_scheduler() -> None:
    if _task:
        _task.cancel()
        logger.info("스케줄러 종료")


async def _run_loop() -> None:
    # 시작 후 첫 크롤링까지 60초 대기
    await asyncio.sleep(60)
    while True:
        try:
            await _crawl_all_brands()
        except Exception as e:
            logger.error(f"스케줄러 크롤링 실패: {e}")
        await asyncio.sleep(settings.crawl_interval)


async def _crawl_all_brands() -> None:
    async with AsyncSessionLocal() as session:
        brands = (await session.execute(select(Brand))).scalars().all()

    logger.info(f"자동 크롤링 시작: {len(brands)}개 브랜드")
    for brand in brands:
        try:
            manager = CrawlerManager()
            results, failed = await manager.search_all(brand.name)
            await _save_to_db(results)
            logger.info(f"[스케줄러] {brand.name}: {len(results)}건 수집")
            await asyncio.sleep(5)  # rate limit 방지
        except Exception as e:
            logger.warning(f"[스케줄러] {brand.name} 실패: {e}")

    await match_brands()

    # 가격 알림 체크
    from backend.services.alert_checker import check_alerts

    await check_alerts()

    logger.info("자동 크롤링 완료")
