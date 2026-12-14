"""Check billing behavior without sending credentials or contacting the provider."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from custom_components.kswater.api import WaterApi, WaterApiError


def response(status, body=None):
    context = MagicMock()
    context.__aenter__.return_value = MagicMock(
        status=status, json=AsyncMock(return_value=body)
    )
    return context


async def test_account_lookup_and_bills():
    """Use the observed headers and keep same-day bills with different IDs."""
    session = MagicMock()
    older = {"primaryKey": "a", "rlrdate": "20260902", "tons": 8, "rcvAmt": 23.28}
    newer = {"primaryKey": "b", "rlrdate": "20261101", "tons": 7, "rcvAmt": 20.37}
    session.get.side_effect = [
        response(200, {"AllBindingUserList": [{"WaterNumber": "test-water-number"}]}),
        response(200, {"DisplayBalance": "0 元", "totalOweAmt": 0}),
        response(200, [older, newer, newer, dict(newer, primaryKey="c", tons=2)]),
    ]
    api = WaterApi(session, "test-openid")
    (account_id,) = await api.async_accounts()
    account = await api.async_account(account_id)
    assert account.balance == account.amount_due == 0
    assert [bill.usage for bill in account.bills] == [7, 2, 8]
    assert account.bills[0].reading_date == "2026-11-01"
    assert account.bills[0].paid is None
    request = session.get.call_args_list[-1]
    assert request.kwargs["headers"]["user-wxopenid"] == "test-openid"
    assert request.kwargs["headers"]["Origin"] == "https://wx.kswater.com"
    assert request.kwargs["params"]["fileInvioce"] == "false"
    assert request.kwargs["params"]["endDate"].endswith("Z")
    assert request.kwargs["allow_redirects"] is False


async def test_empty_http_response_is_a_failed_update():
    """An HTTP 204 must not replace an existing history with an empty list."""
    session = MagicMock()
    session.get.side_effect = [
        response(200, {"DisplayBalance": "0 元", "totalOweAmt": 0}),
        response(204),
    ]
    with pytest.raises(WaterApiError, match="HTTP 204"):
        await WaterApi(session, "test-openid").async_account("test-water-number")
