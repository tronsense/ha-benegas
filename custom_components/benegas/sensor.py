"""Sensoren für den Benegas Gastank."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import BenegasConfigEntry
from .const import DOMAIN
from .coordinator import BenegasCoordinator


def _num(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _level(t: dict) -> float | None:
    return _num((t.get("last_reading") or {}).get("currentFillingLevel"))


def _capacity(t: dict) -> float | None:
    return _num(t.get("capacity"))


def _max_level(t: dict) -> float | None:
    return _num(t.get("max_filling_level_percentage"))


def _mul_pct(a: float | None, pct: float | None) -> float | None:
    return None if a is None or pct is None else round(a * pct / 100, 1)


@dataclass(frozen=True, kw_only=True)
class BenegasSensorDescription(SensorEntityDescription):
    value_fn: Callable[[dict], Any]
    attrs_fn: Callable[[dict], dict[str, Any]] | None = None


SENSORS: tuple[BenegasSensorDescription, ...] = (
    BenegasSensorDescription(
        key="filling_level",
        translation_key="filling_level",
        icon="mdi:propane-tank",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_level,
        # wie im PHP-Script: komplettes last_reading als Attribute
        attrs_fn=lambda t: dict(t.get("last_reading") or {}),
    ),
    BenegasSensorDescription(
        key="volume",
        translation_key="volume",
        icon="mdi:propane-tank",
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda t: _mul_pct(_capacity(t), _level(t)),
    ),
    BenegasSensorDescription(
        key="refill_possible",
        translation_key="refill_possible",
        icon="mdi:gas-station",
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda t: (
            None
            if (lvl := _level(t)) is None or (mx := _max_level(t)) is None
            else max(0.0, _mul_pct(_capacity(t), mx - lvl) or 0.0)
        ),
    ),
    BenegasSensorDescription(
        key="capacity",
        translation_key="capacity",
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_capacity,
    ),
    BenegasSensorDescription(
        key="max_filling_level",
        translation_key="max_filling_level",
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_max_level,
    ),
    BenegasSensorDescription(
        key="max_filling_quantity",
        translation_key="max_filling_quantity",
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda t: _mul_pct(_capacity(t), _max_level(t)),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BenegasConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(BenegasSensor(coordinator, entry, d) for d in SENSORS)


class BenegasSensor(CoordinatorEntity[BenegasCoordinator], SensorEntity):
    _attr_has_entity_name = True
    entity_description: BenegasSensorDescription

    def __init__(
        self,
        coordinator: BenegasCoordinator,
        entry: BenegasConfigEntry,
        description: BenegasSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.unique_id or entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id or entry.entry_id)},
            name="Benegas Tank",
            manufacturer="Benegas",
            configuration_url="https://mijn.benegas.be",
        )

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)
