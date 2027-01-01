"""Room-bound projections for paired clients. Never mutate the shared selection."""
from __future__ import annotations

import math
import re
from collections import defaultdict, deque
from collections.abc import Mapping
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .room_access import client_cameras
from .security_dashboard import configured_security_dashboard, valid_security_entity
from .washdata import selected_washdata_rooms, washdata_entry_id, washdata_sensor_entity_ids


def area_icon_fields(area: Any) -> dict[str, str]:
    """Include only an explicit MDI icon from an already visible HA area."""
    icon = getattr(area, "icon", None)
    if isinstance(icon, str) and re.fullmatch(r"mdi:[a-z0-9]+(?:-[a-z0-9]+)*", icon):
        return {"icon": icon}
    return {}


def _effective_client_entity_ids(
    hass: HomeAssistant, *, include_security: bool = True
) -> list[str]:
    """Return the entities exposed to and controllable by a CouchMate client."""
    domain_data = hass.data.get(DOMAIN, {})
    configured_area_ids = list(domain_data.get("areas", []))
    full_device_ids = set(domain_data.get("devices", []))
    explicit_entity_ids = list(domain_data.get("explicit_entities", []))
    excluded_entity_ids = list(domain_data.get("excluded_entities", []))
    room_temperature_ids = dict(domain_data.get("room_temperatures", {}))
    room_humidity_ids = dict(domain_data.get("room_humidities", {}))
    room_climate_ids = dict(domain_data.get("room_climates", {}))
    selection_model = dict(domain_data.get("selection_model", {}))
    configured_flow_entity_ids = [
        str(entity_id)
        for area_cfg in dict(selection_model.get("areas", {})).values()
        if isinstance(area_cfg, dict)
        for entity_id in area_cfg.get("flow_entities", [])[:3]
        if entity_id
    ]
    configured_timer_entity_ids = [
        entity_id
        for area_cfg in dict(selection_model.get("areas", {})).values()
        if isinstance(area_cfg, dict) and isinstance(area_cfg.get("timer_entities"), list)
        for entity_id in area_cfg["timer_entities"]
        if isinstance(entity_id, str) and entity_id.startswith("timer.")
    ]
    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)
    configured_washdata_entity_ids = [
        entity_id
        for device_id in selected_washdata_rooms(selection_model)
        if (device := device_registry.async_get(device_id)) is not None
        for entity_id in washdata_sensor_entity_ids(device, entity_registry).values()
    ]
    security_dashboard = configured_security_dashboard(selection_model)
    configured_security_entity_ids = (
        [
            entity_id
            for kind, field in (
                ("alarm", "alarm_entity_ids"),
                ("camera", "camera_entity_ids"),
                ("contact", "contact_entity_ids"),
            )
            for entity_id in security_dashboard[field]
            if valid_security_entity(
                entity_id, kind, entity_registry.async_get(entity_id), hass.states.get(entity_id)
            )
        ]
        if include_security and security_dashboard["enabled"] else []
    )

    # Resolve registry-backed selections for every client snapshot instead of
    # relying on the flattened list created when Core started or the selection
    # was saved. Home Assistant can add an entity to a selected device or add a
    # device to a legacy selected area at any time; polling clients must see
    # those changes without a Core reload.
    from . import _resolve_filter

    selected = sorted(_resolve_filter(
        hass,
        areas=configured_area_ids,
        devices=list(full_device_ids),
        entities=explicit_entity_ids,
        excluded_entities=excluded_entity_ids,
    ))

    full_device_entity_ids = [
        entry.entity_id
        for entry in entity_registry.entities.values()
        if entry.device_id in full_device_ids
        and hass.states.get(entry.entity_id) is not None
    ]

    selection_model_area_ids = {
        str(area_id)
        for area_id, cfg in dict(selection_model.get("areas", {})).items()
        if area_id and isinstance(cfg, dict) and cfg.get("auto_media") is not False
    }
    configured_media_entity_ids: list[str] = []
    for entry in entity_registry.entities.values():
        if entry.disabled or not entry.entity_id.startswith("media_player."):
            continue
        if hass.states.get(entry.entity_id) is None:
            continue
        device = device_registry.async_get(entry.device_id) if entry.device_id else None
        entity_area_id = entry.area_id or (device.area_id if device else None)
        if entity_area_id and entity_area_id in selection_model_area_ids:
            configured_media_entity_ids.append(entry.entity_id)

    effective_entity_ids = list(dict.fromkeys([
        *selected,
        *full_device_entity_ids,
        *configured_media_entity_ids,
        *room_temperature_ids.values(),
        *room_humidity_ids.values(),
        *room_climate_ids.values(),
        *configured_flow_entity_ids,
        *configured_timer_entity_ids,
        *configured_washdata_entity_ids,
        *configured_security_entity_ids,
    ]))

    # Weather is configured once for the global dashboard header. It must not
    # enter the room entity stream, otherwise the weather station's Home
    # Assistant area (for example "Garten") becomes an unintended room.
    return [
        entity_id
        for entity_id in effective_entity_ids
        if not entity_id.startswith("weather.")
    ]


