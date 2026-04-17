from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://user:password@localhost:5432/secondhand"
    redis_url: str = "redis://localhost:6379"
    cache_ttl: int = 1800
    crawl_interval: int = 3600

    model_config = {"env_file": ".env"}


settings = Settings()
