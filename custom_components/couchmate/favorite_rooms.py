"""Read-only room suggestions and additive, administrator-confirmed selection."""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy

from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er

from .const import CONFIGURATION_MANAGER, DOMAIN, SELECTION_MODEL_VERSION
from .favorites import ranked_lights


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _protected_rooms(runtime, entities, devices) -> set[str]:
    """An explicit empty selection counts too. Never edit any profile."""
    protected = set(runtime.get("selection_model", {}).get("areas", {}))
    for key in ("areas", "room_temperatures", "room_humidities", "room_climates"):
        protected.update(runtime.get(key, ()))
    for device_id in runtime.get("devices", ()):
        if device := devices.async_get(device_id):
            protected.add(device.area_id)
    for key in ("explicit_entities", "entities", "excluded_entities"):
        for eid in runtime.get(key, ()):
            if entry := entities.async_get(eid):
                device = devices.async_get(entry.device_id) if entry.device_id else None
                protected.add(entry.area_id or (device.area_id if device else None))
    manager = runtime.get(CONFIGURATION_MANAGER)
    if not manager:
        return protected
    snapshot = manager.snapshot()
    protected.update(snapshot.get("home", {}).get("rooms", {}))
    protected.update(snapshot.get("backgrounds", {}).get("areas", {}))
    for profile in snapshot["profiles"].values():
        prefs = _mapping(profile.get("settings", {}).get("companion"))
        for key in ("hero_entity_order", "hero_center_order", "hero_hidden_entity_ids",
                    "hero_card_sizes", "hero_slot_selections", "hero_layouts"):
            protected.update(_mapping(prefs.get(key)))
        for key in ("known_room_ids", "enabled_room_ids"):
            if isinstance(prefs.get(key), list):
                protected.update(room for room in prefs[key] if isinstance(room, str))
        if isinstance(prefs.get("hero_room_id"), str):
            protected.add(prefs["hero_room_id"])
        layout = profile.get("dashboard_layout", {})
        protected.update(layout.get("room_order", ()))
        for key in layout.get("widget_orders", {}):
            protected.add(key.removeprefix("hero|"))
    return protected


def room_suggestions(hass) -> dict[str, list[dict] | None]:
    """None means protected, [] means no suitable controls. Admin view only."""
    areas = ar.async_get(hass)
    entities = er.async_get(hass)
    devices = dr.async_get(hass)
    runtime = hass.data[DOMAIN]
    protected = _protected_rooms(runtime, entities, devices)
    excluded = set(runtime.get("excluded_entities", ()))
    by_room = defaultdict(list)
    for entry in entities.entities.values():
        eid = entry.entity_id
        if (not eid.startswith(("light.", "switch.")) or eid in excluded or entry.disabled
                or getattr(entry, "hidden_by", None) or getattr(entry, "hidden", False)
                or getattr(entry, "entity_category", None)):
            continue
        device = devices.async_get(entry.device_id) if entry.device_id else None
        if entry.device_id and (device is None or getattr(device, "disabled_by", None)
                                or getattr(device, "disabled", False)):
            continue
        room = entry.area_id or (device.area_id if device else None)
        if room not in areas.areas or room in protected:
            continue
        state = hass.states.get(eid)
        if state is None or state.state not in ("on", "off"):
            continue
        by_room[room].append({
            "entity_id": eid,
            "name": getattr(entry, "name", None) or getattr(entry, "original_name", None) or state.name or eid,
            "device_name": (getattr(device, "name_by_user", None) or getattr(device, "name", None)),
            "platform": getattr(entry, "platform", None),
            "attributes": state.attributes,
        })

    result = {}
    for room in areas.areas:
        if room in protected:
            result[room] = None
            continue
        names = {item["entity_id"]: item["name"] for item in by_room[room]}
        result[room] = [
            {**item, "name": names[item["entity_id"]]} for item in ranked_lights(by_room[room])
        ]
    return result


def selection_with_favorites(hass, choices: dict) -> dict | None:
    """Validate the entire batch against fresh state before changing anything."""
    current = hass.data[DOMAIN]
    eligible = room_suggestions(hass)
    model = deepcopy(current["selection_model"])
    if model.get("version") != SELECTION_MODEL_VERSION:
        return None
    rooms = model.setdefault("areas", {})
    entities = er.async_get(hass)
    devices = dr.async_get(hass)
    for room, ids in choices.items():
        allowed = {item["entity_id"] for item in eligible.get(room) or ()}
        if (not isinstance(ids, list) or not 1 <= len(ids) <= 3
                or not all(isinstance(eid, str) and eid in allowed for eid in ids)
                or len(set(ids)) != len(ids)):
            return None
        # A new room must not implicitly grant access to unrelated media players.
        cfg = {"devices": {}, "hero_order": list(ids), "auto_media": False}
        for eid in ids:
            entry = entities.async_get(eid)
            device = devices.async_get(entry.device_id) if entry.device_id else None
            if device and device.area_id == room:
                device_cfg = cfg["devices"].setdefault(device.id, {"mode": "entities", "entities": []})
                device_cfg["entities"].append(eid)
            else:
                # HA helpers can be assigned directly, even without a device.
                cfg.setdefault("room_lights", []).append(eid)
        rooms[room] = cfg
    return model