def entity_area(hass: HomeAssistant, entity_id: str, entry, device) -> str | None:
    """Resolve the same area for authorization, client records and layout metadata."""
    area_id = (entry.area_id if entry else None) or (device.area_id if device else None)
    if device is not None and washdata_entry_id(device) is not None:
        # A room-local WashData pick is a CouchMate assignment. It does not
        # mutate the device or the individual sensors in Home Assistant.
        area_id = selected_washdata_rooms(
            hass.data.get(DOMAIN, {}).get("selection_model", {})
        ).get(device.id, area_id)
    if area_id is None and entity_id.startswith("timer."):
        # Helpers need not belong to a HA area. The configurator can assign
        # such a timer to exactly one CouchMate room without changing HA.
        selection_model = hass.data.get(DOMAIN, {}).get("selection_model", {})
        model_areas = selection_model.get("areas", {}) if isinstance(selection_model, dict) else {}
        if isinstance(model_areas, dict):
            area_id = next((
                room_id for room_id, room in model_areas.items()
                if isinstance(room, dict)
                and isinstance(room.get("timer_entities"), list)
                and entity_id in room["timer_entities"]
            ), None)
    return area_id


# Restrict the projection to room functionality. Scripts, scenes, alarms and
# other indirect actions can affect devices that have no relation to the area
# of the action itself. The global dashboards have their own selections.
_ROOM_DOMAINS = frozenset({
    "light", "switch", "cover", "climate", "media_player", "camera", "image",
    "timer", "sensor", "binary_sensor",
})


def _members(entry, state) -> set[str] | None:
    """Recognize HA groups and media zones. Unknown membership is unsafe."""
    members = set()
    for key in ("entity_id", "group_members", "entity_ids", "members"):
        if key not in state.attributes:
            continue
        values = state.attributes[key]
        if isinstance(values, str):
            values = [values]
        if not isinstance(values, (list, tuple, set, frozenset)):
            return None
        for member in values:
            if not isinstance(member, str) or not member:
                return None
            members.add(member)
    if getattr(entry, "platform", None) in {"group", "light_group", "media_player_group"} and not members:
        return None
    return members


def selectable_cameras(hass: HomeAssistant) -> list[dict[str, str]]:
    """List only globally selected image sources usable in a restricted room."""
    areas = frozenset(ar.async_get(hass).areas)
    selected = _room_entities(hass, areas, None)
    cameras = []
    for eid, area in selected.items():
        if eid.startswith(("camera.", "image.")):
            state = hass.states.get(eid)
            name = getattr(state, "name", None) or state.attributes.get("friendly_name") or eid
            cameras.append({"id": eid, "name": str(name), "area_id": area})
    return sorted(cameras, key=lambda item: (item["name"].casefold(), item["id"]))


def allowed_entities(
    hass: HomeAssistant, areas: frozenset[str], client_id: str
) -> dict[str, str]:
    """Use the same image policy for every restricted read and write."""
    return _room_entities(hass, areas, client_cameras(hass, client_id))


