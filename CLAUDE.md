# CLAUDE.md — Backend (FastAPI)

## 역할
중고 의류 통합 가격 비교 서비스의 백엔드.
플랫폼별 크롤러를 실행하고, 결과를 정규화하여 프론트엔드에 제공한다.

## 기술 스택
- **Framework**: FastAPI (Python 3.11+)
- **크롤링**: Playwright (JS 렌더링) + httpx + BeautifulSoup4 (정적)
- **DB**: PostgreSQL 15 (SQLAlchemy 2.0 async)
- **캐시**: Redis 7 (검색 결과 캐시, 60초 TTL)
- **작업 큐**: ARQ (Redis 기반 비동기 작업)
- **로깅**: loguru
- **설정**: pydantic-settings
- **패키지 매니저**: uv

## 디렉토리 구조
```
backend/
├── api/
│   ├── __init__.py
│   ├── deps.py             # 의존성 주입 (DB 세션, Redis 등)
│   └── routes/
│       ├── search.py       # GET /api/search
│       └── health.py       # GET /api/health
├── crawlers/
│   ├── base.py             # BaseCrawler 추상 클래스
│   ├── bungae.py           # 번개장터
│   ├── danggeun.py         # 당근마켓
│   ├── joonggonara.py      # 중고나라
│   └── manager.py          # 크롤러 등록 & 실행 조율
├── models/
│   └── product.py          # SQLAlchemy Product 모델
├── schemas/
│   └── product.py          # Pydantic 스키마
├── services/
│   ├── search.py           # 검색 서비스 (캐시 → 크롤 → 저장)
│   └── normalizer.py       # 데이터 정규화 로직
├── core/
│   ├── config.py           # Settings (pydantic-settings)
│   ├── database.py         # SQLAlchemy 엔진 & 세션
│   └── redis.py            # Redis 클라이언트
├── main.py                 # FastAPI 앱 진입점
├── pyproject.toml
└── .env.example
```

## 코딩 컨벤션

### 일반
- Python 3.11+ 타입 힌트 필수 (list, dict 소문자 generic 사용)
- 모든 I/O 함수는 `async def`
- 예외: `fastapi.HTTPException` 또는 커스텀 도메인 예외 사용
- 로깅: `from loguru import logger` — `print()` 금지

### 임포트 순서
1. 표준 라이브러리
2. 서드파티
3. 내부 모듈 (`from backend.xxx import ...`)

### 설정 관리
```python
# core/config.py
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    database_url: str
    redis_url: str = "redis://localhost:6379"
    cache_ttl: int = 60  # 초

    class Config:
        env_file = ".env"

settings = Settings()
```

## 크롤러 규칙

### BaseCrawler
```python
# crawlers/base.py
from abc import ABC, abstractmethod
from backend.schemas.product import Product

class BaseCrawler(ABC):
    platform: str   # "번개장터" 등 한국어 표시명
    platform_id: str  # "bungae" 등 영문 ID

    @abstractmethod
    async def search(self, keyword: str, page: int = 1) -> list[Product]:
        """검색 결과 반환. 예외 발생 시 빈 리스트 반환하지 말고 raise."""

    async def close(self) -> None:
        """리소스 정리 (Playwright 브라우저 등). 기본 구현은 no-op."""
```

### 크롤링 전략 결정 기준
| 플랫폼 | 방식 | 이유 |
|--------|------|------|
| 번개장터 | Playwright | React 렌더링 |
| 당근마켓 | httpx + BS4 | 서버사이드 렌더링 |
| 중고나라 | httpx + BS4 | 정적 HTML |
| 헬로마켓 | Playwright | JS 렌더링 |
| Vinted | httpx (API) | 공개 REST API 존재 |

### Playwright 크롤러 패턴
```python
from playwright.async_api import async_playwright

class BungaeCrawler(BaseCrawler):
    platform = "번개장터"
    platform_id = "bungae"

    async def search(self, keyword: str, page: int = 1) -> list[Product]:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            ctx = await browser.new_context(user_agent="Mozilla/5.0 ...")
            page_obj = await ctx.new_page()
            await page_obj.goto(f"https://m.bunjang.co.kr/search/products?q={keyword}&page={page}")
            await page_obj.wait_for_selector(".sc-product-card", timeout=10000)
            # 파싱 로직 ...
            await browser.close()
        return products
```

### httpx 크롤러 패턴
```python
import httpx
from bs4 import BeautifulSoup

class DanggeunCrawler(BaseCrawler):
    platform = "당근마켓"
    platform_id = "danggeun"
    BASE = "https://www.daangn.com"

    async def search(self, keyword: str, page: int = 1) -> list[Product]:
        async with httpx.AsyncClient(headers={"User-Agent": "Mozilla/5.0 ..."}) as client:
            resp = await client.get(f"{self.BASE}/search/articles?query={keyword}&page={page}")
            resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")
        # 파싱 로직 ...
        return products
```

## 정규화 규칙 (normalizer.py)

모든 크롤러 결과는 아래 `Product` 스키마로 변환해야 한다.

```python
# schemas/product.py
from pydantic import BaseModel
from enum import Enum

class Platform(str, Enum):
    bungae = "bungae"
    danggeun = "danggeun"
    joonggonara = "joonggonara"
    helloumarket = "helloumarket"
    vinted = "vinted"

class Condition(str, Enum):
    new = "new"
    like_new = "like_new"
    good = "good"
    fair = "fair"

class Product(BaseModel):
    id: str
    platform: Platform
    title: str
    price: int                  # 원화 (KRW). 외화는 변환 후 저장
    condition: Condition | None
    image_url: str | None
    product_url: str
    location: str | None
    seller_score: float | None  # 0.0 ~ 5.0
    posted_at: str              # ISO 8601
```

상태 문자열 매핑 예시:
```python
CONDITION_MAP = {
    "새상품": Condition.new,
    "거의새것": Condition.like_new,
    "상태좋음": Condition.good,
    "사용감있음": Condition.fair,
}
```

## API 라우트

### GET /api/search
```
Query Params:
  q         string   필수. 검색 키워드
  platform  string[] 선택. 필터할 플랫폼 ID (복수 가능)
  sort      string   선택. price_asc | price_desc | newest | seller_score
  min_price int      선택.
  max_price int      선택.
  page      int      선택. 기본 1
  limit     int      선택. 기본 20, 최대 50

Response 200:
{
  "keyword": "리바이스 501",
  "total": 134,
  "page": 1,
  "has_more": true,
  "items": [ Product, ... ]
}
```

## 캐시 전략
- 캐시 키: `search:{keyword}:{platform_ids_sorted}:{sort}:{page}`
- TTL: 60초
- Redis JSON 직렬화로 저장

## 에러 처리
- 크롤러 하나가 실패해도 나머지 결과는 반환 (partial success)
- 실패한 플랫폼은 응답 메타에 `failed_platforms: ["bungae"]` 로 표시
- 타임아웃: 크롤러당 15초 제한

## 환경변수 (.env.example)
```
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/secondhand
REDIS_URL=redis://localhost:6379
CACHE_TTL=60
```
