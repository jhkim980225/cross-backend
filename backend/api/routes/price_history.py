from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select

from backend.core.database import AsyncSessionLocal
from backend.models.price_history import PriceHistory

router = APIRouter(tags=["price_history"])


class PriceHistoryItem(BaseModel):
    id: int
    product_id: str
    price: int
    status: str | None
    recorded_at: datetime


class PriceHistoryResponse(BaseModel):
    product_id: str
    days: int
    items: list[PriceHistoryItem]


@router.get(
    "/products/{product_id}/price-history",
    response_model=PriceHistoryResponse,
)
async def get_price_history(
    product_id: str,
    days: int = Query(default=30, ge=1, le=365),
) -> PriceHistoryResponse:
    since = datetime.now(timezone.utc) - timedelta(days=days)

    async with AsyncSessionLocal() as session:
        stmt = (
            select(PriceHistory)
            .where(
                PriceHistory.product_id == product_id,
                PriceHistory.recorded_at >= since,
            )
            .order_by(PriceHistory.recorded_at.asc())
        )
        rows = (await session.execute(stmt)).scalars().all()

    return PriceHistoryResponse(
        product_id=product_id,
        days=days,
        items=[
            PriceHistoryItem(
                id=row.id,
                product_id=row.product_id,
                price=row.price,
                status=row.status,
                recorded_at=row.recorded_at,
            )
            for row in rows
        ],
    )
