from loguru import logger
from sqlalchemy import func, select, text, update

from backend.core.database import AsyncSessionLocal
from backend.models.brand import Brand
from backend.models.product import ProductRecord


def _is_ascii(s: str) -> bool:
    """문자열이 ASCII 문자로만 구성되어 있는지 확인."""
    try:
        s.encode("ascii")
        return True
    except UnicodeEncodeError:
        return False


async def match_brands(rematch: bool = False) -> int:
    """brand_id가 없는 상품들에 대해 브랜드 키워드 매칭 수행. 매칭 건수 반환.

    Args:
        rematch: True이면 기존 brand_id를 모두 초기화 후 재매칭
    """
    try:
        async with AsyncSessionLocal() as session:
            if rematch:
                await session.execute(
                    update(ProductRecord).values(brand_id=None)
                )
                logger.info("rematch 모드: 기존 brand_id 전체 초기화")

            # 전체 브랜드 로드
            brands = (await session.execute(select(Brand))).scalars().all()
            if not brands:
                return 0

            total_matched = 0
            for brand in brands:
                all_keywords = [brand.name]
                if brand.name_en:
                    all_keywords.append(brand.name_en)
                all_keywords.extend(brand.keywords)

                # 키워드를 길이 내림차순 정렬 (더 구체적인 키워드 우선 매칭)
                all_keywords.sort(key=len, reverse=True)

                for kw in all_keywords:
                    if _is_ascii(kw):
                        # 영문 키워드: PostgreSQL 정규식 ~* 로 단어 경계 매칭
                        pattern = rf"\y{kw}\y"
                        stmt = (
                            update(ProductRecord)
                            .where(
                                ProductRecord.brand_id.is_(None),
                                ProductRecord.title.op("~*")(pattern),
                            )
                            .values(brand_id=brand.id)
                        )
                    else:
                        # 한국어 키워드: contains 방식 유지
                        stmt = (
                            update(ProductRecord)
                            .where(
                                ProductRecord.brand_id.is_(None),
                                func.lower(ProductRecord.title).contains(kw.lower()),
                            )
                            .values(brand_id=brand.id)
                        )
                    result = await session.execute(stmt)
                    total_matched += result.rowcount

            await session.commit()
            logger.info(f"브랜드 매칭 완료: {total_matched}건 업데이트")
            return total_matched
    except Exception as e:
        logger.error(f"브랜드 매칭 실패: {e}")
        return 0


async def get_brand_product_counts() -> dict[int, int]:
    """브랜드별 상품 수 조회."""
    try:
        async with AsyncSessionLocal() as session:
            q = (
                select(ProductRecord.brand_id, func.count())
                .where(ProductRecord.brand_id.is_not(None))
                .group_by(ProductRecord.brand_id)
            )
            rows = (await session.execute(q)).all()
            return {brand_id: cnt for brand_id, cnt in rows}
    except Exception:
        return {}
