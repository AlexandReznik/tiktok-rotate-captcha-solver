"""
Pure image math (no browser): colour profiles along circles and rotation estimation.

Angles are in degrees, measured clockwise in screen coordinates (y axis points down).
"""
from __future__ import annotations

import math
from typing import List, Sequence, Tuple

from PIL import Image

RGB = Tuple[float, float, float]
Profile = List[RGB]


def norm_angle(a: float) -> float:
    """Normalize an angle to (-180, 180]."""
    a = (a + 180) % 360 - 180
    return 180.0 if a == -180 else a


def ring(img: Image.Image, cx: float, cy: float, radii: Sequence[float], n: int = 360) -> Profile:
    """Average RGB colour along circles of the given radii, sampled at n angles (clockwise from 3 o'clock)."""
    img = img.convert("RGB")
    w, h = img.size
    px = img.load()
    out: Profile = []
    for k in range(n):
        a = 2 * math.pi * k / n
        ca, sa = math.cos(a), math.sin(a)
        r_ = g_ = b_ = 0.0
        cnt = 0
        for r in radii:
            x, y = int(round(cx + r * ca)), int(round(cy + r * sa))
            if 0 <= x < w and 0 <= y < h:
                p = px[x, y]
                r_ += p[0]
                g_ += p[1]
                b_ += p[2]
                cnt += 1
        out.append((r_ / cnt, g_ / cnt, b_ / cnt) if cnt else (0.0, 0.0, 0.0))
    return out


def best_shift(a: Profile, b: Profile) -> int:
    """Rotation s (in samples) such that b[k] ≈ a[k - s], i.e. `b` is `a` rotated clockwise by s samples."""
    n = len(a)
    if n != len(b):
        raise ValueError("profiles must have the same length")
    best_s, best_v = 0, float("inf")
    for s in range(n):
        v = 0.0
        for k in range(n):
            x, y = a[k - s], b[k]
            v += abs(x[0] - y[0]) + abs(x[1] - y[1]) + abs(x[2] - y[2])
            if v >= best_v:  # early exit: already worse than the best shift
                break
        if v < best_v:
            best_s, best_v = s, v
    return best_s


def ring_profiles(img: Image.Image, cx: float, cy: float, r_in: float, r_out: float) -> dict:
    """
    Colour profiles used by the solver (all values in image pixels):
      * inner_seam / outer_seam – just inside / just outside the border of the inner circle;
        they match when the captcha is solved;
      * inner_tex / outer_tex – textured bands used to measure how much each image turned.
    """
    return {
        "inner_seam": ring(img, cx, cy, [r_in - 2, r_in - 3, r_in - 4]),
        "outer_seam": ring(img, cx, cy, [r_in + 2, r_in + 3, r_in + 4]),
        "inner_tex": ring(img, cx, cy, [r_in * 0.5, r_in * 0.65, r_in * 0.8]),
        "outer_tex": ring(img, cx, cy, [r_in + (r_out - r_in) * f for f in (0.4, 0.6, 0.8)]),
    }


def misalignment(img: Image.Image, cx: float, cy: float, r_in: float) -> float:
    """
    How many degrees (clockwise, in (-180, 180]) the inner circle must be turned relative to the outer
    ring so that the picture lines up. `img` is a screenshot of the whole captcha picture,
    (cx, cy) the centre and r_in the radius of the inner circle, in image pixels.
    """
    profiles = ring_profiles(img, cx, cy, r_in, r_in * 1.5)
    return norm_angle(best_shift(profiles["inner_seam"], profiles["outer_seam"]))