def _room_entities(
    hass: HomeAssistant, areas: frozenset[str], cameras: frozenset[str] | None
) -> dict[str, str]:
    """Resolve current room grants for reads, commands and configuration.

    A profile narrows the normal Core selection; it cannot grant an unselected
    entity. Use live registries rather than cached room names or profile IDs.
    """
    if not areas:
        return {}
    registry = er.async_get(hass)
    devices = dr.async_get(hass)
    rooms = ar.async_get(hass).areas
    excluded = set(hass.data[DOMAIN].get("excluded_entities", ()))
    selected = _effective_client_entity_ids(hass, include_security=False)
    candidates: dict[str, str] = {}
    groups: dict[str, set[str]] = {}
    neighbours = defaultdict(set)
    # A player outside the room can be the only one publishing its zone.
    # Treat zone membership as bidirectional, including unselected players.
    for entry in registry.entities.values():
        eid = entry.entity_id
        if not eid.startswith("media_player."):
            continue
        if (state := hass.states.get(eid)) is not None:
            for member in _members(entry, state) or ():
                neighbours[member].add(eid)
                neighbours[eid].add(member)

    # Favorite groups may be selected without individually selecting each
    # bulb. Inspect members for safety but never add them to the grant.
    pending = deque(selected)
    seen = set()
    while pending:
        eid = pending.popleft()
        if eid in seen or eid in excluded or eid.partition(".")[0] not in _ROOM_DOMAINS:
            continue
        seen.add(eid)
        # Check referenced group members too. An allowed group must never
        # expose an image source denied by the profile.
        if cameras is not None and eid.startswith(("camera.", "image.")) and eid not in cameras:
            continue
        entry = registry.async_get(eid)
        state = hass.states.get(eid)
        if entry is None or entry.disabled or state is None:
            continue
        device = devices.async_get(entry.device_id) if entry.device_id else None
        if entry.device_id and (device is None or getattr(device, "disabled_by", None)
                                 or getattr(device, "disabled", False)):
            continue
        area = entity_area(hass, eid, entry, device)
        if area not in areas or area not in rooms:
            continue
        # A stale helper assignment must not override a move in HA.
        registry_area = entry.area_id or (device.area_id if device else None)
        if registry_area and registry_area != area:
            continue
        # These helpers can forward to other rooms or arbitrary services
        # without exposing their full set of targets in state attributes.
        if getattr(entry, "platform", None) in {
            "template", "switch_as_x", "universal", "generic_thermostat", "proxy", "bayesian",
        }:
            continue
        members = _members(entry, state)
        if members is None:
            continue
        candidates[eid] = area
        if members and not eid.startswith("media_player."):
            groups[eid] = members
            pending.extend(members)

    # Resolve nested HA light/switch groups from their leaves. A missing,
    # excluded, foreign, or cyclic member prevents the entire group from
    # becoming a target. Media zones commonly include their own identifier
    # and are joined bidirectionally, unlike ordinary groups.
    parents = defaultdict(list)
    ready = deque()
    unsafe_media = set()
    for eid, area in candidates.items():
        if eid.startswith("media_player.") and any(
            not member.startswith("media_player.") or candidates.get(member) != area
            for member in neighbours[eid]
        ):
            unsafe_media.add(eid)
        elif eid not in groups:
            ready.append(eid)
        elif all(member.partition(".")[0] == eid.partition(".")[0]
                 and candidates.get(member) == area for member in groups[eid]):
            for member in groups[eid]:
                parents[member].append(eid)
    visible = set()
    while ready:
        member = ready.popleft()
        visible.add(member)
        for parent in parents[member]:
            groups[parent].discard(member)
            if not groups[parent]:
                ready.append(parent)

    # Suppress the whole connected zone if it crosses rooms.
    pending = deque(unsafe_media)
    while pending:
        for linked in neighbours[pending.popleft()] - unsafe_media:
            unsafe_media.add(linked)
            pending.append(linked)
    return {eid: candidates[eid] for eid in selected if eid in visible and eid not in unsafe_media}


