from fastapi import APIRouter, Query

from backend.schemas.product import SearchResponse
from backend.services.search import search_products

router = APIRouter()


@router.get("/search", response_model=SearchResponse, response_model_by_alias=True)
async def search(
    keyword: str = Query(None, min_length=1, max_length=100),
    q: str = Query(None, min_length=1, max_length=100),
    platform: list[str] | None = Query(default=None),
    sort: str = Query(
        default="newest",
        pattern="^(price_asc|price_desc|newest|latest|seller_score)$",
    ),
    min_price: int | None = Query(default=None, ge=0),
    max_price: int | None = Query(default=None, ge=0),
    page: int = Query(default=1, ge=1),
    size: int | None = Query(default=None, ge=1, le=50),
    limit: int = Query(default=20, ge=1, le=50),
    status: list[str] | None = Query(default=None),
    category: str | None = Query(default=None),
) -> SearchResponse:
    search_keyword = keyword or q
    if not search_keyword:
        from fastapi import HTTPException
        raise HTTPException(status_code=422, detail="keyword 또는 q 파라미터 필수")

    actual_sort = "newest" if sort == "latest" else sort
    actual_limit = size if size is not None else limit

    return await search_products(
        keyword=search_keyword,
        platforms=platform,
        sort=actual_sort,
        min_price=min_price,
        max_price=max_price,
        page=page,
        limit=actual_limit,
        status=status,
        category=category,
    )
