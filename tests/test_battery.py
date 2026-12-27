from types import MappingProxyType
from typing import TYPE_CHECKING, Protocol, cast
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntry

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

from custom_components.route_tracker.sensor import RouteTrackerSensor


class _TestDeviceRegistry(Protocol):
    def async_get_or_create(
        self,
        *,
        config_entry_id: str,
        identifiers: set[tuple[str, str]],
    ) -> dr.DeviceEntry: ...


class _TestEntityRegistry(Protocol):
    def async_get_or_create(
        self,
        domain: str,
        platform: str,
        unique_id: str,
        **kwargs: object,
    ) -> er.RegistryEntry: ...


def _get_or_create_device(
    registry: dr.DeviceRegistry,
    *,
    config_entry_id: str,
    identifiers: set[tuple[str, str]],
) -> dr.DeviceEntry:
    typed_registry = cast("_TestDeviceRegistry", cast("object", registry))
    return typed_registry.async_get_or_create(
        config_entry_id=config_entry_id,
        identifiers=identifiers,
    )


def _get_or_create_entity(
    registry: er.EntityRegistry,
    domain: str,
    platform: str,
    unique_id: str,
    *,
    device_id: str,
    original_device_class: str | None = None,
) -> er.RegistryEntry:
    kwargs: dict[str, object] = {"device_id": device_id}
    if original_device_class is not None:
        kwargs["original_device_class"] = original_device_class
    typed_registry = cast("_TestEntityRegistry", cast("object", registry))
    return typed_registry.async_get_or_create(domain, platform, unique_id, **kwargs)


async def test_battery_level_extraction(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    entity_registry: er.EntityRegistry,
) -> None:
    entry = ConfigEntry(
        version=1,
        minor_version=1,
        domain="test",
        title="test",
        data={},
        source="user",
        options={},
        discovery_keys=MappingProxyType({}),
        subentries_data=None,
        unique_id=None,
    )

    with patch.object(
        hass.config_entries,
        "async_get_entry",
        return_value=entry,
    ):
        device = _get_or_create_device(
            device_registry,
            config_entry_id=entry.entry_id,
            identifiers={("test", "test_id")},
        )

    tracker_entry = _get_or_create_entity(
        entity_registry,
        "device_tracker",
        "test",
        "tracker",
        device_id=device.id,
    )

    battery_entry = _get_or_create_entity(
        entity_registry,
        "sensor",
        "test",
        "battery",
        device_id=device.id,
        original_device_class="battery",
    )

    hass.states.async_set(battery_entry.entity_id, "64")

    hass.states.async_set(
        tracker_entry.entity_id, "home", {"latitude": 0.0, "longitude": 0.0}
    )

    sensor = RouteTrackerSensor(hass, tracker_entry.entity_id, 0.05, None)
    await sensor.async_added_to_hass()

    assert sensor.extra_state_attributes is not None
    assert sensor.extra_state_attributes.get("battery_level") == 64.0

    hass.states.async_set(battery_entry.entity_id, "63")
    hass.states.async_set(
        tracker_entry.entity_id, "home", {"latitude": 1.0, "longitude": 1.0}
    )
    await hass.async_block_till_done()

    assert sensor.extra_state_attributes.get("battery_level") == 63.0

    battery2_entry = _get_or_create_entity(
        entity_registry,
        "sensor",
        "test",
        "battery2",
        device_id=device.id,
        original_device_class="battery",
    )
    hass.states.async_set(battery2_entry.entity_id, "100")

    hass.states.async_set(
        tracker_entry.entity_id, "home", {"latitude": 2.0, "longitude": 2.0}
    )
    await hass.async_block_till_done()

    assert "battery_level" not in sensor.extra_state_attributes

    hass.states.async_set(
        tracker_entry.entity_id,
        "home",
        {"latitude": 3.0, "longitude": 3.0, "battery_level": 55},
    )
    await hass.async_block_till_done()

    assert sensor.extra_state_attributes.get("battery_level") == 55.0

    hass.states.async_set(
        tracker_entry.entity_id,
        "home",
        {"latitude": 4.0, "longitude": 4.0, "battery_level": "invalid"},
    )
    await hass.async_block_till_done()
    assert "battery_level" not in sensor.extra_state_attributes

    entity_registry.async_remove(battery2_entry.entity_id)

    hass.states.async_set(battery_entry.entity_id, "invalid")

    hass.states.async_set(
        tracker_entry.entity_id, "home", {"latitude": 5.0, "longitude": 5.0}
    )
    await hass.async_block_till_done()

    assert "battery_level" not in sensor.extra_state_attributes
