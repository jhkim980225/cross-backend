"""브랜드 시드 데이터 등록 스크립트."""
import asyncio
import sys
sys.path.insert(0, ".")

from backend.core.database import AsyncSessionLocal, engine
from backend.models.product import Base
from backend.models.brand import Brand
from sqlalchemy import select


BRANDS = [
    {"name": "리바이스", "name_en": "Levi's", "keywords": ["리바이스", "levis", "levi's"], "category": "의류"},
    {"name": "나이키", "name_en": "Nike", "keywords": ["나이키", "nike"], "category": "의류"},
    {"name": "아디다스", "name_en": "Adidas", "keywords": ["아디다스", "adidas"], "category": "의류"},
    {"name": "구찌", "name_en": "Gucci", "keywords": ["구찌", "gucci"], "category": "명품"},
    {"name": "트릴리온", "name_en": "Trillion", "keywords": ["트릴리온", "trillion"], "category": "의류"},
    {"name": "뉴발란스", "name_en": "New Balance", "keywords": ["뉴발란스", "new balance", "뉴발"], "category": "의류"},
    {"name": "스투시", "name_en": "Stussy", "keywords": ["스투시", "stussy", "스투씨"], "category": "스트릿"},
    {"name": "칼하트", "name_en": "Carhartt", "keywords": ["칼하트", "carhartt"], "category": "워크웨어"},
    {"name": "디스이즈네버댓", "name_en": "thisisneverthat", "keywords": ["디스이즈네버댓", "디네댓", "thisisneverthat"], "category": "스트릿"},
    {"name": "커버낫", "name_en": "Covernat", "keywords": ["커버낫", "covernat"], "category": "스트릿"},
    {"name": "무신사 스탠다드", "name_en": "Musinsa Standard", "keywords": ["무신사 스탠다드", "무신사스탠다드", "musinsa standard"], "category": "의류"},
    {"name": "랄프로렌", "name_en": "Ralph Lauren", "keywords": ["랄프로렌", "ralph lauren", "폴로"], "category": "의류"},
    {"name": "더블알엘", "name_en": "RRL", "keywords": ["더블알엘", "rrl"], "category": "의류"},
    {"name": "디스커버리", "name_en": "Discovery", "keywords": ["디스커버리", "discovery"], "category": "아웃도어"},
    {"name": "노스페이스", "name_en": "The North Face", "keywords": ["노스페이스", "north face", "TNF"], "category": "아웃도어"},
    {"name": "파타고니아", "name_en": "Patagonia", "keywords": ["파타고니아", "patagonia"], "category": "아웃도어"},
    {"name": "유니클로", "name_en": "Uniqlo", "keywords": ["유니클로", "uniqlo"], "category": "SPA"},
    {"name": "자라", "name_en": "Zara", "keywords": ["자라", "zara"], "category": "SPA"},
    {"name": "피어오브갓", "name_en": "Fear of God", "keywords": ["피어오브갓", "피오갓", "fear of god", "fog", "에센셜"], "category": "스트릿"},
    {"name": "스톤아일랜드", "name_en": "Stone Island", "keywords": ["스톤아일랜드", "stone island"], "category": "명품"},
]


async def main():
    async with AsyncSessionLocal() as session:
        for b in BRANDS:
            existing = (
                await session.execute(select(Brand).where(Brand.name == b["name"]))
            ).scalar_one_or_none()
            if existing:
                print(f"  skip: {b['name']} (이미 존재)")
                continue
            brand = Brand(**b)
            session.add(brand)
            print(f"  add: {b['name']}")
        await session.commit()
    print(f"\n총 {len(BRANDS)}개 브랜드 시드 완료")


asyncio.run(main())
