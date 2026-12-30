"""HTML parsers for the Yettel online portal."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from html import unescape
from html.parser import HTMLParser
import re
from typing import Any

from .const import MATCH_EXACT, MATCH_FALLBACK

DATA_AMOUNT_RE = re.compile(
    r"(?P<value>\d+(?:[.,]\d+)?)\s*(?P<unit>KB|MB|GB|TB)\b",
    re.IGNORECASE,
)
DATE_RE = re.compile(r"(?P<year>\d{4})[.\-/](?P<month>\d{1,2})[.\-/](?P<day>\d{1,2})")
UNIT_TO_GB = {
    "KB": 1 / (1024 * 1024),
    "MB": 1 / 1024,
    "GB": 1.0,
    "TB": 1024.0,
}


@dataclass
class Subscription:
    """One phone subscription from Subscription.aspx."""

    ctn: str
    status: str = ""
    tariff: str = ""
    formatted: str = ""


@dataclass
class Allowance:
    """One allowance row from Usage.aspx."""

    name: str
    maximum_raw: str = ""
    remaining_raw: str = ""
    end_raw: str = ""
    maximum_gb: float | None = None
    remaining_gb: float | None = None
    end_date: date | None = None


@dataclass
class PhoneUsage:
    """Matched quota data for one phone number."""

    ctn: str
    formatted: str
    status: str = ""
    tariff: str = ""
    allowance_name: str = ""
    match_mode: str = ""
    maximum_gb: float | None = None
    remaining_gb: float | None = None
    end_date: date | None = None
    maximum_raw: str = ""
    remaining_raw: str = ""
    end_raw: str = ""
    available_allowances: list[str] = field(default_factory=list)


class _FormParser(HTMLParser):
    """Collect ASP.NET form fields from a page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.fields: dict[str, str] = {}
        self._select_name: str | None = None
        self._select_value: str | None = None
        self._select_first: str | None = None
        self._in_option = False
        self._option_value: str | None = None
        self._option_selected = False
        self._textarea_name: str | None = None
        self._textarea_chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {key.lower(): (value or "") for key, value in attrs}
        if tag == "input":
            name = attr.get("name")
            if not name:
                return
            input_type = attr.get("type", "text").lower()
            if input_type in {"submit", "button", "image", "file"}:
                return
            if input_type in {"checkbox", "radio"} and "checked" not in attr:
                return
            self.fields[name] = attr.get("value", "")
        elif tag == "select":
            self._select_name = attr.get("name")
            self._select_value = None
            self._select_first = None
        elif tag == "option" and self._select_name:
            self._in_option = True
            self._option_value = attr.get("value")
            self._option_selected = "selected" in attr
        elif tag == "textarea":
            self._textarea_name = attr.get("name")
            self._textarea_chunks = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "option" and self._in_option:
            value = self._option_value if self._option_value is not None else ""
            if self._select_first is None:
                self._select_first = value
            if self._option_selected:
                self._select_value = value
            self._in_option = False
        elif tag == "select" and self._select_name:
            self.fields[self._select_name] = (
                self._select_value
                if self._select_value is not None
                else (self._select_first or "")
            )
            self._select_name = None
        elif tag == "textarea" and self._textarea_name:
            self.fields[self._textarea_name] = "".join(self._textarea_chunks)
            self._textarea_name = None

    def handle_data(self, data: str) -> None:
        if self._textarea_name is not None:
            self._textarea_chunks.append(data)


class _SelectOptionsParser(HTMLParser):
    """Collect options of a named select element."""

    def __init__(self, select_name: str) -> None:
        super().__init__(convert_charrefs=True)
        self.select_name = select_name
        self.options: list[tuple[str, str, bool]] = []
        self._in_target = False
        self._in_option = False
        self._value = ""
        self._selected = False
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {key.lower(): (value or "") for key, value in attrs}
        if tag == "select" and attr.get("name") == self.select_name:
            self._in_target = True
        elif tag == "option" and self._in_target:
            self._in_option = True
            self._value = attr.get("value", "")
            self._selected = "selected" in attr
            self._chunks = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "option" and self._in_option:
            text = unescape("".join(self._chunks)).strip()
            self.options.append((self._value, text, self._selected))
            self._in_option = False
        elif tag == "select" and self._in_target:
            self._in_target = False

    def handle_data(self, data: str) -> None:
        if self._in_option:
            self._chunks.append(data)


