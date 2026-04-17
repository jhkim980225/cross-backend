from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from backend.api.routes import alerts, brand, compare, health, price_history, search, stats
from backend.core.database import engine
from backend.core.redis import close_redis
from backend.models.product import Base
from backend.models.brand import Brand  # noqa: F401
from backend.models.price_history import PriceHistory  # noqa: F401
from backend.models.price_alert import PriceAlert  # noqa: F401
from backend.services.scheduler import start_scheduler, stop_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("서버 시작")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("DB 테이블 준비 완료")
    await start_scheduler()
    yield
    await stop_scheduler()
    await close_redis()
    logger.info("서버 종료")


app = FastAPI(title="중고 가격 비교 API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173", "http://localhost:5174", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(search.router, prefix="/api")
app.include_router(health.router, prefix="/api")
app.include_router(brand.router, prefix="/api")
app.include_router(stats.router, prefix="/api")
app.include_router(price_history.router, prefix="/api")
app.include_router(alerts.router, prefix="/api")
app.include_router(compare.router, prefix="/api")
