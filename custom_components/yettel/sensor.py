"""Sensors for the Yettel integration."""

from __future__ import annotations

from datetime import date
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfInformation
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import YettelConfigEntry
from .const import DOMAIN
from .coordinator import YettelCoordinator
from .parser import parse_iso_date

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: YettelConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Yettel sensors and add new phone numbers dynamically."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def _async_add_new_entities() -> None:
        new_entities: list[SensorEntity] = []
        for ctn in coordinator.data or {}:
            if ctn in known:
                continue
            known.add(ctn)
            new_entities.extend(
                [
                    YettelQuotaSensor(coordinator, ctn),
                    YettelRemainingSensor(coordinator, ctn),
                    YettelExpirySensor(coordinator, ctn),
                ]
            )
        if new_entities:
            async_add_entities(new_entities)

    _async_add_new_entities()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_new_entities))


class YettelPhoneEntity(CoordinatorEntity[YettelCoordinator], SensorEntity):
    """Base entity for one Yettel phone number."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: YettelCoordinator, ctn: str) -> None:
        super().__init__(coordinator)
        self._ctn = ctn
        phone = self._phone or {}
        formatted = phone.get("formatted") or ctn
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, ctn)},
            name=formatted,
            manufacturer="Yettel",
            model=phone.get("tariff") or "Mobile subscription",
        )

    @property
    def _phone(self) -> dict[str, Any] | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get(self._ctn)

    @property
    def available(self) -> bool:
        return super().available and self._phone is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        phone = self._phone or {}
        return {
            "ctn": self._ctn,
            "allowance_name": phone.get("allowance_name"),
            "match_mode": phone.get("match_mode"),
            "maximum_raw": phone.get("maximum_raw"),
            "remaining_raw": phone.get("remaining_raw"),
            "end_raw": phone.get("end_raw"),
            "status": phone.get("status"),
            "tariff": phone.get("tariff"),
            "available_allowances": phone.get("available_allowances"),
        }


class YettelQuotaSensor(YettelPhoneEntity):
    """Monthly data quota."""

    _attr_translation_key = "quota"
    _attr_device_class = SensorDeviceClass.DATA_SIZE
    _attr_native_unit_of_measurement = UnitOfInformation.GIGABYTES
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: YettelCoordinator, ctn: str) -> None:
        super().__init__(coordinator, ctn)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{ctn}_quota"

    @property
    def native_value(self) -> float | None:
        phone = self._phone
        if not phone:
            return None
        return phone.get("maximum_gb")


class YettelRemainingSensor(YettelPhoneEntity):
    """Remaining usable data."""

    _attr_translation_key = "remaining"
    _attr_device_class = SensorDeviceClass.DATA_SIZE
    _attr_native_unit_of_measurement = UnitOfInformation.GIGABYTES
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: YettelCoordinator, ctn: str) -> None:
        super().__init__(coordinator, ctn)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{ctn}_remaining"

    @property
    def native_value(self) -> float | None:
        phone = self._phone
        if not phone:
            return None
        return phone.get("remaining_gb")


class YettelExpirySensor(YettelPhoneEntity):
    """Allowance validity end date."""

    _attr_translation_key = "valid_until"
    _attr_device_class = SensorDeviceClass.DATE

    def __init__(self, coordinator: YettelCoordinator, ctn: str) -> None:
        super().__init__(coordinator, ctn)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{ctn}_valid_until"

    @property
    def native_value(self) -> date | None:
        phone = self._phone
        if not phone:
            return None
        return parse_iso_date(phone.get("end_date"))
