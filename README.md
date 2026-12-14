# tiktok-rotate-captcha

Solver of the TikTok **rotate captcha** for [Playwright](https://playwright.dev/python/) (async API).
The rotation angle is computed locally from screenshots — no external captcha-solving services, no API keys.

The rotate captcha shows a picture with a circle in the middle that is turned relative to the rest of the
picture. Dragging the slider rotates it; the task is to line the circle up with the outer ring.

> **Status: alpha.** The solver is tested on a local mock of the captcha. TikTok changes its markup
> from time to time; you can pass your own selectors (see below) without waiting for an update. Other captcha types (puzzle slider,
> "select 2 objects") are not supported.

## Installation

```bash
pip install git+https://github.com/AlexandReznik/tiktok-rotate-captcha-solver.git
playwright install chromium
```

## Usage

```python
from tiktok_rotate_captcha import RotateCaptchaSolver, captcha_present

solver = RotateCaptchaSolver(attempts=3)

if await captcha_present(page):          # page: playwright.async_api.Page
    solved = await solver.solve(page)    # True if the captcha disappeared
    if not solved:
        ...                              # e.g. ask the user to solve it manually
```

`solve()` returns `False` without touching the page if the captcha is not a rotate one.
If your app detects the captcha differently, pass your own check:
`await solver.solve(page, still_visible=my_async_check)`.

### Your own selectors

By default the solver uses built-in TikTok selectors. If TikTok changes its markup, or your captcha
looks different, pass your own selectors instead of editing the library:

```python
solver = RotateCaptchaSolver(
    container_selector=".my-captcha",   # element with the images and the slider (str or list of str)
    handle_selector=".my-slider-knob",  # slider handle, looked up inside the container
    iframe_selector="",                 # optional: iframe with the captcha; "" = do not look for an iframe
)

if await solver.is_present(page):       # checks with the solver's selectors
    solved = await solver.solve(page)
```

Every selector is optional: the ones you do not pass keep their built-in values, so you can replace
only the one that stopped working. `captcha_present(page, ".my-captcha")` also accepts a selector.

Logs go to the standard `logging` logger `tiktok_rotate_captcha` (`DEBUG` shows angles and slider moves).

A full example is in [`examples/basic.py`](examples/basic.py).

### Image math only

The angle estimation does not need a browser:

```python
from PIL import Image
from tiktok_rotate_captcha import misalignment

img = Image.open("captcha.png")
angle = misalignment(img, cx=106, cy=106, r_in=68)  # degrees, clockwise, in (-180, 180]
```

## How it works

1. **Find the angle.** Compare the colours just inside and just outside the border of the inner circle
   and find the rotation at which they match.
2. **Calibrate the slider.** Press the slider, move it a few pixels and measure on screenshots how many
   degrees the inner circle and the outer ring turn per pixel. This makes the solver independent of the
   direction and speed TikTok uses (only the inner circle may turn, or both in opposite directions).
3. **Move and verify.** Drag the slider to the computed position with human-like movement, re-check the
   alignment on a screenshot, correct if needed and release.

If the captcha is still visible, TikTok shows a new challenge and the solver tries again
(`attempts` times).

## Development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
playwright install chromium
pytest
```

## Disclaimer

Automated solving of captchas may violate the terms of service of the website.
Use the library responsibly and only where you are allowed to.

## License

MIT
