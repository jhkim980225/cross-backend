from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, model_validator
from sqlalchemy import select
from sqlalchemy.orm import aliased

from backend.core.database import AsyncSessionLocal
from backend.models.brand import Brand
from backend.models.price_alert import PriceAlert
from backend.models.product import ProductRecord

router = APIRouter(tags=["alerts"])


# ---------- Schemas ----------


class PriceAlertCreate(BaseModel):
    keyword: str | None = None
    brand_id: int | None = None
    target_price: int

    @model_validator(mode="after")
    def check_at_least_one(self) -> "PriceAlertCreate":
        if not self.keyword and self.brand_id is None:
            raise ValueError("keyword 또는 brand_id 중 하나는 필수입니다")
        return self


class PriceAlertOut(BaseModel):
    id: int
    keyword: str | None
    brand_id: int | None
    brand_name: str | None = None
    target_price: int
    is_active: bool
    created_at: datetime
    last_triggered_at: datetime | None


class TriggeredAlertResponse(BaseModel):
    alert_id: int
    keyword: str | None
    brand_id: int | None
    target_price: int
    matches: list[dict]


# ---------- Routes ----------


@router.post("/alerts", response_model=PriceAlertOut, status_code=201)
async def create_alert(body: PriceAlertCreate) -> PriceAlertOut:
    async with AsyncSessionLocal() as session:
        alert = PriceAlert(
            keyword=body.keyword,
            brand_id=body.brand_id,
            target_price=body.target_price,
        )
        session.add(alert)
        await session.commit()
        await session.refresh(alert)

        brand_name: str | None = None
        if alert.brand_id is not None:
            brand_row = await session.get(Brand, alert.brand_id)
            brand_name = brand_row.name if brand_row else None

    return PriceAlertOut(
        id=alert.id,
        keyword=alert.keyword,
        brand_id=alert.brand_id,
        brand_name=brand_name,
        target_price=alert.target_price,
        is_active=alert.is_active,
        created_at=alert.created_at,
        last_triggered_at=alert.last_triggered_at,
    )


@router.get("/alerts", response_model=list[PriceAlertOut])
async def list_alerts() -> list[PriceAlertOut]:
    async with AsyncSessionLocal() as session:
        b = aliased(Brand)
        stmt = (
            select(PriceAlert, b.name.label("brand_name"))
            .outerjoin(b, PriceAlert.brand_id == b.id)
            .where(PriceAlert.is_active.is_(True))
            .order_by(PriceAlert.created_at.desc())
        )
        rows = (await session.execute(stmt)).all()

    return [
        PriceAlertOut(
            id=alert.id,
            keyword=alert.keyword,
            brand_id=alert.brand_id,
            brand_name=brand_name,
            target_price=alert.target_price,
            is_active=alert.is_active,
            created_at=alert.created_at,
            last_triggered_at=alert.last_triggered_at,
        )
        for alert, brand_name in rows
    ]


@router.delete("/alerts/{alert_id}", status_code=204)
async def delete_alert(alert_id: int) -> None:
    async with AsyncSessionLocal() as session:
        alert = await session.get(PriceAlert, alert_id)
        if not alert:
            raise HTTPException(status_code=404, detail="Alert not found")
        alert.is_active = False
        await session.commit()


@router.get("/alerts/triggered", response_model=list[TriggeredAlertResponse])
async def get_triggered_alerts() -> list[TriggeredAlertResponse]:
    async with AsyncSessionLocal() as session:
        # Fetch active alerts
        alert_stmt = select(PriceAlert).where(PriceAlert.is_active.is_(True))
        alerts = (await session.execute(alert_stmt)).scalars().all()

        results: list[TriggeredAlertResponse] = []

        for alert in alerts:
            filters = [
                ProductRecord.price <= alert.target_price,
                ProductRecord.status == "on_sale",
            ]

            keyword_or_brand = []
            if alert.keyword:
                keyword_or_brand.append(
                    ProductRecord.title.ilike(f"%{alert.keyword}%")
                )
            if alert.brand_id is not None:
                keyword_or_brand.append(
                    ProductRecord.brand_id == alert.brand_id
                )

            if not keyword_or_brand:
                continue

            from sqlalchemy import or_

            filters.append(or_(*keyword_or_brand))

            prod_stmt = select(ProductRecord).where(*filters)
            products = (await session.execute(prod_stmt)).scalars().all()

            if products:
                results.append(
                    TriggeredAlertResponse(
                        alert_id=alert.id,
                        keyword=alert.keyword,
                        brand_id=alert.brand_id,
                        target_price=alert.target_price,
                        matches=[
                            {
                                "id": p.id,
                                "platform": p.platform,
                                "title": p.title,
                                "price": p.price,
                                "imageUrl": p.image_url,
                                "productUrl": p.product_url,
                                "postedAt": p.posted_at,
                            }
                            for p in products
                        ],
                    )
                )

    return results
