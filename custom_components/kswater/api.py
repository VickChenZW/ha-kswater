"""Read account balances and bills from the Kunshan Water service."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import isfinite

import aiohttp

BASE_URL = "https://wxgl.kswater.com/api"
ORIGIN = "https://wx.kswater.com"
USER_AGENT = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 26_2 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 "
    "MicroMessenger/8.0.81(0x1800512a) NetType/WIFI Language/zh_CN"
)


class WaterApiError(Exception):
    """The service could not return the expected data."""


class WaterAuthError(WaterApiError):
    """The server rejected the configured identity."""


class WaterNoAccountsError(WaterApiError):
    """The configured identity has no bound water accounts."""


def number(value: object) -> float | None:
    """Preserve zero and represent missing or invalid numbers as unknown."""
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.removesuffix("元").strip()
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if isfinite(result) else None


def bill_date(value: object) -> str | None:
    """Normalize the service's compact meter-reading date."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value, "%Y%m%d").date().isoformat()
    except ValueError:
        return None


@dataclass(frozen=True)
class Bill:
    """A historical bill, with quantities as reported by the water service."""

    reading_date: str | None
    usage: float | None
    billed: float | None
    paid: float | None

    def as_attributes(self) -> dict:
        return {
            "reading_date": self.reading_date,
            "usage_m3": self.usage,
            "billed_cny": self.billed,
            "paid_cny": self.paid,
        }


@dataclass(frozen=True)
class Account:
    """A bound account and its last successful query results."""

    balance: float | None
    amount_due: float | None
    bills: tuple[Bill, ...]


class WaterApi:
    """Read the same HTTPS endpoints as the Kunshan Water portal."""

    def __init__(self, session: aiohttp.ClientSession, openid: str) -> None:
        self._session = session
        self._headers = {
            "user-wxopenid": openid,
            "Origin": ORIGIN,
            "Referer": f"{ORIGIN}/",
            "Accept": "application/json, text/plain, */*",
            "User-Agent": USER_AGENT,
        }

    async def _get(self, path: str, params: dict[str, str] | None = None):
        try:
            async with self._session.get(
                f"{BASE_URL}/{path}",
                params=params,
                headers=self._headers,
                timeout=aiohttp.ClientTimeout(total=20),
                allow_redirects=False,
            ) as response:
                if response.status in (401, 403):
                    raise WaterAuthError("Water service rejected the OpenID")
                if response.status != 200:
                    raise WaterApiError(
                        f"Water service returned HTTP {response.status}"
                    )
                return await response.json()
        except (aiohttp.ClientError, TimeoutError, ValueError):
            raise WaterApiError(
                "Could not read a JSON response from the water service"
            ) from None

    async def async_accounts(self) -> tuple[str, ...]:
        response = await self._get("WxUser/GetUserBindedWaterNumbers")
        if not isinstance(response, dict) or not isinstance(
            accounts := response.get("AllBindingUserList"), list
        ):
            raise WaterApiError("Unexpected bound-account response")
        ids = tuple(
            dict.fromkeys(
                account["WaterNumber"]
                for account in accounts
                if isinstance(account, dict)
                and isinstance(account.get("WaterNumber"), str)
                and account["WaterNumber"].strip()
            )
        )
        if not ids:
            raise WaterNoAccountsError("No water accounts are bound to this OpenID")
        return ids

    async def async_account(self, water_number: str) -> Account:
        end = datetime.now(UTC)
        dates = {
            "startDate": (end - timedelta(days=366))
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "endDate": end.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "fileInvioce": "false",
        }
        summary, history = await asyncio.gather(
            self._get("Bill/GetUserRealTimeBill", {"waterNo": water_number}),
            self._get("Bill/GetUserHistoryBills", {"waterNo": water_number, **dates}),
        )
        if (
            not isinstance(summary, dict)
            or not {"DisplayBalance", "totalOweAmt"} & summary.keys()
        ):
            raise WaterApiError("Unexpected balance response")
        if not isinstance(history, list) or any(
            not isinstance(row, dict) for row in history
        ):
            raise WaterApiError("Unexpected historical bill response")
        seen = set()
        bills = []
        for row in history:
            key = row.get("primaryKey")
            if isinstance(key, str) and key:
                if key in seen:
                    continue
                seen.add(key)
            bills.append(
                Bill(
                    bill_date(row.get("rlrdate")),
                    number(row.get("tons")),
                    number(row.get("rcvAmt")),
                    number(row.get("rcvedAmt")),
                )
            )
        bills.sort(key=lambda bill: bill.reading_date or "", reverse=True)
        return Account(
            number(summary.get("DisplayBalance")),
            number(summary.get("totalOweAmt")),
            tuple(bills),
        )
