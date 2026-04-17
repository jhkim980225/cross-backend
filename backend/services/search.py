import asyncio

from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from backend.core.database import AsyncSessionLocal
from backend.crawlers.manager import CrawlerManager
from backend.models.price_history import PriceHistory
from backend.models.product import ProductRecord
from backend.schemas.product import Product, SearchResponse
from backend.services.brand import match_brands

# 이미 크롤링된 키워드 추적 (앱 수명 동안)
_crawled_keywords: set[str] = set()


async def search_products(
    keyword: str,
    platforms: list[str] | None,
    sort: str,
    min_price: int | None,
    max_price: int | None,
    page: int,
    limit: int,
    status: list[str] | None = None,
    category: str | None = None,
) -> SearchResponse:
    """검색: DB에 데이터 없으면 크롤링 대기, 있으면 즉시 반환 + 백그라운드 갱신."""

    # DB에 이 키워드 데이터가 있는지 확인
    has_data = await _has_keyword_data(keyword)

    if has_data:
        # DB에 데이터 있으면 → 즉시 반환, 백그라운드 갱신
        asyncio.create_task(_crawl_and_save(keyword, platforms))
    else:
        # DB에 데이터 없으면 → 크롤링 완료까지 대기
        await _crawl_and_save(keyword, platforms)

    return await _query_db(
        keyword, platforms, sort, min_price, max_price, page, limit,
        status=status, category=category,
    )


async def _has_keyword_data(keyword: str) -> bool:
    try:
        async with AsyncSessionLocal() as session:
            q = select(func.count()).select_from(
                select(ProductRecord.id)
                .where(ProductRecord.title.ilike(f"%{keyword}%"))
                .limit(1)
                .subquery()
            )
            count = (await session.execute(q)).scalar() or 0
            return count > 0
    except Exception:
        return False


async def _query_db(
    keyword: str,
    platforms: list[str] | None,
    sort: str,
    min_price: int | None,
    max_price: int | None,
    page: int,
    limit: int,
    status: list[str] | None = None,
    category: str | None = None,
) -> SearchResponse:
    try:
        async with AsyncSessionLocal() as session:
            base = select(ProductRecord).where(
                ProductRecord.title.ilike(f"%{keyword}%")
            )

            if platforms:
                base = base.where(ProductRecord.platform.in_(platforms))
            if min_price is not None:
                base = base.where(ProductRecord.price >= min_price)
            if max_price is not None:
                base = base.where(ProductRecord.price <= max_price)
            if status:
                base = base.where(ProductRecord.status.in_(status))
            if category:
                base = base.where(ProductRecord.category.ilike(f"%{category}%"))

            if sort == "price_asc":
                base = base.order_by(ProductRecord.price.asc())
            elif sort == "price_desc":
                base = base.order_by(ProductRecord.price.desc())
            elif sort == "newest":
                base = base.order_by(ProductRecord.posted_at.desc())
            elif sort == "seller_score":
                base = base.order_by(ProductRecord.seller_score.desc().nulls_last())
            else:
                base = base.order_by(ProductRecord.posted_at.desc())

            count_q = select(func.count()).select_from(base.subquery())
            total = (await session.execute(count_q)).scalar() or 0

            offset = (page - 1) * limit
            rows = (await session.execute(base.offset(offset).limit(limit))).scalars().all()

            items = [_row_to_product(r) for r in rows]

            return SearchResponse(
                keyword=keyword,
                total=total,
                page=page,
                has_more=(offset + limit) < total,
                failed_platforms=[],
                items=items,
            )
    except Exception as e:
        logger.warning(f"DB 조회 실패: {e}")
        return SearchResponse(
            keyword=keyword, total=0, page=page,
            has_more=False, failed_platforms=[], items=[],
        )


def _row_to_product(r: ProductRecord) -> Product:
    return Product(
        id=r.id,
        platform=r.platform,
        title=r.title,
        price=r.price,
        condition=r.condition,
        status=r.status,
        category=r.category,
        image_url=r.image_url,
        product_url=r.product_url,
        location=r.location,
        seller_score=r.seller_score,
        posted_at=r.posted_at,
    )


async def _crawl_and_save(keyword: str, platforms: list[str] | None) -> None:
    try:
        manager = CrawlerManager(platforms)
        results, failed = await manager.search_all(keyword)

        if failed:
            logger.warning(f"크롤링 실패 플랫폼: {failed}")

        await _save_to_db(results)
        await match_brands()
        _crawled_keywords.add(keyword)
    except Exception as e:
        logger.error(f"크롤링 실패: {e}")


async def _save_to_db(products: list[Product]) -> None:
    if not products:
        return

    try:
        async with AsyncSessionLocal() as session:
            rows = [
                {
                    "id": p.id,
                    "platform": p.platform.value,
                    "title": p.title,
                    "price": p.price,
                    "condition": p.condition.value if p.condition else None,
                    "status": p.status.value if p.status else None,
                    "category": p.category,
                    "image_url": p.image_url,
                    "product_url": p.product_url,
                    "location": p.location,
                    "seller_score": p.seller_score,
                    "posted_at": p.posted_at,
                }
                for p in products
            ]

            BATCH = 500
            for i in range(0, len(rows), BATCH):
                batch = rows[i : i + BATCH]
                stmt = insert(ProductRecord).values(batch)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["id"],
                    set_={
                        "price": stmt.excluded.price,
                        "condition": stmt.excluded.condition,
                        "status": stmt.excluded.status,
                        "category": stmt.excluded.category,
                        "image_url": stmt.excluded.image_url,
                        "title": stmt.excluded.title,
                        "posted_at": stmt.excluded.posted_at,
                    },
                )
                await session.execute(stmt)

            # 가격 이력 기록
            history_rows = [
                {
                    "product_id": p.id,
                    "price": p.price,
                    "status": p.status.value if p.status else None,
                }
                for p in products
            ]

            for i in range(0, len(history_rows), BATCH):
                batch = history_rows[i : i + BATCH]
                await session.execute(insert(PriceHistory).values(batch))

            await session.commit()
            logger.info(f"DB 저장 완료: {len(products)}건 upsert + 가격 이력 기록")
    except Exception as e:
        logger.warning(f"DB 저장 실패: {e}")
