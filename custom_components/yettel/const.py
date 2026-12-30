"""Constants for the Yettel integration."""

from __future__ import annotations

DOMAIN = "yettel"

CONF_ALLOWANCE_NAME = "allowance_name"
CONF_SCAN_INTERVAL = "scan_interval"

DEFAULT_ALLOWANCE_NAME = "Belföldi és EU roaming adatkeret"
DEFAULT_SCAN_INTERVAL_HOURS = 3.0
MIN_SCAN_INTERVAL_HOURS = 0.5
MAX_SCAN_INTERVAL_HOURS = 24.0

BASE_URL = "https://online.yettel.hu"
LOGIN_PATH = "/ugyfelszolgalat/fwk/Login2.aspx"
LOGIN_URL = (
    f"{BASE_URL}{LOGIN_PATH}?ReturnUrl=%2fUgyfelszolgalat%2fpol%2fStart.aspx"
)
SUBSCRIPTION_URL = f"{BASE_URL}/ugyfelszolgalat/pol/Subscription.aspx"
DEFAULT_URL = f"{BASE_URL}/ugyfelszolgalat/pol/default.aspx"
USAGE_URL = f"{BASE_URL}/ugyfelszolgalat/pol/Usage.aspx"
DASHBOARD_URL = f"{BASE_URL}/ugyfelszolgalat/dashboard.aspx"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

MATCH_EXACT = "exact"
MATCH_FALLBACK = "fallback"
