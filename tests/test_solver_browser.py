"""
End-to-end test of the solver on a local mock of the rotate captcha (no TikTok involved).

The mock draws an outer picture and an inner circle on canvases; dragging the slider rotates
the images with a configurable ratio. Requires a Playwright Chromium (`playwright install chromium`).
"""
import pytest

from tiktok_rotate_captcha import NotRotateCaptcha, RotateCaptchaSolver

playwright_api = pytest.importorskip("playwright.async_api")


def mock_html(init: float, rate_inner: float, rate_outer: float) -> str:
    return f"""<body style='margin:20px'>
<div class='captcha-verify-container' style='width:340px'>
  <div style='position:relative;width:212px;height:212px'>
    <canvas id=o width=212 height=212 style='position:absolute;left:0;top:0'></canvas>
    <canvas id=i width=136 height=136 style='position:absolute;left:38px;top:38px;border-radius:50%'></canvas>
  </div>
  <div style='width:340px;height:40px;background:#ccc'>
    <div class='secsdk-captcha-drag-icon' style='width:40px;height:40px;background:#333;position:relative'></div>
  </div>
</div>
<script>
const src = document.createElement('canvas'); src.width = src.height = 212;
const g = src.getContext('2d');
let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
g.fillStyle = '#8ab'; g.fillRect(0, 0, 212, 212);
for (let k = 0; k < 60; k++) {{
  g.fillStyle = `hsl(${{rnd() * 360}},60%,${{30 + rnd() * 50}}%)`;
  g.beginPath(); g.ellipse(rnd() * 212, rnd() * 212, 8 + rnd() * 40, 5 + rnd() * 25, rnd() * 3, 0, 7); g.fill();
}}
const og = document.getElementById('o').getContext('2d'), ig = document.getElementById('i').getContext('2d');
window.state = {{x: 0}};
function draw() {{
  const x = state.x, ai = ({init} + {rate_inner} * x) * Math.PI / 180, ao = ({rate_outer} * x) * Math.PI / 180;
  og.save(); og.clearRect(0, 0, 212, 212); og.translate(106, 106); og.rotate(ao); og.drawImage(src, -106, -106); og.restore();
  ig.save(); ig.clearRect(0, 0, 136, 136); ig.translate(68, 68); ig.rotate(ai); ig.drawImage(src, -106, -106); ig.restore();
  document.querySelector('.secsdk-captcha-drag-icon').style.left = x + 'px';
}}
draw();
const h = document.querySelector('.secsdk-captcha-drag-icon'); let sx = null;
h.addEventListener('mousedown', e => {{ sx = e.clientX - state.x; }});
document.addEventListener('mousemove', e => {{ if (sx !== null) {{ state.x = Math.max(0, Math.min(300, e.clientX - sx)); draw(); }} }});
document.addEventListener('mouseup', () => {{
  if (sx === null) return; sx = null;
  // like TikTok: the captcha disappears when the residual angle is small enough
  if (Math.abs(relative()) <= 5) document.querySelector('.captcha-verify-container').remove();
}});
window.relative = () => (((({init} + {rate_inner} * state.x) - ({rate_outer} * state.x)) % 360) + 540) % 360 - 180;
</script></body>"""


@pytest.fixture
async def page():
    async with playwright_api.async_playwright() as pw:
        try:
            browser = await pw.chromium.launch()
        except Exception as e:  # browser binaries not installed
            pytest.skip(f"Chromium is not available: {e}")
        page = await browser.new_page()
        yield page
        await browser.close()


@pytest.mark.parametrize(
    "init,rate_inner,rate_outer",
    [
        (137, -1.2, 0.0),   # only the inner circle turns
        (-95, -0.6, 0.6),   # inner and outer turn in opposite directions
        (170, 0.55, -0.55),
    ],
)
async def test_solves_mock_captcha(page, init, rate_inner, rate_outer):
    await page.set_content(mock_html(init, rate_inner, rate_outer))
    solved = await RotateCaptchaSolver(attempts=1).solve(page)
    assert solved, f"residual angle: {await page.evaluate('relative()')}"


async def test_other_captcha_type_is_not_touched(page):
    await page.set_content("<div class='captcha-verify-container'><img width=300 height=150 "
                           "src='data:image/svg+xml;utf8,<svg xmlns=%22http://www.w3.org/2000/svg%22/>'></div>")
    solver = RotateCaptchaSolver(attempts=1)
    with pytest.raises(NotRotateCaptcha):
        await solver._solve_once(page)
    assert await solver.solve(page) is False
