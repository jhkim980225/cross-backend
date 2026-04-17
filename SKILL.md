# SKILL.md — Backend 개발 패턴

## 1. FastAPI 앱 진입점

```python
# main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from backend.api.routes import search, health
from backend.core.config import settings

@asynccontextmanager
async def lifespan(app: FastAPI):
    # 시작 시: Playwright 브라우저 풀 초기화 등
    yield
    # 종료 시: 리소스 정리

app = FastAPI(title="중고 가격 비교 API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(search.router, prefix="/api")
app.include_router(health.router, prefix="/api")
```

## 2. 검색 서비스 (캐시 → 크롤 → 반환)

```python
# services/search.py
import asyncio
import json
from loguru import logger
from backend.core.redis import get_redis
from backend.crawlers.manager import CrawlerManager
from backend.schemas.product import Product, SearchResponse

async def search_products(
    keyword: str,
    platforms: list[str] | None,
    sort: str,
    page: int,
    limit: int,
) -> SearchResponse:
    cache_key = _make_cache_key(keyword, platforms, sort, page)
    redis = await get_redis()

    # 1. 캐시 확인
    cached = await redis.get(cache_key)
    if cached:
        return SearchResponse.model_validate_json(cached)

    # 2. 크롤러 병렬 실행
    manager = CrawlerManager(platforms)
    results, failed = await manager.search_all(keyword, page)

    # 3. 정렬
    items = _sort_items(results, sort)

    response = SearchResponse(
        keyword=keyword,
        total=len(items),
        page=page,
        has_more=len(items) >= limit,
        failed_platforms=failed,
        items=items[: limit],
    )

    # 4. 캐시 저장
    await redis.setex(cache_key, 60, response.model_dump_json())
    return response

def _make_cache_key(keyword, platforms, sort, page) -> str:
    p = ":".join(sorted(platforms or []))
    return f"search:{keyword}:{p}:{sort}:{page}"

def _sort_items(items: list[Product], sort: str) -> list[Product]:
    if sort == "price_asc":
        return sorted(items, key=lambda x: x.price)
    if sort == "price_desc":
        return sorted(items, key=lambda x: x.price, reverse=True)
    if sort == "newest":
        return sorted(items, key=lambda x: x.posted_at, reverse=True)
    if sort == "seller_score":
        return sorted(items, key=lambda x: x.seller_score or 0, reverse=True)
    return items
```

## 3. 크롤러 매니저 (병렬 실행 + 부분 실패 허용)

```python
# crawlers/manager.py
import asyncio
from loguru import logger
from backend.crawlers.base import BaseCrawler
from backend.crawlers.bungae import BungaeCrawler
from backend.crawlers.danggeun import DanggeunCrawler
from backend.crawlers.joonggonara import JoonggonaraCrawler
from backend.schemas.product import Product

ALL_CRAWLERS: dict[str, type[BaseCrawler]] = {
    "bungae": BungaeCrawler,
    "danggeun": DanggeunCrawler,
    "joonggonara": JoonggonaraCrawler,
}

class CrawlerManager:
    def __init__(self, platforms: list[str] | None):
        ids = platforms if platforms else list(ALL_CRAWLERS.keys())
        self.crawlers = [ALL_CRAWLERS[p]() for p in ids if p in ALL_CRAWLERS]

    async def search_all(self, keyword: str, page: int) -> tuple[list[Product], list[str]]:
        tasks = [self._safe_search(c, keyword, page) for c in self.crawlers]
        results = await asyncio.gather(*tasks)

        all_items: list[Product] = []
        failed: list[str] = []
        for crawler, (items, error) in zip(self.crawlers, results):
            if error:
                failed.append(crawler.platform_id)
            else:
                all_items.extend(items)
        return all_items, failed

    async def _safe_search(
        self, crawler: BaseCrawler, keyword: str, page: int
    ) -> tuple[list[Product], Exception | None]:
        try:
            items = await asyncio.wait_for(crawler.search(keyword, page), timeout=15.0)
            return items, None
        except Exception as e:
            logger.warning(f"[{crawler.platform_id}] 크롤링 실패: {e}")
            return [], e
```

## 4. Redis 클라이언트 설정

```python
# core/redis.py
import redis.asyncio as aioredis
from backend.core.config import settings

_redis: aioredis.Redis | None = None

async def get_redis() -> aioredis.Redis:
    global _redis
    if _redis is None:
        _redis = aioredis.from_url(settings.redis_url, decode_responses=True)
    return _redis
```

## 5. SQLAlchemy 비동기 DB 설정

```python
# core/database.py
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from backend.core.config import settings

engine = create_async_engine(settings.database_url, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)

async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        yield session
```

## 6. 검색 라우트

```python
# api/routes/search.py
from fastapi import APIRouter, Query, Depends
from backend.schemas.product import SearchResponse
from backend.services.search import search_products

router = APIRouter()

@router.get("/search", response_model=SearchResponse)
async def search(
    q: str = Query(..., min_length=1, max_length=100),
    platform: list[str] | None = Query(default=None),
    sort: str = Query(default="newest", pattern="^(price_asc|price_desc|newest|seller_score)$"),
    min_price: int | None = Query(default=None, ge=0),
    max_price: int | None = Query(default=None, ge=0),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=50),
):
    return await search_products(q, platform, sort, page, limit)
```

## 7. Playwright 헬퍼 유틸

```python
# crawlers/utils.py
from playwright.async_api import Page

async def scroll_to_load(page: Page, times: int = 3) -> None:
    """무한 스크롤 페이지에서 콘텐츠 로드"""
    for _ in range(times):
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await page.wait_for_timeout(1000)

async def safe_text(page: Page, selector: str, default: str = "") -> str:
    el = page.locator(selector).first
    try:
        return (await el.text_content(timeout=3000) or default).strip()
    except Exception:
        return default
```

## 8. Docker Compose

```yaml
# docker-compose.yml
services:
  backend:
    build: ./backend
    ports: ["8000:8000"]
    environment:
      - DATABASE_URL=postgresql+asyncpg://user:pass@db:5432/secondhand
      - REDIS_URL=redis://redis:6379
    depends_on: [db, redis]

  frontend:
    build: ./frontend
    ports: ["3000:3000"]
    environment:
      - NEXT_PUBLIC_API_URL=http://localhost:8000

  db:
    image: postgres:15-alpine
    environment:
      POSTGRES_USER: user
      POSTGRES_PASSWORD: pass
      POSTGRES_DB: secondhand
    volumes: ["pgdata:/var/lib/postgresql/data"]

  redis:
    image: redis:7-alpine

volumes:
  pgdata:
```
