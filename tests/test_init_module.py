"""Tests for Translink __init__ setup and unload handlers."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.translink import (
    PLATFORMS,
    async_setup_entry,
    async_unload_entry,
)
from custom_components.translink.const import (
    CONF_MODE,
    DOMAIN,
    MODE_JOURNEY,
    MODE_WINDOW,
)


async def test_async_setup_entry_success(hass: HomeAssistant) -> None:
    """Test successful setup of entry."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_MODE: MODE_JOURNEY},
    )
    entry.add_to_hass(hass)

    with (
        patch("custom_components.translink.coordinator.async_get_clientsession"),
        patch(
            "custom_components.translink.coordinator.TranslinkCoordinator.async_config_entry_first_refresh",
            new_callable=AsyncMock,
        ),
        patch(
            "homeassistant.config_entries.ConfigEntries.async_forward_entry_setups",
            return_value=True,
        ) as mock_forward,
    ):
        result = await async_setup_entry(hass, entry)

    assert result is True
    assert entry.runtime_data is not None
    assert not entry.update_listeners
    mock_forward.assert_awaited_once_with(entry, PLATFORMS)


async def test_invalid_recurring_weekdays_fail_setup_before_polling(
    hass: HomeAssistant,
) -> None:
    """A corrupt saved schedule fails with a reconfiguration message."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_MODE: MODE_WINDOW,
            "start_location_id": "SI:100",
            "end_location_id": "SI:101",
            "window_start": "07:30",
            "window_end": "08:00",
            "window_weekdays": ["7"],
        },
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.translink.client.TranslinkClient.plan_journey"
    ) as plan:
        assert not await hass.config_entries.async_setup(entry.entry_id)

    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert entry.reason == "Invalid commute window schedule. Reconfigure the entry."
    plan.assert_not_awaited()


async def test_async_unload_entry_success(hass: HomeAssistant) -> None:
    """Test successful unload shuts down runtime_data coordinator."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_MODE: MODE_JOURNEY},
    )
    entry.add_to_hass(hass)
    coordinator = MagicMock()
    coordinator.async_shutdown = AsyncMock()
    entry.runtime_data = coordinator

    with patch(
        "homeassistant.config_entries.ConfigEntries.async_unload_platforms",
        return_value=True,
    ):
        result = await async_unload_entry(hass, entry)

    assert result is True
    coordinator.async_shutdown.assert_awaited_once()


async def test_async_unload_entry_failure(hass: HomeAssistant) -> None:
    """Test failed unload leaves runtime data active."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_MODE: MODE_JOURNEY},
    )
    entry.add_to_hass(hass)
    coordinator = MagicMock()
    coordinator.async_shutdown = AsyncMock()
    entry.runtime_data = coordinator

    with patch(
        "homeassistant.config_entries.ConfigEntries.async_unload_platforms",
        return_value=False,
    ):
        result = await async_unload_entry(hass, entry)

    assert result is False
    coordinator.async_shutdown.assert_not_awaited()


def test_icons_json_validity() -> None:
    """Test that icons.json loads and contains expected entity and service icons."""
    import json
    from pathlib import Path

    icons_file = (
        Path(__file__).parent.parent / "custom_components" / "translink" / "icons.json"
    )
    assert icons_file.is_file()

    with icons_file.open() as fp:
        icons_data = json.load(fp)

    sensor_icons = icons_data.get("entity", {}).get("sensor", {})
    assert sensor_icons.get("platform", {}).get("default") == "mdi:bus-stop-uncovered"
    assert (
        sensor_icons.get("journey_progress", {}).get("default") == "mdi:map-marker-path"
    )
    assert sensor_icons.get("window_status", {}).get("default") == "mdi:calendar-clock"
    event_icons = icons_data.get("entity", {}).get("event", {})
    assert (
        event_icons.get("journey_transition", {}).get("default")
        == "mdi:transit-transfer"
    )
    assert event_icons.get("window_trip", {}).get("default") == "mdi:bell-ring-outline"
    assert (
        icons_data.get("services", {}).get("plan_journey", {}).get("service")
        == "mdi:map-search"
    )


def test_english_translations_match_config_flow_strings() -> None:
    """English translations include all integration string keys and values."""
    import json
    from pathlib import Path

    def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            assert key not in result, f"Duplicate translation key: {key}"
            result[key] = value
        return result

    component = Path(__file__).parents[1] / "custom_components" / "translink"
    assert json.loads(
        (component / "strings.json").read_text(), object_pairs_hook=unique_object
    ) == json.loads(
        (component / "translations" / "en.json").read_text(),
        object_pairs_hook=unique_object,
    )


async def test_removing_non_window_entry_leaves_window_store_untouched(
    hass: HomeAssistant,
) -> None:
    """Journey and stop removal have no commute ledger side effect."""
    from custom_components.translink import async_remove_entry

    entry = MockConfigEntry(domain=DOMAIN)
    with patch("custom_components.translink.window_store") as store:
        await async_remove_entry(hass, entry)
    store.assert_not_called()
