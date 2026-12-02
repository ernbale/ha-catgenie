"""Setup, entities, commands and actions."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .conftest import MID

# unique_id suffixes created by kclif9/hasscatgenie: all must still exist
KCLIF9_KEYS = {
    "status", "problem", "heater_fault", "fan_shutter", "occupancy",
    "operation_error", "network_type", "start_clean", "volume_level",
    "cat_delay", "cat_sensitivity", "auto_lock_delay", "cleaning_mode",
    "sani_solution", "clean_progress", "total_cycles", "last_clean",
    "child_lock", "extra_dry", "extra_wash", "extra_shake",
}


async def _setup(hass: HomeAssistant, entry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _eid(hass: HomeAssistant, platform: str, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(platform, "catgenie", f"{MID}_{key}")
    assert entity_id, key
    return entity_id


async def test_setup_keeps_kclif9_unique_ids(hass, mock_client, config_entry) -> None:
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED
    keys = {
        e.unique_id.removeprefix(f"{MID}_")
        for e in er.async_entries_for_config_entry(er.async_get(hass), config_entry.entry_id)
    }
    assert KCLIF9_KEYS <= keys
    device = dr.async_get(hass).async_get_device(identifiers={("catgenie", MID)})
    assert device.name == "Lettiera automatica"


async def test_states(hass, mock_client, config_entry) -> None:
    await _setup(hass, config_entry)
    assert hass.states.get(_eid(hass, "sensor", "sani_solution")).state == "72"
    assert hass.states.get(_eid(hass, "binary_sensor", "status")).state == "off"
    assert hass.states.get(_eid(hass, "binary_sensor", "connected")).state == "on"
    assert hass.states.get(_eid(hass, "binary_sensor", "sani_low")).state == "off"
    assert hass.states.get(_eid(hass, "select", "cleaning_mode")).state == "automatic"
    assert hass.states.get(_eid(hass, "number", "cat_delay")).state == "600"
    assert hass.states.get(_eid(hass, "switch", "extra_wash")).state == "on"
    assert hass.states.get(_eid(hass, "sensor", "clean_progress")).state == "unavailable"
    assert hass.states.get(_eid(hass, "sensor", "state")).state == "idle"
    assert hass.states.get(_eid(hass, "sensor", "total_cycles")).state == "1234"
    # visit history: 2 today on this unit, the OTHER unit's visit ignored
    assert hass.states.get(_eid(hass, "sensor", "visits_today")).state == "2"
    cycles = hass.states.get(_eid(hass, "sensor", "cycles_today"))
    assert cycles.state == "1"
    assert cycles.attributes["recent_cycles"][0]["aborted"] is False
    last = hass.states.get(_eid(hass, "sensor", "last_visit"))
    assert last.state not in ("unknown", "unavailable")
    assert last.attributes["duration_seconds"] == 35
    assert last.attributes["recent_visits"][0]["cat"] == "Micio"
    assert len(last.attributes["recent_visits"]) == 3
    mock_client.get_pet_statistics.assert_awaited()


async def test_offline_unit(hass, mock_client, config_entry, thing) -> None:
    thing["reportedStatus"] = "disconnected"
    await _setup(hass, config_entry)
    assert hass.states.get(_eid(hass, "binary_sensor", "connected")).state == "off"
    assert hass.states.get(_eid(hass, "sensor", "sani_solution")).state == "unavailable"
    assert hass.states.get(_eid(hass, "sensor", "last_visit")).state != "unavailable"


async def test_cleaning_states(hass, mock_client, config_entry, thing) -> None:
    thing["operationStatus"] = {"state": 129, "progress": 40}
    await _setup(hass, config_entry)
    assert hass.states.get(_eid(hass, "binary_sensor", "status")).state == "on"
    assert hass.states.get(_eid(hass, "sensor", "clean_progress")).state == "40"
    assert hass.states.get(_eid(hass, "sensor", "state")).state == "special_cleaning"


async def _press(hass, key) -> None:
    await hass.services.async_call(
        "button", "press", {"entity_id": _eid(hass, "button", key)}, blocking=True
    )


def _avail(hass, key) -> bool:
    return hass.states.get(_eid(hass, "button", key)).state != "unavailable"


async def test_buttons_when_idle(hass, mock_client, config_entry) -> None:
    await _setup(hass, config_entry)
    assert _avail(hass, "start_clean") and _avail(hass, "start_special_clean")
    assert not _avail(hass, "pause_clean")
    assert not _avail(hass, "resume_clean")
    assert not _avail(hass, "stop_clean")
    for key, state in (("start_clean", 1), ("start_special_clean", 129)):
        mock_client.set_operation.reset_mock()
        await _press(hass, key)
        mock_client.set_operation.assert_awaited_once_with(MID, state)


async def test_buttons_while_cleaning(hass, mock_client, config_entry, thing) -> None:
    thing["operationStatus"] = {"state": 1, "progress": 30}
    await _setup(hass, config_entry)
    assert not _avail(hass, "start_clean") and not _avail(hass, "start_special_clean")
    assert _avail(hass, "pause_clean") and _avail(hass, "stop_clean")
    assert not _avail(hass, "resume_clean")
    for key, state in (("pause_clean", 2), ("stop_clean", 4)):
        mock_client.set_operation.reset_mock()
        await _press(hass, key)
        mock_client.set_operation.assert_awaited_once_with(MID, state)


async def test_buttons_while_paused(hass, mock_client, config_entry, thing) -> None:
    thing["operationStatus"] = {"state": 2, "progress": 30}
    await _setup(hass, config_entry)
    assert _avail(hass, "resume_clean") and _avail(hass, "stop_clean")
    assert not _avail(hass, "pause_clean") and not _avail(hass, "start_clean")
    await _press(hass, "resume_clean")
    mock_client.set_operation.assert_awaited_once_with(MID, 3)


async def test_cleaning_mode_writes_whole_configuration(hass, mock_client, config_entry) -> None:
    await _setup(hass, config_entry)
    entity_id = _eid(hass, "select", "cleaning_mode")
    for option, mode, manual in (("manual", 0, 1), ("scheduled", 1, 0), ("automatic", 0, 0)):
        mock_client.set_configuration.reset_mock()
        await hass.services.async_call(
            "select", "select_option", {"entity_id": entity_id, "option": option}, blocking=True
        )
        mid, cfg = mock_client.set_configuration.await_args.args
        assert mid == MID
        assert cfg["manual"] == manual and cfg["mode"] == mode
        assert cfg["catSense"] == 16 and cfg["schedule"] == ["06:00:00", "18:00:00"]


async def test_switch_and_number(hass, mock_client, config_entry) -> None:
    await _setup(hass, config_entry)
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _eid(hass, "switch", "extra_shake")}, blocking=True
    )
    cfg = mock_client.set_configuration.await_args.args[1]
    assert cfg["binaryElements"] == {"EXTRA_WASH": True, "EXTRA_SHAKE": False}
    await hass.services.async_call(
        "number", "set_value",
        {"entity_id": _eid(hass, "number", "cat_delay"), "value": 900}, blocking=True,
    )
    assert mock_client.set_configuration.await_args.args[1]["catDelay"] == 900


async def test_set_schedule_action(hass, mock_client, config_entry) -> None:
    await hass.config.async_set_time_zone("UTC")
    await _setup(hass, config_entry)
    device = dr.async_get(hass).async_get_device(identifiers={("catgenie", MID)})
    await hass.services.async_call(
        "catgenie", "set_schedule",
        {"device_id": device.id, "times": ["20:00", "08:00"]}, blocking=True,
    )
    cfg = mock_client.set_configuration.await_args.args[1]
    assert cfg["schedule"] == ["08:00:00", "20:00:00"]
    assert cfg["mode"] == 1 and cfg["manual"] == 0


async def test_unload(hass, mock_client, config_entry) -> None:
    await _setup(hass, config_entry)
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    mock_client.async_close.assert_awaited()


async def test_do_not_disturb_times(hass, mock_client, config_entry) -> None:
    await hass.config.async_set_time_zone("Europe/Rome")
    await _setup(hass, config_entry)
    start = hass.states.get(_eid(hass, "time", "dnd_start"))
    assert start.state in ("22:00:00", "23:00:00")  # 21:00 UTC, CET or CEST
    await hass.services.async_call(
        "time", "set_value",
        {"entity_id": _eid(hass, "time", "dnd_end"), "time": "07:30:00"}, blocking=True,
    )
    cfg = mock_client.set_configuration.await_args.args[1]
    assert cfg["dndTo"] in ("06:30:00", "05:30:00")
    assert cfg["dndFrom"] == "21:00:00"