# Include only attributes consumed by room cards. In particular do not expose
# arbitrary entity lists, signed artwork URLs, camera tokens or media sources.
_ATTRIBUTES = {
    "light": {"brightness", "color_temp_kelvin", "color_mode", "supported_color_modes", "hs_color"},
    "cover": {"current_position", "current_tilt_position"},
    "climate": {"temperature", "target_temp_low", "target_temp_high", "current_temperature",
                "current_humidity", "humidity", "temperature_unit", "min_temp", "max_temp",
                "target_temp_step", "hvac_action", "hvac_modes"},
    "media_player": {"volume_level", "is_volume_muted", "media_title", "media_artist",
                     "media_album_name", "media_duration", "media_position", "media_position_updated_at",
                     "media_content_type"},
    "timer": {"duration", "remaining", "finishes_at"},
}
_COMMON_ATTRIBUTES = {"device_class", "unit_of_measurement", "supported_features"}
_COLOR_MODES = {"hs", "xy", "rgb", "rgbw", "rgbww"}
_LIGHT_MODES = _COLOR_MODES | {"onoff", "brightness", "color_temp", "white"}
_ENTITY_LINK = re.compile(
    r"\b(?:" + "|".join(sorted(_ROOM_DOMAINS | {"scene", "script", "alarm_control_panel", "group"}))
    + r")\.[a-z0-9_]+\b", re.IGNORECASE
)


def _light_modes(value: Any) -> set[str]:
    if not isinstance(value, (list, tuple, set, frozenset)):
        return set()
    return {mode for mode in value if isinstance(mode, str) and mode in _LIGHT_MODES}


def supports_light_color(attributes: Mapping[str, Any]) -> bool:
    """HA converts a hue/saturation pair for RGB and XY lights as well."""
    return bool(_light_modes(attributes.get("supported_color_modes")) & _COLOR_MODES)


def _valid_hs_color(value: Any) -> bool:
    return (
        isinstance(value, (list, tuple)) and len(value) == 2
        and all(type(n) in (float, int) and 0 <= n <= upper
                for n, upper in zip(value, (360, 100)))
    )


def room_attributes(entity_id: str, attributes: dict[str, Any]) -> dict[str, Any]:
    """Project JSON-safe attributes to primitive, non-target-bearing values."""
    result = {}
    for key in _COMMON_ATTRIBUTES | _ATTRIBUTES.get(entity_id.partition(".")[0], set()):
        value = attributes.get(key)
        if key == "supported_color_modes":
            if modes := _light_modes(value):
                result[key] = sorted(modes)
        elif key == "hs_color":
            if _valid_hs_color(value):
                result[key] = list(value)
        elif key == "hvac_modes" and isinstance(value, list):
            result[key] = [mode for mode in value if isinstance(mode, str) and mode in _HVAC_MODES]
        elif isinstance(value, (bool, int)) or (isinstance(value, float) and math.isfinite(value)):
            result[key] = value
        elif (isinstance(value, str) and "://" not in value and "/api/" not in value
              and not _ENTITY_LINK.search(value)):
            result[key] = value
    return result


_HVAC_MODES = {"off", "heat", "cool", "heat_cool", "auto", "dry", "fan_only"}
_SERVICE_KEYS = {
    ("light", "turn_on"): "brightness_pct",
    ("timer", "start"): "duration",
    ("timer", "change"): "duration",
    ("media_player", "volume_set"): "volume_level",
    ("media_player", "volume_mute"): "is_volume_muted",
    ("cover", "set_cover_position"): "position",
    ("climate", "set_temperature"): "temperature",
    ("climate", "set_hvac_mode"): "hvac_mode",
}


def valid_room_service_data(domain: str, service: str, data: dict[str, Any]) -> bool:
    """Reject all secondary selectors and nested targets before HA dispatch."""
    if domain not in _ROOM_DOMAINS:
        return False
    if domain == "light" and service == "turn_on" and "hs_color" in data:
        if not _valid_hs_color(data["hs_color"]):
            return False
        # A combined colour and brightness change is one targeted HA action.
        data = {k: v for k, v in data.items() if k != "hs_color"}
    if not data:
        return True
    key = _SERVICE_KEYS.get((domain, service))
    if key is None or set(data) != {key}:
        return False
    value = data[key]
    if key == "hvac_mode":
        return isinstance(value, str) and value in _HVAC_MODES
    if key == "is_volume_muted":
        return isinstance(value, bool) or (isinstance(value, str) and value.lower() in {"true", "false"})
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return False
    try:
        number = float(value)
        if key in ("position", "brightness_pct"):
            return 0 <= number <= 100
        if key == "volume_level":
            return 0 <= number <= 1
        return math.isfinite(number)
    except (ValueError, OverflowError):
        return False
