"""Solver of the TikTok rotate captcha for Playwright (angle computed locally from screenshots)."""
from .geometry import misalignment
from .solver import NotRotateCaptcha, RotateCaptchaSolver, captcha_present

__version__ = "0.2.0"
__all__ = ["RotateCaptchaSolver", "NotRotateCaptcha", "captcha_present", "misalignment", "__version__"]
