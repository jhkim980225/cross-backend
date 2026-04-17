from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from backend.core.database import AsyncSessionLocal
from backend.models.brand import Brand
from backend.models.product import ProductRecord
from backend.schemas.brand import BrandCreate, BrandListResponse, BrandResponse
from backend.services.brand import get_brand_product_counts, match_brands

router = APIRouter(tags=["brands"])


@router.get("/brands", response_model=BrandListResponse)
async def list_brands(
    category: str | None = Query(default=None),
):
    """전체 브랜드 목록 + 상품 수."""
    async with AsyncSessionLocal() as session:
        q = select(Brand)
        if category:
            q = q.where(Brand.category == category)
        q = q.order_by(Brand.name)
        brands = (await session.execute(q)).scalars().all()

    counts = await get_brand_product_counts()

    return BrandListResponse(
        total=len(brands),
        brands=[
            BrandResponse(
                id=b.id,
                name=b.name,
                name_en=b.name_en,
                keywords=b.keywords or [],
                logo_url=b.logo_url,
                category=b.category,
                product_count=counts.get(b.id, 0),
            )
            for b in brands
        ],
    )


@router.post("/brands", response_model=BrandResponse, status_code=201)
async def create_brand(body: BrandCreate):
    """브랜드 등록."""
    async with AsyncSessionLocal() as session:
        existing = (
            await session.execute(select(Brand).where(Brand.name == body.name))
        ).scalar_one_or_none()
        if existing:
            raise HTTPException(400, f"이미 존재하는 브랜드: {body.name}")

        brand = Brand(
            name=body.name,
            name_en=body.name_en,
            keywords=body.keywords,
            logo_url=body.logo_url,
            category=body.category,
        )
        session.add(brand)
        await session.commit()
        await session.refresh(brand)

    return BrandResponse(
        id=brand.id,
        name=brand.name,
        name_en=brand.name_en,
        keywords=brand.keywords or [],
        logo_url=brand.logo_url,
        category=brand.category,
        product_count=0,
    )


@router.post("/brands/match", response_model=dict)
async def trigger_match(rematch: bool = Query(default=False)):
    """전체 상품에 대해 브랜드 매칭 수행. rematch=true이면 기존 매칭 초기화 후 재매칭."""
    matched = await match_brands(rematch=rematch)
    return {"matched": matched}


@router.get("/brands/{brand_id}", response_model=BrandResponse)
async def get_brand(brand_id: int):
    async with AsyncSessionLocal() as session:
        brand = (
            await session.execute(select(Brand).where(Brand.id == brand_id))
        ).scalar_one_or_none()
        if not brand:
            raise HTTPException(404, "브랜드 없음")

        count = (
            await session.execute(
                select(func.count())
                .where(ProductRecord.brand_id == brand_id)
            )
        ).scalar() or 0

    return BrandResponse(
        id=brand.id,
        name=brand.name,
        name_en=brand.name_en,
        keywords=brand.keywords or [],
        logo_url=brand.logo_url,
        category=brand.category,
        product_count=count,
    )


@router.get("/brands/{brand_id}/products")
async def get_brand_products(
    brand_id: int,
    sort: str = Query(default="newest", pattern="^(price_asc|price_desc|newest)$"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=50),
    platform: list[str] | None = Query(default=None),
    status: list[str] | None = Query(default=None),
):
    """특정 브랜드의 상품 목록."""
    async with AsyncSessionLocal() as session:
        brand = (
            await session.execute(select(Brand).where(Brand.id == brand_id))
        ).scalar_one_or_none()
        if not brand:
            raise HTTPException(404, "브랜드 없음")

        base = select(ProductRecord).where(ProductRecord.brand_id == brand_id)

        if platform:
            base = base.where(ProductRecord.platform.in_(platform))
        if status:
            base = base.where(ProductRecord.status.in_(status))

        if sort == "price_asc":
            base = base.order_by(ProductRecord.price.asc())
        elif sort == "price_desc":
            base = base.order_by(ProductRecord.price.desc())
        else:
            base = base.order_by(ProductRecord.posted_at.desc())

        total = (
            await session.execute(
                select(func.count()).select_from(base.subquery())
            )
        ).scalar() or 0

        offset = (page - 1) * limit
        rows = (await session.execute(base.offset(offset).limit(limit))).scalars().all()

        # 플랫폼별 평균가
        avg_q = (
            select(
                ProductRecord.platform,
                func.avg(ProductRecord.price).label("avg_price"),
                func.min(ProductRecord.price).label("min_price"),
                func.max(ProductRecord.price).label("max_price"),
                func.count().label("cnt"),
            )
            .where(ProductRecord.brand_id == brand_id)
            .group_by(ProductRecord.platform)
        )
        stats = (await session.execute(avg_q)).all()

    return {
        "brand": brand.name,
        "total": total,
        "page": page,
        "hasMore": (offset + limit) < total,
        "priceStats": [
            {
                "platform": s.platform,
                "avgPrice": round(s.avg_price),
                "minPrice": s.min_price,
                "maxPrice": s.max_price,
                "count": s.cnt,
            }
            for s in stats
        ],
        "items": [
            {
                "id": r.id,
                "platform": r.platform,
                "title": r.title,
                "price": r.price,
                "condition": r.condition,
                "status": r.status,
                "category": r.category,
                "imageUrl": r.image_url,
                "productUrl": r.product_url,
                "postedAt": r.posted_at,
            }
            for r in rows
        ],
    }