class _TableParser(HTMLParser):
    """Extract rows from a table with the given id."""

    def __init__(self, table_id: str) -> None:
        super().__init__(convert_charrefs=True)
        self.table_id = table_id
        self.rows: list[list[str]] = []
        self._in_table = False
        self._in_row = False
        self._in_cell = False
        self._cell_chunks: list[str] = []
        self._current_row: list[str] = []
        self._table_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {key.lower(): (value or "") for key, value in attrs}
        if tag == "table":
            if self._in_table:
                self._table_depth += 1
            elif attr.get("id") == self.table_id:
                self._in_table = True
                self._table_depth = 1
        elif self._in_table and self._table_depth == 1:
            if tag == "tr":
                self._in_row = True
                self._current_row = []
            elif tag in {"td", "th"} and self._in_row:
                self._in_cell = True
                self._cell_chunks = []

    def handle_endtag(self, tag: str) -> None:
        if not self._in_table:
            return
        if tag in {"td", "th"} and self._in_cell and self._table_depth == 1:
            text = unescape(re.sub(r"\s+", " ", "".join(self._cell_chunks))).strip()
            self._current_row.append(text)
            self._in_cell = False
        elif tag == "tr" and self._in_row and self._table_depth == 1:
            if self._current_row:
                self.rows.append(self._current_row)
            self._in_row = False
        elif tag == "table":
            self._table_depth -= 1
            if self._table_depth <= 0:
                self._in_table = False

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._cell_chunks.append(data)


