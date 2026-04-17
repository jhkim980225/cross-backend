from abc import ABC, abstractmethod

from backend.schemas.product import Product


class BaseCrawler(ABC):
    platform: str
    platform_id: str

    @abstractmethod
    async def search(self, keyword: str, page: int = 1) -> list[Product]:
        """검색 결과 반환. 예외 발생 시 빈 리스트 반환하지 말고 raise."""

    async def close(self) -> None:
        """리소스 정리. 기본 구현은 no-op."""
