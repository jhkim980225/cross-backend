from pydantic import BaseModel, Field


class ConditionPriceStat(BaseModel):
    model_config = {"populate_by_name": True}

    condition: str
    avg_price: float = Field(alias="avgPrice", serialization_alias="avgPrice")
    min_price: int = Field(alias="minPrice", serialization_alias="minPrice")
    max_price: int = Field(alias="maxPrice", serialization_alias="maxPrice")
    count: int


class PriceStatsResponse(BaseModel):
    model_config = {"populate_by_name": True}

    stats: list[ConditionPriceStat]
