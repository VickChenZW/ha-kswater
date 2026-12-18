"""Check billing behavior without sending credentials or contacting the provider."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from custom_components import kswater
from custom_components.kswater.api import Account, Bill, WaterApi, WaterApiError
from custom_components.kswater.sensor import async_setup_entry
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady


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


@pytest.mark.parametrize(
    ("status", "body", "expected_error"),
    [
        (200, {"AllBindingUserList": []}, ConfigEntryNotReady),
        (401, None, ConfigEntryAuthFailed),
    ],
)
async def test_setup_retries_empty_accounts_but_reauthenticates_on_rejection(
    monkeypatch, status, body, expected_error
):
    session = MagicMock()
    session.get.return_value = response(status, body)
    monkeypatch.setattr(kswater, "async_get_clientsession", lambda hass: session)
    entry = SimpleNamespace(data={kswater.CONF_OPENID: "test-openid"})
    with pytest.raises(expected_error):
        await kswater.async_setup_entry(None, entry)


async def test_bill_history_is_listed_under_the_water_account_device():
    account = "demo-water-number"
    coordinator = SimpleNamespace(
        accounts=(account,),
        data={account: Account(0, 0, (Bill("2026-11-01", 7, 20.37, 20.37),))},
    )
    add_entities = MagicMock()
    await async_setup_entry(
        None, SimpleNamespace(runtime_data=coordinator), add_entities
    )
    entities = {
        sensor.translation_key: sensor for sensor in add_entities.call_args.args[0]
    }
    history = entities["bill_history"]
    latest = entities["latest_bill_usage"]
    assert history.device_info["identifiers"] == latest.device_info["identifiers"]
    assert history.native_value == 1
    assert (
        history.extra_state_attributes["bills"]
        == latest.extra_state_attributes["bills"]
    )
