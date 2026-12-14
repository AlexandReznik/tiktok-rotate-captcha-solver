"""Playwright (async) solver of the TikTok rotate captcha."""
from __future__ import annotations

import asyncio
import io
import logging
import random
from typing import Awaitable, Callable, Optional, Sequence, Union

from PIL import Image
from playwright.async_api import Locator, Page

from .geometry import best_shift, norm_angle, ring_profiles
from .selectors import CAPTCHA_PRESENT_SELECTOR, CONTAINER_SELECTORS, HANDLE_SELECTOR, IFRAME_SELECTOR

logger = logging.getLogger("tiktok_rotate_captcha")


class NotRotateCaptcha(Exception):
    """The visible captcha is not a rotate captcha (e.g. a puzzle or "select 2 objects")."""


def _center(b: dict) -> tuple:
    return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2


async def _visible(loc: Locator) -> bool:
    try:
        return await loc.first.is_visible()
    except Exception:
        return False


def _as_list(selectors: Union[str, Sequence[str], None]) -> Optional[list]:
    if selectors is None:
        return None
    if isinstance(selectors, str):
        return [selectors]
    return list(selectors)


async def captcha_present(page: Page, selector: Optional[str] = None) -> bool:
    """
    True if a captcha is visible on the page.

    :param selector: your own CSS selector of the captcha; by default the built-in TikTok selectors are used
    """
    return await _visible(page.locator(selector or CAPTCHA_PRESENT_SELECTOR))