class _AllowanceParser(HTMLParser):
    """Parse allowance rows from Usage.aspx."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.allowances: list[Allowance] = []
        self._in_row = False
        self._capture: str | None = None
        self._chunks: list[str] = []
        self._current = Allowance(name="")
        self._div_class = ""
        self._span_id = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {key.lower(): (value or "") for key, value in attrs}
        classes = attr.get("class", "").split()
        if tag == "li" and "Row" in classes:
            self._in_row = True
            self._current = Allowance(name="")
        elif self._in_row and tag == "div":
            self._div_class = attr.get("class", "")
            if "Name" in classes:
                self._capture = "name"
                self._chunks = []
            elif "EndDate" in classes:
                self._capture = "end"
                self._chunks = []
        elif self._in_row and tag == "span":
            self._span_id = attr.get("id", "")
            if self._span_id.endswith("lblMaximum"):
                self._capture = "maximum"
                self._chunks = []
            elif self._span_id.endswith("lblRemaining"):
                self._capture = "remaining"
                self._chunks = []

    def handle_endtag(self, tag: str) -> None:
        if tag in {"div", "span"} and self._capture:
            text = unescape(re.sub(r"\s+", " ", "".join(self._chunks))).strip()
            if self._capture == "name":
                self._current.name = text
            elif self._capture == "maximum":
                self._current.maximum_raw = text
            elif self._capture == "remaining":
                self._current.remaining_raw = text
            elif self._capture == "end":
                self._current.end_raw = text
            self._capture = None
        elif tag == "li" and self._in_row:
            if self._current.name:
                self._current.maximum_gb = parse_data_gb(self._current.maximum_raw)
                self._current.remaining_gb = parse_data_gb(self._current.remaining_raw)
                self._current.end_date = parse_portal_date(self._current.end_raw)
                self.allowances.append(self._current)
            self._in_row = False

    def handle_data(self, data: str) -> None:
        if self._capture:
            self._chunks.append(data)


def parse_form_fields(html: str) -> dict[str, str]:
    """Return successful form fields from an ASP.NET page."""
    parser = _FormParser()
    parser.feed(html)
    parser.close()
    return parser.fields


def parse_select_options(html: str, select_name: str) -> list[tuple[str, str, bool]]:
    """Return (value, text, selected) options for a select element."""
    parser = _SelectOptionsParser(select_name)
    parser.feed(html)
    parser.close()
    return parser.options


def parse_subscriptions(html: str) -> list[Subscription]:
    """Parse the subscription table."""
    parser = _TableParser("_ctl0_content_subscriptionList_dgSubscriptions")
    parser.feed(html)
    parser.close()
    subscriptions: list[Subscription] = []
    for row in parser.rows:
        if len(row) < 2:
            continue
        ctn = re.sub(r"\D", "", row[0])
        if len(ctn) < 8:
            continue
        status = row[1] if len(row) > 1 else ""
        tariff = row[2] if len(row) > 2 else ""
        subscriptions.append(
            Subscription(
                ctn=ctn,
                status=status,
                tariff=tariff,
                formatted=format_msisdn(ctn),
            )
        )
    return subscriptions


def parse_allowances(html: str) -> list[Allowance]:
    """Parse allowance rows from the usage page."""
    parser = _AllowanceParser()
    parser.feed(html)
    parser.close()
    return parser.allowances


def parse_dashboard_labels(html: str) -> dict[str, str]:
    """Map CTN values to formatted phone labels from the dashboard."""
    labels: dict[str, str] = {}
    for value, text, _selected in parse_select_options(
        html, "_ctl0:content:ddlSubscriptions"
    ):
        ctn = re.sub(r"\D", "", value)
        if ctn:
            labels[ctn] = text or format_msisdn(ctn)
    return labels


def parse_ctn_options(html: str) -> list[str]:
    """Return CTN values from usage or default dropdowns."""
    names = (
        "_ctl0:content:rawdataselector:ddlCTNChoice",
        "_ctl0:content:rawDataChoiceEx:ddlCTN",
        "_ctl0:content:ddlSubscriptions",
    )
    found: list[str] = []
    for name in names:
        for value, _text, _selected in parse_select_options(html, name):
            ctn = re.sub(r"\D", "", value)
            if len(ctn) >= 8 and ctn not in found:
                found.append(ctn)
        if found:
            return found
    return found


def page_has_login_form(html: str) -> bool:
    """Return True if the page is the login form."""
    return 'name="tbUserName"' in html and 'name="tbPassword"' in html


def page_requires_otp(html: str) -> bool:
    """Return True if login stayed on the OTP challenge."""
    lowered = html.lower()
    return "tbotpctn" in lowered and (
        "sms" in lowered or "egyszeri" in lowered or "megerősítő" in lowered
    )


def find_menu_event_target(html: str, marker: str) -> str | None:
    """Find an ASP.NET menu postback target near a marker or caption."""
    patterns = (
        rf"{re.escape(marker)}[\s\S]{{0,500}}__doPostBack\(&#39;([^&]+)&#39;",
        rf"{re.escape(marker)}[\s\S]{{0,500}}__doPostBack\('([^']+)'",
        rf"__doPostBack\(&#39;([^&]+)&#39;[\s\S]{{0,300}}{re.escape(marker)}",
    )
    for pattern in patterns:
        match = re.search(pattern, html, re.IGNORECASE)
        if match:
            return match.group(1)
    return None


def next_page_enabled(html: str) -> bool:
    """Return True if the subscription list has an enabled next-page button."""
    match = re.search(
        r'id="_ctl0_content_subscriptionList_btnPageForward"[^>]*>',
        html,
        re.IGNORECASE,
    )
    if not match:
        match = re.search(
            r'name="_ctl0:content:subscriptionList:btnPageForward"[^>]*>',
            html,
            re.IGNORECASE,
        )
    if not match:
        return False
    tag = match.group(0).lower()
    return "disabled" not in tag


def parse_data_gb(raw: str) -> float | None:
    """Convert a Hungarian data amount to gigabytes."""
    if not raw:
        return None
    match = DATA_AMOUNT_RE.search(raw.replace("\xa0", " "))
    if not match:
        return None
    value = float(match.group("value").replace(",", "."))
    unit = match.group("unit").upper()
    return round(value * UNIT_TO_GB[unit], 4)


def parse_portal_date(raw: str) -> date | None:
    """Parse a portal date such as 2027.01.21."""
    if not raw:
        return None
    match = DATE_RE.search(raw)
    if not match:
        return None
    try:
        return date(
            int(match.group("year")),
            int(match.group("month")),
            int(match.group("day")),
        )
    except ValueError:
        return None


def format_msisdn(ctn: str) -> str:
    """Format a 9-digit Hungarian mobile number."""
    digits = re.sub(r"\D", "", ctn)
    if digits.startswith("36") and len(digits) == 11:
        digits = digits[2:]
    if len(digits) == 9:
        return f"+36 {digits[:2]} {digits[2:5]} {digits[5:]}"
    return digits or ctn


def is_data_allowance(allowance: Allowance) -> bool:
    """Return True if the row looks like a data quota."""
    if allowance.maximum_gb is not None or allowance.remaining_gb is not None:
        return True
    name = allowance.name.lower()
    return "adat" in name or "internet" in name or "gb" in name or "mb" in name


def match_allowance(
    allowances: list[Allowance], preferred_name: str
) -> tuple[Allowance | None, str]:
    """Pick the named allowance, or fall back to the main data quota."""
    preferred = preferred_name.strip().casefold()
    for allowance in allowances:
        if allowance.name.strip().casefold() == preferred:
            return allowance, MATCH_EXACT

    data_rows = [item for item in allowances if is_data_allowance(item)]
    if not data_rows:
        return None, ""

    preferred_tokens = ("adatkeret", "internet", "adat")
    ranked = [
        item
        for item in data_rows
        if any(token in item.name.casefold() for token in preferred_tokens)
    ]
    chosen = ranked[0] if ranked else data_rows[0]
    return chosen, MATCH_FALLBACK


def usage_from_pages(
    subscription: Subscription,
    allowances: list[Allowance],
    preferred_name: str,
    formatted: str | None = None,
) -> PhoneUsage:
    """Build phone usage from a subscription and its allowance rows."""
    matched, mode = match_allowance(allowances, preferred_name)
    usage = PhoneUsage(
        ctn=subscription.ctn,
        formatted=formatted or subscription.formatted or format_msisdn(subscription.ctn),
        status=subscription.status,
        tariff=subscription.tariff,
        available_allowances=[item.name for item in allowances],
    )
    if matched is None:
        return usage
    usage.allowance_name = matched.name
    usage.match_mode = mode
    usage.maximum_gb = matched.maximum_gb
    usage.remaining_gb = matched.remaining_gb
    usage.end_date = matched.end_date
    usage.maximum_raw = matched.maximum_raw
    usage.remaining_raw = matched.remaining_raw
    usage.end_raw = matched.end_raw
    return usage


def date_to_iso(value: date | None) -> str | None:
    """Serialize a date for coordinator storage."""
    if value is None:
        return None
    return value.isoformat()


def parse_iso_date(value: str | None) -> date | None:
    """Parse an ISO date stored by the coordinator."""
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def phone_usage_as_dict(usage: PhoneUsage) -> dict[str, Any]:
    """Convert phone usage to coordinator data."""
    return {
        "ctn": usage.ctn,
        "formatted": usage.formatted,
        "status": usage.status,
        "tariff": usage.tariff,
        "allowance_name": usage.allowance_name,
        "match_mode": usage.match_mode,
        "maximum_gb": usage.maximum_gb,
        "remaining_gb": usage.remaining_gb,
        "end_date": date_to_iso(usage.end_date),
        "maximum_raw": usage.maximum_raw,
        "remaining_raw": usage.remaining_raw,
        "end_raw": usage.end_raw,
        "available_allowances": usage.available_allowances,
    }
