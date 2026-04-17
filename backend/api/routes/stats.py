from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from backend.core.database import AsyncSessionLocal
from backend.models.product import ProductRecord

router = APIRouter(tags=["stats"])


@router.get("/stats/prices")
async def get_price_stats(
    keyword: str | None = Query(default=None, min_length=1, max_length=100),
    brand_id: int | None = Query(default=None),
    platform: list[str] | None = Query(default=None),
) -> dict:
    if not keyword and brand_id is None:
        raise HTTPException(
            status_code=422,
            detail="keyword 또는 brand_id 중 하나는 필수입니다",
        )

    async with AsyncSessionLocal() as session:
        # --- Base filter ---
        filters = []
        if keyword:
            filters.append(ProductRecord.title.ilike(f"%{keyword}%"))
        if brand_id is not None:
            filters.append(ProductRecord.brand_id == brand_id)
        if platform:
            filters.append(ProductRecord.platform.in_(platform))

        # --- Condition stats (exclude null conditions) ---
        cond_stmt = (
            select(
                ProductRecord.condition,
                func.avg(ProductRecord.price).label("avg_price"),
                func.min(ProductRecord.price).label("min_price"),
                func.max(ProductRecord.price).label("max_price"),
                func.count().label("count"),
            )
            .where(*filters)
            .where(ProductRecord.condition.is_not(None))
            .group_by(ProductRecord.condition)
        )
        cond_rows = (await session.execute(cond_stmt)).all()

        condition_stats = [
            {
                "condition": row.condition,
                "avgPrice": int(row.avg_price) if row.avg_price is not None else 0,
                "minPrice": row.min_price,
                "maxPrice": row.max_price,
                "count": row.count,
            }
            for row in cond_rows
        ]

        # --- Platform stats ---
        plat_stmt = (
            select(
                ProductRecord.platform,
                func.avg(ProductRecord.price).label("avg_price"),
                func.min(ProductRecord.price).label("min_price"),
                func.max(ProductRecord.price).label("max_price"),
                func.count().label("count"),
            )
            .where(*filters)
            .group_by(ProductRecord.platform)
        )
        plat_rows = (await session.execute(plat_stmt)).all()

        platform_stats = [
            {
                "platform": row.platform,
                "avgPrice": int(row.avg_price) if row.avg_price is not None else 0,
                "minPrice": row.min_price,
                "maxPrice": row.max_price,
                "count": row.count,
            }
            for row in plat_rows
        ]

    return {
        "conditionStats": condition_stats,
        "platformStats": platform_stats,
    }
