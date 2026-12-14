"""Balance, amount due and latest historical bill for each water account."""

from hashlib import sha256

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import UnitOfVolume
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    async_add_entities(
        [
            WaterSensor(coordinator, account, key)
            for account in coordinator.accounts
            for key in (
                "balance",
                "amount_due",
                "latest_bill_usage",
                "latest_bill_amount",
                "bill_history",
            )
        ]
    )


class WaterSensor(CoordinatorEntity, SensorEntity):
    """Show provider values with their original meter-reading date."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, account, key):
        super().__init__(coordinator)
        self._account = account
        self._key = key
        digest = sha256(account.encode()).hexdigest()
        self._attr_unique_id = f"{digest}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, digest)},
            name=f"昆山水费 · 尾号 {account[-4:]}",
            manufacturer="昆山自来水",
        )
        if key == "bill_history":
            self._attr_icon = "mdi:receipt-text-outline"
        elif key == "latest_bill_usage":
            self._attr_device_class = SensorDeviceClass.WATER
            self._attr_native_unit_of_measurement = UnitOfVolume.CUBIC_METERS
        else:
            self._attr_device_class = SensorDeviceClass.MONETARY
            self._attr_native_unit_of_measurement = "CNY"

    @property
    def native_value(self):
        data = self.coordinator.data[self._account]
        if self._key == "balance":
            return data.balance
        if self._key == "amount_due":
            return data.amount_due
        if self._key == "bill_history":
            return len(data.bills)
        if not data.bills:
            return None
        bill = data.bills[0]
        return bill.usage if self._key == "latest_bill_usage" else bill.billed

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data[self._account]
        if self._key == "bill_history":
            return {"bills": [bill.as_attributes() for bill in data.bills]}
        if self._key == "latest_bill_usage":
            return {
                "bills": [bill.as_attributes() for bill in data.bills],
                "reading_date": data.bills[0].reading_date if data.bills else None,
            }
        if self._key == "latest_bill_amount" and data.bills:
            return {
                "reading_date": data.bills[0].reading_date,
                "paid_cny": data.bills[0].paid,
            }
        return None
