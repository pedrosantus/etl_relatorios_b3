from playwright.async_api import async_playwright
from contextlib import asynccontextmanager

@asynccontextmanager
async def browser_session():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        page = await browser.new_page()
        try:
            yield page
        finally:
            await browser.close()