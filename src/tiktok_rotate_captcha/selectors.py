"""CSS selectors of the TikTok captcha widget. TikTok changes its markup from time to time."""

IFRAME_SELECTOR = "iframe[src*='captcha']"

CONTAINER_SELECTORS = [
    "#captcha-verify-container-main-page",
    ".captcha-verify-container",
    ".captcha_verify_container",
    "#captcha_container",
    ".captcha-disable-scroll",
    "div[class*='captcha_verify']",
]

HANDLE_SELECTOR = ", ".join(
    [
        "#captcha_slide_button",
        ".secsdk-captcha-drag-icon",
        "[class*='captcha_verify_slide'] [class*='drag']",
        "div[draggable='true']",
    ]
)

# any visible element from this list means "a captcha is on the page"
CAPTCHA_PRESENT_SELECTOR = ", ".join([IFRAME_SELECTOR, *CONTAINER_SELECTORS, ".secsdk-captcha-drag-icon"])
