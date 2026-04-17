from backend.schemas.product import Condition

CONDITION_MAP: dict[str, Condition] = {
    "새상품": Condition.new,
    "새 상품": Condition.new,
    "미개봉": Condition.new,
    "거의새것": Condition.like_new,
    "거의 새 것": Condition.like_new,
    "S급": Condition.like_new,
    "상태좋음": Condition.good,
    "상태 좋음": Condition.good,
    "A급": Condition.good,
    "사용감있음": Condition.fair,
    "사용감 있음": Condition.fair,
    "B급": Condition.fair,
}


def normalize_condition(raw: str | None) -> Condition | None:
    if not raw:
        return None
    cleaned = raw.strip().replace(" ", "")
    for key, value in CONDITION_MAP.items():
        if key.replace(" ", "") == cleaned:
            return value
    return None


def normalize_image_url(url: str | None, base_url: str = "") -> str | None:
    if not url:
        return None
    if url.startswith("http"):
        return url
    return f"{base_url}{url}"


def normalize_price(price_text: str) -> int:
    digits = "".join(c for c in price_text if c.isdigit())
    return int(digits) if digits else 0
