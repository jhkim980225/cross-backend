from datetime import datetime, timezone

from loguru import logger
from sqlalchemy import or_, select, update

from backend.core.database import AsyncSessionLocal
from backend.models.price_alert import PriceAlert
from backend.models.product import ProductRecord


async def check_alerts() -> list[tuple[int, int]]:
    """활성 가격 알림을 확인하고 조건에 맞는 상품이 있으면 트리거.

    Returns:
        (alert_id, matched_count) 튜플 리스트
    """
    triggered: list[tuple[int, int]] = []

    try:
        async with AsyncSessionLocal() as session:
            # 활성 알림 조회
            alerts = (
                await session.execute(
                    select(PriceAlert).where(PriceAlert.is_active.is_(True))
                )
            ).scalars().all()

            if not alerts:
                return triggered

            now = datetime.now(timezone.utc)

            for alert in alerts:
                # 매칭 조건 구성
                conditions = [
                    ProductRecord.price <= alert.target_price,
                    ProductRecord.status == "on_sale",
                ]

                # keyword 또는 brand_id 기반 필터
                match_filters = []
                if alert.keyword:
                    match_filters.append(
                        ProductRecord.title.ilike(f"%{alert.keyword}%")
                    )
                if alert.brand_id is not None:
                    match_filters.append(ProductRecord.brand_id == alert.brand_id)

                if not match_filters:
                    continue

                query = (
                    select(ProductRecord.id)
                    .where(*conditions)
                    .where(or_(*match_filters))
                )
                matched_ids = (await session.execute(query)).scalars().all()
                matched_count = len(matched_ids)

                if matched_count > 0:
                    await session.execute(
                        update(PriceAlert)
                        .where(PriceAlert.id == alert.id)
                        .values(last_triggered_at=now)
                    )
                    triggered.append((alert.id, matched_count))
                    logger.info(
                        f"[알림] alert_id={alert.id} 트리거: {matched_count}건 매칭"
                    )

            await session.commit()

        if triggered:
            logger.info(f"가격 알림 체크 완료: {len(triggered)}건 트리거")
        else:
            logger.info("가격 알림 체크 완료: 트리거된 알림 없음")

    except Exception as e:
        logger.error(f"가격 알림 체크 실패: {e}")

    return triggered
