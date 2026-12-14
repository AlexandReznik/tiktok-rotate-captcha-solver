"""Pure image math: a synthetic rotate captcha is built with Pillow and the angle is recovered."""
import random

import pytest
from PIL import Image, ImageDraw

from tiktok_rotate_captcha import misalignment
from tiktok_rotate_captcha.geometry import best_shift, norm_angle, ring

SIZE, R_IN = 212, 68


def textured_image(seed: int = 7) -> Image.Image:
    rnd = random.Random(seed)
    img = Image.new("RGB", (SIZE, SIZE), (136, 170, 187))
    draw = ImageDraw.Draw(img)
    for _ in range(60):
        x, y = rnd.uniform(0, SIZE), rnd.uniform(0, SIZE)
        rx, ry = rnd.uniform(8, 40), rnd.uniform(5, 25)
        color = tuple(rnd.randint(30, 230) for _ in range(3))
        draw.ellipse([x - rx, y - ry, x + rx, y + ry], fill=color)
    return img


def captcha(inner_rotation: float) -> Image.Image:
    """Outer picture with its central circle replaced by the same picture rotated by `inner_rotation`."""
    base = textured_image()
    # PIL rotates counter-clockwise for positive angles; we use clockwise-positive angles
    rotated = base.rotate(-inner_rotation, resample=Image.BICUBIC, center=(SIZE / 2, SIZE / 2))
    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).ellipse([SIZE / 2 - R_IN, SIZE / 2 - R_IN, SIZE / 2 + R_IN, SIZE / 2 + R_IN], fill=255)
    out = base.copy()
    out.paste(rotated, (0, 0), mask)
    return out


@pytest.mark.parametrize("angle", [0, 25, 90, 137, -60, -170])
def test_misalignment_recovers_rotation(angle):
    # the inner circle is turned by `angle`, so it must be turned back by -angle
    got = misalignment(captcha(angle), SIZE / 2, SIZE / 2, R_IN)
    assert abs(norm_angle(got + angle)) <= 3


def test_best_shift_on_rotated_profile():
    img = textured_image()
    a = ring(img, SIZE / 2, SIZE / 2, [40, 45, 50])
    b = a[-30:] + a[:-30]  # rotate clockwise by 30 samples
    assert best_shift(a, b) == 30


@pytest.mark.parametrize("value,expected", [(0, 0), (180, 180), (-180, 180), (190, -170), (-190, 170), (720, 0)])
def test_norm_angle(value, expected):
    assert norm_angle(value) == expected
