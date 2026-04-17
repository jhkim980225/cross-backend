from enum import Enum

from pydantic import BaseModel, Field


class Platform(str, Enum):
    bungae = "bungae"
    danggeun = "danggeun"
    joonggonara = "joonggonara"
    hellomarket = "hellomarket"
    vinted = "vinted"


class Condition(str, Enum):
    new = "new"
    like_new = "like_new"
    good = "good"
    fair = "fair"


class SaleStatus(str, Enum):
    on_sale = "on_sale"
    reserved = "reserved"
    sold = "sold"


class Product(BaseModel):
    model_config = {"populate_by_name": True}

    id: str
    platform: Platform
    title: str
    price: int
    condition: Condition | None = None
    status: SaleStatus = SaleStatus.on_sale
    category: str | None = None
    image_url: str | None = Field(None, alias="imageUrl", serialization_alias="imageUrl")
    product_url: str = Field(alias="productUrl", serialization_alias="productUrl")
    location: str | None = None
    seller_score: float | None = Field(None, alias="sellerScore", serialization_alias="sellerScore")
    posted_at: str = Field(alias="postedAt", serialization_alias="postedAt")


class SearchResponse(BaseModel):
    model_config = {"populate_by_name": True}

    keyword: str
    total: int
    page: int | None = None
    has_more: bool = Field(alias="hasMore", serialization_alias="hasMore")
    failed_platforms: list[str] = Field(default=[], alias="failedPlatforms", serialization_alias="failedPlatforms")
    items: list[Product]
