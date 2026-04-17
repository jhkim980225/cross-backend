import re
from collections import defaultdict

from fastapi import APIRouter, Query
from sqlalchemy import select

from backend.core.database import AsyncSessionLocal
from backend.models.product import ProductRecord

router = APIRouter(tags=["compare"])


def _normalize_title(title: str) -> str:
    """제목에서 사이즈, 상태 표기 등을 제거하고 핵심 품명만 추출."""
    t = title.strip()
    # 괄호 안 내용 제거: (L), [새상품], (BLUE GRAY) 등
    t = re.sub(r"[\[\(][^\]\)]*[\]\)]", "", t)
    # 사이즈 표기 제거
    t = re.sub(r"\b[XSML]{1,3}\b", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\b\d{2,3}\b", "", t)  # 28, 30, 105 같은 숫자
    # 상태/기타 키워드 제거
    noise = [
        "새상품", "택새상품", "택째새상품", "미착용", "최저가", "무신사",
        "급처", "판매", "팝니다", "인증셀러", "무료배송", "일괄",
    ]
    for n in noise:
        t = t.replace(n, "")
    # 연속 공백 정리
    t = re.sub(r"\s+", " ", t).strip()
    return t.lower()


def _make_group_key(normalized: str) -> str:
    """정규화된 제목에서 그룹 키 생성. 핵심 단어만 정렬하여 결합."""
    words = normalized.split()
    # 1글자 단어 제거
    words = [w for w in words if len(w) > 1]
    return " ".join(sorted(words))


@router.get("/compare")
async def compare_prices(
    q: str = Query(min_length=2, max_length=200),
    min_matches: int = Query(default=2, ge=2, le=10),
    limit: int = Query(default=20, ge=1, le=50),
):
    """동일 품목의 플랫폼별 가격 비교.

    제목 유사도 기반으로 같은 상품을 그룹핑하고,
    2개 이상 플랫폼에서 판매 중인 품목만 반환.
    """
    async with AsyncSessionLocal() as session:
        stmt = (
            select(ProductRecord)
            .where(
                ProductRecord.title.ilike(f"%{q}%"),
                ProductRecord.status == "on_sale",
                ProductRecord.price > 0,
            )
            .order_by(ProductRecord.price.asc())
        )
        rows = (await session.execute(stmt)).scalars().all()

    # 그룹핑
    groups: dict[str, list] = defaultdict(list)
    for r in rows:
        normalized = _normalize_title(r.title)
        key = _make_group_key(normalized)
        if not key:
            continue
        groups[key].append(r)

    # 2개 이상 플랫폼에서 판매 중인 그룹만 필터
    results = []
    for key, items in groups.items():
        platforms = set(i.platform for i in items)
        if len(platforms) < min_matches:
            continue

        prices_by_platform = defaultdict(list)
        for i in items:
            prices_by_platform[i.platform].append(i)

        platform_data = []
        for plat, plat_items in sorted(prices_by_platform.items()):
            prices = [i.price for i in plat_items]
            cheapest = min(plat_items, key=lambda x: x.price)
            platform_data.append({
                "platform": plat,
                "count": len(plat_items),
                "minPrice": min(prices),
                "maxPrice": max(prices),
                "avgPrice": round(sum(prices) / len(prices)),
                "cheapest": {
                    "id": cheapest.id,
                    "title": cheapest.title,
                    "price": cheapest.price,
                    "imageUrl": cheapest.image_url,
                    "productUrl": cheapest.product_url,
                    "condition": cheapest.condition,
                },
            })

        all_prices = [i.price for i in items]
        # 대표 제목: 가장 짧은 제목 사용
        rep_title = min(items, key=lambda x: len(x.title)).title

        results.append({
            "product": rep_title,
            "groupKey": key,
            "totalListings": len(items),
            "platformCount": len(platforms),
            "overallMin": min(all_prices),
            "overallMax": max(all_prices),
            "priceDiff": max(all_prices) - min(all_prices),
            "platforms": platform_data,
        })

    # 가격 차이가 큰 순으로 정렬
    results.sort(key=lambda x: x["priceDiff"], reverse=True)

    return {
        "keyword": q,
        "totalGroups": len(results),
        "comparisons": results[:limit],
    }
