"""Open TikTok and solve the rotate captcha if it shows up."""
import asyncio
import logging

from playwright.async_api import async_playwright

from tiktok_rotate_captcha import RotateCaptchaSolver, captcha_present


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    solver = RotateCaptchaSolver(attempts=3)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False)
        page = await browser.new_page()
        await page.goto("https://www.tiktok.com/search/video?q=travel")
        await page.wait_for_timeout(5000)

        if await captcha_present(page):
            solved = await solver.solve(page)
            print("solved" if solved else "not solved – solve it manually")
        else:
            print("no captcha")
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
