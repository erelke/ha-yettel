"""Client for the Yettel online customer portal."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urljoin

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import (
    DASHBOARD_URL,
    DEFAULT_URL,
    LOGIN_URL,
    SUBSCRIPTION_URL,
    USAGE_URL,
    USER_AGENT,
)
from .parser import (
    PhoneUsage,
    Subscription,
    find_menu_event_target,
    format_msisdn,
    next_page_enabled,
    page_has_login_form,
    page_requires_otp,
    parse_allowances,
    parse_ctn_options,
    parse_dashboard_labels,
    parse_form_fields,
    parse_select_options,
    parse_subscriptions,
    phone_usage_as_dict,
    usage_from_pages,
)

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = ClientTimeout(total=45)


class YettelError(Exception):
    """Base error for the Yettel portal client."""


class YettelAuthError(YettelError):
    """Authentication failed."""


class YettelOtpRequired(YettelAuthError):
    """The portal asked for an SMS one-time code."""


class YettelConnectionError(YettelError):
    """The portal could not be reached."""


class YettelClient:
    """Scrape subscription and allowance data from online.yettel.hu."""

    def __init__(self, session: ClientSession, username: str, password: str) -> None:
        self._session = session
        self._username = username
        self._password = password
        self._logged_in = False

    async def async_login(self) -> None:
        """Authenticate against Login2.aspx."""
        html, url = await self._request("GET", LOGIN_URL)
        if not page_has_login_form(html):
            if self._looks_logged_in(html, url):
                self._logged_in = True
                return
            raise YettelConnectionError("Login page did not contain the expected form")

        fields = parse_form_fields(html)
        fields["__EVENTTARGET"] = "bnLogin"
        fields["__EVENTARGUMENT"] = ""
        fields["tbUserName"] = self._username
        fields["tbPassword"] = self._password
        fields.setdefault("tbOtpCtn", "")
        html, url = await self._request("POST", LOGIN_URL, data=fields)

        if page_requires_otp(html) and page_has_login_form(html):
            raise YettelOtpRequired("The portal requires an SMS one-time code")
        if page_has_login_form(html) or "Login2.aspx" in url:
            raise YettelAuthError("Invalid username or password")
        if not self._looks_logged_in(html, url):
            # Follow the post-login landing page if the POST body is a frameset.
            html, url = await self._request("GET", DASHBOARD_URL)
            if page_has_login_form(html) or "Login2.aspx" in url:
                raise YettelAuthError("Invalid username or password")
        self._logged_in = True

    async def async_fetch_usage(self, allowance_name: str) -> dict[str, dict[str, Any]]:
        """Return matched usage data keyed by CTN."""
        if not self._logged_in:
            await self.async_login()

        try:
            return await self._async_fetch_usage(allowance_name)
        except YettelAuthError:
            self._logged_in = False
            await self.async_login()
            return await self._async_fetch_usage(allowance_name)

    async def _async_fetch_usage(
        self, allowance_name: str
    ) -> dict[str, dict[str, Any]]:
        labels = await self._async_dashboard_labels()
        subscriptions = await self._async_list_subscriptions()
        if not subscriptions:
            subscriptions = await self._async_fallback_subscriptions()
        if not subscriptions:
            raise YettelError("No phone numbers were found on the account")

        usage_html = await self._async_open_usage()
        result: dict[str, dict[str, Any]] = {}
        for subscription in subscriptions:
            formatted = labels.get(subscription.ctn) or subscription.formatted
            usage_html = await self._async_select_ctn(usage_html, subscription.ctn)
            allowances = parse_allowances(usage_html)
            phone = usage_from_pages(
                subscription,
                allowances,
                allowance_name,
                formatted=formatted or format_msisdn(subscription.ctn),
            )
            result[subscription.ctn] = phone_usage_as_dict(phone)
        return result

    async def _async_dashboard_labels(self) -> dict[str, str]:
        html, url = await self._request("GET", DASHBOARD_URL)
        self._ensure_logged_in(html, url)
        return parse_dashboard_labels(html)

    async def _async_list_subscriptions(self) -> list[Subscription]:
        html, url = await self._async_open_menu_page(
            SUBSCRIPTION_URL,
            ("menuitem_SUBSLIST", "Előfizetések listája"),
        )
        subscriptions = parse_subscriptions(html)
        seen = {item.ctn for item in subscriptions}

        for _ in range(20):
            if not next_page_enabled(html):
                break
            fields = parse_form_fields(html)
            fields["_ctl0:content:subscriptionList:btnPageForward"] = "Következő"
            html, url = await self._request("POST", SUBSCRIPTION_URL, data=fields)
            self._ensure_logged_in(html, url)
            for item in parse_subscriptions(html):
                if item.ctn not in seen:
                    subscriptions.append(item)
                    seen.add(item.ctn)
        return subscriptions

    async def _async_fallback_subscriptions(self) -> list[Subscription]:
        html, url = await self._request("GET", DEFAULT_URL)
        self._ensure_logged_in(html, url)
        return [
            Subscription(ctn=ctn, formatted=format_msisdn(ctn))
            for ctn in parse_ctn_options(html)
        ]

    async def _async_open_usage(self) -> str:
        html, url = await self._async_open_menu_page(
            USAGE_URL,
            ("Forgalmi adatok, kedvezmények", "Usage.aspx"),
        )
        if parse_allowances(html) or parse_ctn_options(html):
            return html
        raise YettelError("Usage page did not list any phone numbers")

    async def _async_select_ctn(self, html: str, ctn: str) -> str:
        current = self._selected_ctn(html)
        if current == ctn and parse_allowances(html):
            return html

        if "_ctl0:content:rawdataselector:ddlCTNChoice" not in html:
            html = await self._async_open_usage()

        if current != ctn and "_ctl0:content:rawdataselector:ddlCTNChoice" in html:
            fields = parse_form_fields(html)
            fields["__EVENTTARGET"] = "_ctl0$content$rawdataselector$ddlCTNChoice"
            fields["__EVENTARGUMENT"] = ""
            fields["_ctl0:content:rawdataselector:ddlCTNChoice"] = ctn
            html, url = await self._request("POST", USAGE_URL, data=fields)
            self._ensure_logged_in(html, url)
            if parse_allowances(html):
                return html

        fields = parse_form_fields(html)
        fields["__EVENTTARGET"] = "_ctl0$content$rawdataselector$lnkCtn"
        fields["__EVENTARGUMENT"] = ""
        fields["_ctl0:content:rawdataselector:ddlCTNChoice"] = ctn
        fields["_ctl0:content:rawdataselector:txtCTNChoice"] = ctn
        html, url = await self._request("POST", USAGE_URL, data=fields)
        self._ensure_logged_in(html, url)
        return html

    async def _async_open_menu_page(
        self, url: str, markers: tuple[str, ...]
    ) -> tuple[str, str]:
        html, final_url = await self._request("GET", url)
        self._ensure_logged_in(html, final_url)
        if self._page_matches(html, final_url, url):
            return html, final_url

        start_html, start_url = await self._request("GET", DEFAULT_URL)
        self._ensure_logged_in(start_html, start_url)
        target = None
        for marker in markers:
            target = find_menu_event_target(start_html, marker)
            if target:
                break
        if not target:
            raise YettelError(f"Could not find portal menu for {url}")

        fields = parse_form_fields(start_html)
        fields["__EVENTTARGET"] = target
        fields["__EVENTARGUMENT"] = ""
        html, final_url = await self._request("POST", start_url, data=fields)
        self._ensure_logged_in(html, final_url)
        if not self._page_matches(html, final_url, url):
            html, final_url = await self._request("GET", url)
            self._ensure_logged_in(html, final_url)
        return html, final_url

    def _page_matches(self, html: str, final_url: str, expected_url: str) -> bool:
        expected = expected_url.rsplit("/", 1)[-1].lower()
        return expected in final_url.lower()

    async def _async_select_ctn_from_default(self, html: str, ctn: str) -> str:
        fields = parse_form_fields(html)
        ban_options = parse_select_options(html, "_ctl0:content:rawDataChoiceEx:ddlBAN")
        ben_options = parse_select_options(html, "_ctl0:content:rawDataChoiceEx:ddlBen")
        if ban_options:
            fields["_ctl0:content:rawDataChoiceEx:ddlBAN"] = ban_options[0][0]
        selected_ben = next((value for value, _text, selected in ben_options if selected and value not in {"", "0"}), None)
        if not selected_ben:
            selected_ben = next(
                (value for value, _text, _selected in ben_options if value not in {"", "0"}),
                "",
            )
        if selected_ben:
            fields["_ctl0:content:rawDataChoiceEx:ddlBen"] = selected_ben
        fields["_ctl0:content:rawDataChoiceEx:ddlCTN"] = ctn
        fields["__EVENTTARGET"] = "_ctl0$content$rawDataChoiceEx$lnkCTNSelect"
        fields["__EVENTARGUMENT"] = ""
        html, url = await self._request("POST", DEFAULT_URL, data=fields)
        self._ensure_logged_in(html, url)
        if "Usage.aspx" not in url:
            html, url = await self._request("GET", USAGE_URL)
            self._ensure_logged_in(html, url)
        return html

    def _selected_ctn(self, html: str) -> str | None:
        for name in (
            "_ctl0:content:rawdataselector:ddlCTNChoice",
            "_ctl0:content:rawDataChoiceEx:ddlCTN",
        ):
            for value, _text, selected in parse_select_options(html, name):
                if selected:
                    return value
        return None

    def _ensure_logged_in(self, html: str, url: str) -> None:
        if page_has_login_form(html) or "Login2.aspx" in url:
            self._logged_in = False
            raise YettelAuthError("The portal session expired")

    def _looks_logged_in(self, html: str, url: str) -> bool:
        if page_has_login_form(html) or "Login2.aspx" in url:
            return False
        markers = ("Kilépés", "dashboard.aspx", "ddlSubscriptions", "Előfizetések")
        return any(marker in html or marker in url for marker in markers)

    async def _request(
        self,
        method: str,
        url: str,
        data: dict[str, str] | None = None,
    ) -> tuple[str, str]:
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "hu,en;q=0.8",
            "Referer": url,
        }
        if method == "POST":
            headers["Origin"] = "https://online.yettel.hu"
        try:
            async with self._session.request(
                method,
                url,
                data=data,
                headers=headers,
                timeout=REQUEST_TIMEOUT,
                allow_redirects=True,
            ) as response:
                text = await response.text(errors="replace")
                final_url = str(response.url)
                if response.status >= 400:
                    raise YettelConnectionError(
                        f"Portal returned HTTP {response.status} for {urljoin(url, '')}"
                    )
                return text, final_url
        except TimeoutError as err:
            raise YettelConnectionError("Timed out while contacting the portal") from err
        except ClientError as err:
            raise YettelConnectionError("Could not connect to the portal") from err