class RotateCaptchaSolver:
    """
    Solves the TikTok rotate captcha in a Playwright page::

        solver = RotateCaptchaSolver()
        if await captcha_present(page):
            solved = await solver.solve(page)

    The rotation angle is computed locally from screenshots; no external services are used.
    """

    def __init__(
        self,
        attempts: int = 3,
        alignment_tolerance: float = 2.0,
        *,
        container_selector: Union[str, Sequence[str], None] = None,
        handle_selector: Optional[str] = None,
        iframe_selector: Optional[str] = None,
    ) -> None:
        """
        :param attempts: how many challenges to try before giving up (TikTok shows a new one after a failure)
        :param alignment_tolerance: residual misalignment in degrees that is considered aligned
        :param container_selector: CSS selector (or list of selectors, tried in order) of the element that
                                   contains the captcha images and the slider; default: built-in TikTok selectors
        :param handle_selector: CSS selector of the slider handle, looked up inside the container;
                                default: built-in TikTok selectors
        :param iframe_selector: CSS selector of the iframe the captcha may be rendered in;
                                default: built-in TikTok selector. Pass "" to never look for an iframe.

        Selectors you do not pass keep their built-in values, so you can override only the one that broke.
        """
        self.attempts = attempts
        self.alignment_tolerance = alignment_tolerance
        self.container_selectors = _as_list(container_selector) or list(CONTAINER_SELECTORS)
        self.handle_selector = handle_selector or HANDLE_SELECTOR
        self.iframe_selector = IFRAME_SELECTOR if iframe_selector is None else iframe_selector
        custom = container_selector is not None or iframe_selector is not None
        self.present_selector = (
            ", ".join(s for s in [self.iframe_selector, *self.container_selectors] if s)
            if custom else CAPTCHA_PRESENT_SELECTOR
        )

    async def is_present(self, page: Page) -> bool:
        """True if the captcha is visible on the page (using this solver's selectors)."""
        return await captcha_present(page, self.present_selector)

    async def solve(
        self,
        page: Page,
        still_visible: Optional[Callable[[], Awaitable[bool]]] = None,
    ) -> bool:
        """
        Try to solve the captcha currently shown on `page`.

        :param still_visible: optional coroutine function telling whether the captcha is still shown;
                              by default :meth:`is_present` is used
        :return: True if the captcha disappeared, False otherwise (including "not a rotate captcha")
        """
        is_visible = still_visible or (lambda: self.is_present(page))
        for attempt in range(1, self.attempts + 1):
            logger.info("solving rotate captcha (attempt %d/%d)", attempt, self.attempts)
            try:
                await self._solve_once(page)
            except NotRotateCaptcha as e:
                logger.info("%s", e)
                return False
            except Exception as e:
                logger.warning("could not solve captcha: %s", e)
            await asyncio.sleep(random.uniform(2.5, 3.5))
            if not await is_visible():
                logger.info("captcha solved")
                return True
            logger.info("captcha is still visible")
            await asyncio.sleep(random.uniform(1.5, 2.5))  # TikTok loads a new challenge
        return False

    # ---- dom ------------------------------------------------------------------
    async def _root(self, page: Page) -> Locator:
        if self.iframe_selector and await _visible(page.locator(self.iframe_selector)):
            return page.frame_locator(self.iframe_selector).first.locator("body")
        for sel in self.container_selectors:
            loc = page.locator(sel).locator("visible=true")
            if await _visible(loc):
                return loc.first
        raise RuntimeError("captcha container not found")

    async def _images(self, root: Locator) -> list:
        """Visible captcha images (img/canvas) with their bounding boxes, waiting until loaded."""
        result: list = []
        for _ in range(20):
            locs = root.locator("img, canvas")
            result, loading = [], False
            for i in range(await locs.count()):
                loc = locs.nth(i)
                try:
                    if not await loc.is_visible():
                        continue
                    box = await loc.bounding_box()
                    loaded = await loc.evaluate(
                        "el => el.tagName !== 'IMG' || (el.complete && el.naturalWidth > 0)")
                except Exception:
                    continue
                if not box or box["width"] < 40 or box["height"] < 40:
                    continue
                loading = loading or not loaded
                result.append({"loc": loc, "box": box})
            if result and not loading:
                return result
            await asyncio.sleep(0.5)
        if not result:
            raise RuntimeError("captcha images not found")
        return result

    @staticmethod
    def _rotate_pair(images: list):
        """Rotate captcha = two concentric images (outer ring + smaller inner circle)."""
        for a in images:
            for b in images:
                if a is b:
                    continue
                (ax, ay), (bx, by) = _center(a["box"]), _center(b["box"])
                if abs(ax - bx) < 10 and abs(ay - by) < 10 and b["box"]["width"] < a["box"]["width"] * 0.9:
                    return a, b
        return None

    # ---- solving ----------------------------------------------------------------
    async def _solve_once(self, page: Page) -> None:
        root = await self._root(page)
        images = await self._images(root)
        handle = root.locator(self.handle_selector).locator("visible=true").first
        pair = self._rotate_pair(images)
        if not pair or not await _visible(handle):
            raise NotRotateCaptcha("not a rotate captcha")
        outer, inner = pair
        clip = outer["box"]
        icx, icy = _center(inner["box"])
        geom = (icx - clip["x"], icy - clip["y"], inner["box"]["width"] / 2, outer["box"]["width"] / 2)

        s0 = await self._profiles(page, clip, *geom)
        need = best_shift(s0["inner_seam"], s0["outer_seam"])
        logger.debug("inner circle must turn by %d° relative to the outer ring", need)

        handle_box = await handle.bounding_box()
        track_w = await handle.evaluate(
            """el => {
                const w = el.getBoundingClientRect().width;
                let p = el.parentElement;
                while (p && p.getBoundingClientRect().width < w * 3) p = p.parentElement;
                return (p || el).getBoundingClientRect().width;
            }""")
        max_dx = track_w - handle_box["width"]
        sx, sy = await self._press(page, handle)
        try:
            # calibration: how many degrees the images turn per pixel of slider movement
            probe = max(10.0, min(30.0, max_dx * 0.12))
            x = await self._move_x(page, sx, sx + probe, sy)
            await asyncio.sleep(0.3)
            s1 = await self._profiles(page, clip, *geom)
            turn_in = norm_angle(best_shift(s0["inner_tex"], s1["inner_tex"]))
            turn_out = norm_angle(best_shift(s0["outer_tex"], s1["outer_tex"]))
            rate = (turn_in - turn_out) / probe
            logger.debug("calibration: %.0fpx -> inner %+.0f°, outer %+.0f° (%+.2f°/px)",
                         probe, turn_in, turn_out, rate)
            if abs(rate) < 0.1:
                raise RuntimeError("moving the slider does not rotate the image")

            remaining = need - (turn_in - turn_out)
            candidates = [probe + (remaining + 360 * k) / rate for k in range(-4, 5)]
            valid = [d for d in candidates if 0 <= d <= max_dx]
            if not valid:
                raise RuntimeError("target position is outside the slider track")
            target = min(valid, key=lambda d: (d < probe, abs(d - probe)))  # prefer moving forward
            logger.debug("moving slider to %.0fpx of %.0fpx", target, max_dx)
            x = await self._move_x(page, x, sx + target, sy)

            for _ in range(2):  # closed-loop correction
                await asyncio.sleep(0.3)
                st = await self._profiles(page, clip, *geom)
                err = norm_angle(best_shift(st["inner_seam"], st["outer_seam"]))
                if abs(err) <= self.alignment_tolerance or abs(err) > 40:  # aligned, or unreliable
                    break
                nx = min(max(x + err / rate, sx), sx + max_dx)
                logger.debug("correction: %+.0f° -> %+.1fpx", err, nx - x)
                x = await self._move_x(page, x, nx, sy)
            await asyncio.sleep(random.uniform(0.2, 0.4))
        finally:
            await page.mouse.up()

    async def _profiles(self, page: Page, clip: dict, cx: float, cy: float, r_in: float, r_out: float) -> dict:
        """Screenshot of the captcha picture -> colour profiles (geometry is given in CSS px)."""
        png = await page.screenshot(clip=clip)
        img = Image.open(io.BytesIO(png)).convert("RGB")
        k = img.width / clip["width"]  # device pixels per CSS pixel
        return ring_profiles(img, cx * k, cy * k, r_in * k, r_out * k)

    # ---- mouse ------------------------------------------------------------------
    async def _press(self, page: Page, handle: Locator) -> tuple:
        box = await handle.bounding_box()
        if not box:
            raise RuntimeError("slider handle not found")
        sx, sy = _center(box)
        await page.mouse.move(sx - random.uniform(5, 15), sy + random.uniform(-4, 4), steps=4)
        await page.mouse.move(sx, sy, steps=3)
        await page.mouse.down()
        await asyncio.sleep(random.uniform(0.1, 0.25))
        return sx, sy

    async def _move_x(self, page: Page, x0: float, x1: float, y: float) -> float:
        """Human-like horizontal movement: ease-out with slight vertical jitter."""
        steps = max(6, min(40, int(abs(x1 - x0) / 6)))
        for i in range(1, steps + 1):
            ease = 1 - (1 - i / steps) ** 3
            await page.mouse.move(x0 + (x1 - x0) * ease, y + random.uniform(-1.5, 1.5))
            await asyncio.sleep(random.uniform(0.008, 0.03))
        return x1
