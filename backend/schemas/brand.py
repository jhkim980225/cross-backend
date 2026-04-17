from pydantic import BaseModel, Field


class BrandCreate(BaseModel):
    name: str
    name_en: str | None = None
    keywords: list[str] = []
    logo_url: str | None = None
    category: str | None = None


class BrandResponse(BaseModel):
    model_config = {"populate_by_name": True}

    id: int
    name: str
    name_en: str | None = Field(None, alias="nameEn", serialization_alias="nameEn")
    keywords: list[str] = []
    logo_url: str | None = Field(None, alias="logoUrl", serialization_alias="logoUrl")
    category: str | None = None
    product_count: int = Field(0, alias="productCount", serialization_alias="productCount")


class BrandListResponse(BaseModel):
    total: int
    brands: list[BrandResponse]
