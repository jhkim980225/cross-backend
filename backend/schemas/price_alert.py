from datetime import datetime

from pydantic import BaseModel, Field

from backend.schemas.product import Product


class PriceAlertCreate(BaseModel):
    model_config = {"populate_by_name": True}

    keyword: str | None = None
    brand_id: int | None = None
    target_price: int


class PriceAlertResponse(BaseModel):
    model_config = {"populate_by_name": True}

    id: int
    keyword: str | None = None
    brand_id: int | None = Field(None, alias="brandId", serialization_alias="brandId")
    target_price: int = Field(alias="targetPrice", serialization_alias="targetPrice")
    is_active: bool = Field(alias="isActive", serialization_alias="isActive")
    created_at: datetime = Field(alias="createdAt", serialization_alias="createdAt")
    last_triggered_at: datetime | None = Field(
        None, alias="lastTriggeredAt", serialization_alias="lastTriggeredAt"
    )


class TriggeredAlertResponse(BaseModel):
    model_config = {"populate_by_name": True}

    alert: PriceAlertResponse
    matched_count: int = Field(alias="matchedCount", serialization_alias="matchedCount")
    items: list[Product]
