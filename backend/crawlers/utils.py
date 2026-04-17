from playwright.async_api import Page


async def scroll_to_load(page: Page, times: int = 3) -> None:
    """무한 스크롤 페이지에서 콘텐츠 로드."""
    for _ in range(times):
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await page.wait_for_timeout(1000)


async def safe_text(page: Page, selector: str, default: str = "") -> str:
    """셀렉터에서 텍스트 추출. 실패 시 기본값 반환."""
    el = page.locator(selector).first
    try:
        return (await el.text_content(timeout=3000) or default).strip()
    except Exception:
        return default
