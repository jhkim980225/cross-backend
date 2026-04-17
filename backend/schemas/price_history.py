from datetime import datetime

from pydantic import BaseModel, Field


class PriceHistoryItem(BaseModel):
    model_config = {"populate_by_name": True}

    price: int
    status: str | None = None
    recorded_at: datetime = Field(alias="recordedAt", serialization_alias="recordedAt")


class PriceHistoryResponse(BaseModel):
    model_config = {"populate_by_name": True}

    product_id: str = Field(alias="productId", serialization_alias="productId")
    items: list[PriceHistoryItem]
