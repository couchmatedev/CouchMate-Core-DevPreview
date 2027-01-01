"""Graphical room, device and entity configurator for CouchMate."""
from __future__ import annotations

import asyncio
from copy import deepcopy

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er

from . import configuration_api as client_api
from .const import (
    DOMAIN,
    CONF_AREAS,
    CONF_DEVICES,
    CONF_ENTITIES,
    CONF_EXCLUDED_ENTITIES,
    CONF_ROOM_TEMPERATURES,
    CONF_ROOM_HUMIDITIES,
    CONF_ROOM_CLIMATES,
    CONF_WEATHER_ENTITY,
    CONF_SELECTION_MODEL,
    SELECTION_MODEL_VERSION,
    CONFIGURATION_MANAGER,
    DEFAULT_PROFILE_ID,
)
from .storage import async_save_entities
from .page_layout import render_page
from .studio import DOCUMENT as STUDIO_DOCUMENT
from .room_access import client_areas
from .favorite_rooms import room_suggestions, selection_with_favorites
from .device_suggestions import suggested_entity_id
from .flow import normalize_flow_mode
from .energy_dashboard import energy_enabled
from .security_dashboard import (
    configured_security_dashboard,
    normalize_security_dashboard,
    valid_security_entity,
)
from .washdata import washdata_entry_id, washdata_sensor_entity_ids


def _name(entry, state, fallback):
    return entry.name or entry.original_name or (state.name if state else None) or fallback


def _is_humidity_entity(entity, state) -> bool:
    if entity.entity_id.startswith("sensor."):
        device_class = getattr(entity, "device_class", None) or (state.attributes.get("device_class") if state else None)
        unit = state.attributes.get("unit_of_measurement") if state else None
        return device_class == "humidity" or unit == "%" and "humid" in entity.entity_id.lower()
    return False


def _is_temperature_entity(entity, state) -> bool:
    if entity.entity_id.startswith("sensor."):
        device_class = getattr(entity, "device_class", None) or (state.attributes.get("device_class") if state else None)
        unit = state.attributes.get("unit_of_measurement") if state else None
        return device_class == "temperature" or unit in ("°C", "°F")
    return False


def _entity_area_id(entity, device_registry) -> str | None:
    if entity.area_id:
        return entity.area_id
    if entity.device_id and (device := device_registry.async_get(entity.device_id)):
        return device.area_id
    return None


def _default_profile_hero_orders(hass) -> dict[str, list[str]]:
    manager = hass.data.get(DOMAIN, {}).get(CONFIGURATION_MANAGER)
    if manager is None:
        return {}
    snapshot = manager.snapshot()
    profile = dict(snapshot.get("profiles", {}).get(DEFAULT_PROFILE_ID, {}))
    settings = dict(profile.get("settings", {}))
    companion = dict(settings.get("companion", {}))
    raw_orders = companion.get("hero_entity_order", {})
    if not isinstance(raw_orders, dict):
        return {}
    return {
        str(area_id): [str(entity_id) for entity_id in entity_ids if entity_id]
        for area_id, entity_ids in raw_orders.items()
        if isinstance(entity_ids, list)
    }


def _default_profile_hero_layouts(hass) -> dict[str, dict[str, str]]:
    manager = hass.data.get(DOMAIN, {}).get(CONFIGURATION_MANAGER)
    if manager is None:
        return {}
    snapshot = manager.snapshot()
    profile = dict(snapshot.get("profiles", {}).get(DEFAULT_PROFILE_ID, {}))
    settings = dict(profile.get("settings", {}))
    companion = dict(settings.get("companion", {}))
    raw_layouts = companion.get("hero_layouts", {})
    if not isinstance(raw_layouts, dict):
        return {}
    return {
        str(area_id): dict(layout)
        for area_id, layout in raw_layouts.items()
        if isinstance(layout, dict)
    }


async def _save_default_profile_hero_configuration(
    hass,
    hero_orders: dict[str, list[str]],
    hero_layouts: dict[str, dict[str, str]],
) -> None:
    manager = hass.data.get(DOMAIN, {}).get(CONFIGURATION_MANAGER)
    if manager is None:
        return
    snapshot = manager.snapshot()
    profile = dict(snapshot.get("profiles", {}).get(DEFAULT_PROFILE_ID, {}))
    settings = deepcopy(profile.get("settings", {}))
    companion = dict(settings.get("companion", {}))
    companion["hero_entity_order"] = deepcopy(hero_orders)
    companion["hero_layout_version"] = 1
    companion["hero_layouts"] = deepcopy(hero_layouts)
    settings["companion"] = companion
    await manager.async_update_profile(
        DEFAULT_PROFILE_ID,
        settings=settings,
        expected_revision=snapshot.get("revision"),
    )


def _admin_required(request) -> web.Response | None:
    """Keep the Home Assistant routes restricted to HA administrators."""
    user = request.get("hass_user")
    if user is not None and getattr(user, "is_admin", False):
        return None
    return web.json_response({"error": "admin_required"}, status=403)


async def _configurator_access(request, previous=None):
    """Recheck the device, its HA account and the independent administrator grant."""
    hass = request.app["hass"]
    runtime = hass.data.get(DOMAIN, {})
    configuration = runtime.get(CONFIGURATION_MANAGER)
    client_id = await client_api._client_id(request)
    if (client_id is None or configuration is None
            or runtime is not hass.data.get(DOMAIN)
            or configuration is not client_api._configuration(hass)):
        return None, client_api._error("unauthorized", 401)
    pairing = client_api._pairing(hass)
    if not pairing.client_has_capability(client_id, "configuration:write"):
        return None, client_api._error("capability_required", 403)
    if (not configuration.manages_configurator(client_id)
            or client_areas(hass, client_id) is not None):
        return None, client_api._error("configurator_required", 403)

    # A new assignment can itself be unrestricted. Never apply a pending
    # save to a different profile, account or integration instance.
    identity = (pairing, configuration, client_id, configuration.room_access(client_id)[0],
                configuration.client_user_id(client_id))
    if previous is not None and identity != previous:
        return None, client_api._error("configurator_access_changed", 403)
    return identity, None


def _apply_selection(hass, data):
    """Update the live filter before notifying the config-entry listener."""
    from . import _resolve_filter
    resolved = sorted(_resolve_filter(
        hass, areas=data[CONF_AREAS], devices=data[CONF_DEVICES],
        entities=data[CONF_ENTITIES], excluded_entities=data[CONF_EXCLUDED_ENTITIES],
    ))
    runtime = hass.data[DOMAIN]
    runtime.update({
        "areas": data[CONF_AREAS],
        "devices": data[CONF_DEVICES],
        "explicit_entities": data[CONF_ENTITIES],
        "excluded_entities": data[CONF_EXCLUDED_ENTITIES],
        "room_temperatures": data[CONF_ROOM_TEMPERATURES],
        "room_humidities": data[CONF_ROOM_HUMIDITIES],
        "room_climates": data[CONF_ROOM_CLIMATES],
        "weather_entity": data[CONF_WEATHER_ENTITY],
        "selection_model": data[CONF_SELECTION_MODEL],
        "entities": resolved,
    })
    runtime.pop("energy_dashboard_cache", None)
    runtime["energy_dashboard_generation"] = runtime.get("energy_dashboard_generation", 0) + 1
    if entry := runtime.get("entry"):
        hass.config_entries.async_update_entry(entry, data=data)
    return resolved


async def _apply_favorites(hass, choices):
    """Insert new rooms only. Never round-trip another room through the UI."""
    if not isinstance(choices, dict) or not choices:
        return web.json_response({"error": "invalid_favorites"}, status=400)
    runtime = hass.data[DOMAIN]
    model = selection_with_favorites(hass, choices)
    if model is None:
        return web.json_response({"error": "favorites_changed"}, status=409)
    data = {
        CONF_AREAS: list(runtime["areas"]),
        CONF_DEVICES: list(runtime["devices"]),
        CONF_ENTITIES: list(runtime["explicit_entities"]),
        CONF_EXCLUDED_ENTITIES: list(runtime["excluded_entities"]),
        CONF_ROOM_TEMPERATURES: dict(runtime["room_temperatures"]),
        CONF_ROOM_HUMIDITIES: dict(runtime["room_humidities"]),
        CONF_ROOM_CLIMATES: dict(runtime["room_climates"]),
        CONF_WEATHER_ENTITY: runtime["weather_entity"],
        CONF_SELECTION_MODEL: model,
    }
    if not runtime["selection_model"].get("areas"):
        legacy = {key: deepcopy(data[key]) for key in (
            CONF_AREAS, CONF_DEVICES, CONF_ENTITIES, CONF_ROOM_TEMPERATURES,
            CONF_ROOM_HUMIDITIES, CONF_ROOM_CLIMATES,
        ) if data[key]}
        if legacy:
            model["legacy_selection"] = legacy
        model["weather"] = data[CONF_WEATHER_ENTITY]
    for ids in choices.values():
        data[CONF_ENTITIES].extend(ids)
    await async_save_entities(hass, data)
    _apply_selection(hass, data)
    return web.json_response({"success": True, "area_count": len(choices)})


class CouchMateConfiguratorView(HomeAssistantView):
    url = "/couchmate/configurator"
    name = "couchmate:configurator"
    requires_auth = False

    async def get(self, request):
        if getattr(request, "query", {}).get("section") == "studio":
            return web.Response(text=STUDIO_HTML, content_type="text/html", headers={"Cache-Control": "no-store"})
        return web.Response(text=HTML, content_type="text/html")


class _ConfiguratorData:
    def _data(self, hass):
        areas = ar.async_get(hass)
        devices = dr.async_get(hass)
        entities = er.async_get(hass)
        current = hass.data.get(DOMAIN, {})
        device_area = {device.id: device.area_id for device in devices.devices.values()}
        room_temperatures = current.get("room_temperatures", {})
        room_humidities = current.get("room_humidities", {})
        room_climates = current.get("room_climates", {})
        weather_entity = current.get("weather_entity")
        hero_orders = _default_profile_hero_orders(hass)
        hero_layouts = _default_profile_hero_layouts(hass)
        selection_model = current.get("selection_model", {})
        model_areas = dict(selection_model.get("areas", {})) if selection_model.get("version") == SELECTION_MODEL_VERSION else {}
        thermostat_card_style = selection_model.get("thermostat_card_style", "full")
        if thermostat_card_style not in ("ring", "full_vertical", "full", "compact", "hidden"):
            thermostat_card_style = "full"
        show_room_name = selection_model.get("show_room_name", True)
        if not isinstance(show_room_name, bool):
            show_room_name = True
        show_room_climate = selection_model.get("show_room_climate", True)
        if not isinstance(show_room_climate, bool):
            show_room_climate = True
        explicit_entities = set(current.get("explicit_entities", []))
        excluded_entities = set(current.get("excluded_entities", []))
        # A helper with its own area can belong to a bridge in another area.
        # Display its single approval only in the actual room.
        directly_assigned = {
            eid for cfg in model_areas.values() for eid in cfg.get("room_lights", [])
        }
        fully_selected_devices = set(current.get("devices", []))
        security_dashboard = configured_security_dashboard(selection_model)
        security_candidates = {"alarm": [], "camera": [], "contact": []}
        for entity in entities.entities.values():
            state = hass.states.get(entity.entity_id)
            for kind in security_candidates:
                if valid_security_entity(entity.entity_id, kind, entity, state):
                    security_candidates[kind].append({
                        "entity_id": entity.entity_id,
                        "name": _name(entity, state, entity.entity_id),
                    })
        for candidates in security_candidates.values():
            candidates.sort(key=lambda item: item["name"].casefold())
        weather_candidates = []
        for entity in entities.entities.values():
            if entity.disabled or not entity.entity_id.startswith("weather."):
                continue
            state = hass.states.get(entity.entity_id)
            weather_candidates.append({
                "entity_id": entity.entity_id,
                "name": _name(entity, state, entity.entity_id),
            })

        suggestions = room_suggestions(hass)
        result_areas = []
        for area in sorted(areas.areas.values(), key=lambda x: x.name.casefold()):
            area_devices = []
            timer_candidates = []
            washdata_candidates = []
            temperature_candidates = []
            humidity_candidates = []
            climate_candidates = []
            flow_candidates = []
            hero_right_candidates = []

            for entity in entities.entities.values():
                if entity.disabled:
                    continue
                entity_area = entity.area_id or (device_area.get(entity.device_id) if entity.device_id else None)
                if entity_area != area.id:
                    continue
                state = hass.states.get(entity.entity_id)
                if _is_temperature_entity(entity, state):
                    temperature_candidates.append({
                        "entity_id": entity.entity_id,
                        "name": _name(entity, state, entity.entity_id),
                    })
                if _is_humidity_entity(entity, state):
                    humidity_candidates.append({
                        "entity_id": entity.entity_id,
                        "name": _name(entity, state, entity.entity_id),
                    })
                if entity.entity_id.startswith("climate."):
                    climate_candidates.append({
                        "entity_id": entity.entity_id,
                        "name": _name(entity, state, entity.entity_id),
                    })
                domain = entity.entity_id.split(".", 1)[0]
                if domain in {"light", "switch", "cover", "scene", "script"}:
                    hero_right_candidates.append({"entity_id": entity.entity_id, "name": _name(entity, state, entity.entity_id), "domain": domain})
                if domain in {
                    "light", "switch", "cover", "media_player", "scene", "script"
                }:
                    flow_candidates.append({
                        "entity_id": entity.entity_id,
                        "name": _name(entity, state, entity.entity_id),
                        "domain": domain,
                    })

            # Timer helpers often have an area but no device. Helpers without
            # an HA area can be assigned to one CouchMate room below.
            for entity in entities.entities.values():
                if entity.disabled or not entity.entity_id.startswith("timer."):
                    continue
                entity_area = _entity_area_id(entity, devices)
                if entity_area is not None and entity_area != area.id:
                    continue
                state = hass.states.get(entity.entity_id)
                timer_candidates.append({
                    "entity_id": entity.entity_id,
                    "name": _name(entity, state, entity.entity_id),
                    "area_unassigned": entity_area is None,
                })

            for device in devices.devices.values():
                if device.area_id != area.id:
                    continue
                device_entities = []
                candidates = []
                for entity in entities.entities.values():
                    if entity.disabled or entity.device_id != device.id or entity.entity_id in directly_assigned:
                        continue
                    state = hass.states.get(entity.entity_id)
                    candidates.append((entity, state))
                    device_entities.append({
                        "entity_id": entity.entity_id,
                        "name": _name(entity, state, entity.entity_id),
                        "domain": entity.entity_id.split(".", 1)[0],
                        "selected": entity.entity_id in explicit_entities,
                        "excluded": entity.entity_id in excluded_entities,
                    })
                model_device = dict(dict(model_areas.get(area.id, {})).get("devices", {})).get(device.id, {})
                mode = model_device.get("mode") if isinstance(model_device, dict) else None
                if mode not in ("all", "entities"):
                    mode = "entities" if any(item["selected"] for item in device_entities) else ("all" if device.id in fully_selected_devices else "none")
                area_devices.append({
                    "id": device.id,
                    "name": device.name_by_user or device.name or device.id,
                    "manufacturer": device.manufacturer or "",
                    "model": device.model or "",
                    "selection_mode": mode,
                    "suggested_entity_id": suggested_entity_id(device, candidates, excluded_entities),
                    "selected_count": sum(1 for item in device_entities if item["selected"]),
                    "entities": sorted(device_entities, key=lambda x: x["name"].casefold()),
                })
            # A WashData appliance may have no HA area. Select its display
            # sensors as one group without moving the device in Home Assistant.
            for device in devices.devices.values():
                if washdata_entry_id(device) is None or device.area_id not in (None, area.id):
                    continue
                if not washdata_sensor_entity_ids(device, entities):
                    continue
                washdata_candidates.append({
                    "device_id": device.id,
                    "name": device.name_by_user or device.name or device.id,
                    "area_unassigned": device.area_id is None,
                })
            room_config = model_areas.get(area.id, {})
            room_lights = room_config.get("room_lights", [])
            for item in hero_right_candidates:
                if item["entity_id"] not in room_lights:
                    continue
                # Give approved device-less helpers the same editing controls.
                area_devices.append({
                    "id": "room-light:" + item["entity_id"], "room_light": True,
                    "name": item["name"], "manufacturer": "", "model": "",
                    "selection_mode": "entities", "selected_count": 1,
                    "entities": [{**item, "selected": True, "excluded": False}],
                })
            result_areas.append({
                "id": area.id,
                "light_suggestions": suggestions[area.id],
                "name": area.name,
                "icon": getattr(area, "icon", None),
                "selected": bool(model_areas.get(area.id)) or bool(room_temperatures.get(area.id)) or bool(room_humidities.get(area.id)) or bool(room_climates.get(area.id)),
                "temperature_entity": room_temperatures.get(area.id),
                "temperature_candidates": sorted(temperature_candidates, key=lambda x: x["name"].casefold()),
                "humidity_entity": room_humidities.get(area.id),
                "humidity_candidates": sorted(humidity_candidates, key=lambda x: x["name"].casefold()),
                "climate_entity": room_climates.get(area.id),
                "climate_candidates": sorted(climate_candidates, key=lambda x: x["name"].casefold()),
                "thermostat_card_style": (
                    dict(model_areas.get(area.id, {})).get("thermostat_card_style")
                    if dict(model_areas.get(area.id, {})).get("thermostat_card_style")
                    in ("ring", "full_vertical", "full", "compact", "hidden")
                    else None
                ),
                "hero_order": hero_orders.get(area.id, room_config.get("hero_order", [])),
                "has_profile_order": area.id in hero_orders,
                "hero_right_entities": list(dict(model_areas.get(area.id, {})).get("hero_right_entities", []))[:12],
                "hero_right_candidates": sorted(hero_right_candidates, key=lambda item: item["name"].casefold()),
                "flow_entities": list(
                    dict(model_areas.get(area.id, {})).get("flow_entities", [])
                )[:3],
                "flow_mode": normalize_flow_mode(
                    dict(model_areas.get(area.id, {})).get("flow_mode")
                ),
                "flow_candidates": sorted(
                    flow_candidates,
                    key=lambda x: x["name"].casefold(),
                ),
                "timer_entities": list(
                    dict(model_areas.get(area.id, {})).get("timer_entities", [])
                ),
                "timer_candidates": sorted(
                    timer_candidates,
                    key=lambda x: x["name"].casefold(),
                ),
                "washdata_devices": list(
                    dict(model_areas.get(area.id, {})).get("washdata_devices", [])
                ),
                "washdata_candidates": sorted(
                    washdata_candidates,
                    key=lambda x: x["name"].casefold(),
                ),
                "hero_layout": hero_layouts.get(area.id, {}),
                "devices": sorted(area_devices, key=lambda x: x["name"].casefold()),
            })
        return self.json({
            "areas": result_areas,
            "energy_dashboard": {"enabled": energy_enabled(selection_model)},
            "weather_entity": weather_entity,
            "thermostat_card_style": thermostat_card_style,
            "show_room_name": show_room_name,
            "show_room_climate": show_room_climate,
            "security_dashboard": security_dashboard,
            "security_candidates": security_candidates,
            "weather_candidates": sorted(
                weather_candidates,
                key=lambda item: item["name"].casefold(),
            ),
        })


class _ConfiguratorSave:
    async def _save(self, request, *, client=None):
        hass = request.app["hass"]
        try:
            payload = await request.json()
        except (ValueError, TypeError):
            return web.json_response({"error": "invalid_request"}, status=400)
        if client is not None:
            _, denied = await _configurator_access(request, client)
            if denied is not None:
                return denied
        if not isinstance(payload, dict):
            return web.json_response({"error": "invalid_request"}, status=400)
        lock = hass.data[DOMAIN].setdefault("configurator_save_lock", asyncio.Lock())
        async with lock:
            if client is not None:
                _, denied = await _configurator_access(request, client)
                if denied is not None:
                    return denied
            if "favorites" in payload:
                if set(payload) != {"favorites"}:
                    return web.json_response({"error": "invalid_request"}, status=400)
                return await _apply_favorites(hass, payload["favorites"])
            if not isinstance(payload.get("selection_model"), dict):
                return web.json_response({"error": "invalid_selection"}, status=400)
            return await self._save_selection(hass, payload)

    async def _save_selection(self, hass, payload):
        raw_model = dict(payload["selection_model"])
        raw_areas = raw_model.get("areas", {})
        if not isinstance(raw_areas, dict):
            return web.json_response({"error": "invalid_selection"}, status=400)

        entity_registry = er.async_get(hass)
        device_registry = dr.async_get(hass)
        area_registry = ar.async_get(hass)

        model_areas: dict[str, dict] = {}
        selected_devices: list[str] = []
        explicit_entities: list[str] = []
        temperatures: dict[str, str] = {}
        humidities: dict[str, str] = {}
        climates: dict[str, str] = {}
        hero_orders = _default_profile_hero_orders(hass)
        hero_layouts = _default_profile_hero_layouts(hass)
        original_orders = hero_orders.copy()
        assigned_timers: set[str] = set()
        assigned_washdata_devices: set[str] = set()
        security_dashboard = normalize_security_dashboard(
            raw_model.get("security_dashboard"), entity_registry, getattr(hass, "states", None)
        )

        thermostat_card_style = raw_model.get("thermostat_card_style", "full")
        if thermostat_card_style not in ("ring", "full_vertical", "full", "compact", "hidden"):
            thermostat_card_style = "full"
        show_room_name = raw_model.get("show_room_name", True)
        if not isinstance(show_room_name, bool):
            show_room_name = True
        show_room_climate = raw_model.get("show_room_climate", True)
        if not isinstance(show_room_climate, bool):
            show_room_climate = True

        weather = raw_model.get("weather")
        weather_entry = entity_registry.async_get(str(weather)) if weather else None
        weather_entity = (
            str(weather)
            if weather_entry is not None and str(weather).startswith("weather.")
            else None
        )

        for area_id, raw_area in raw_areas.items():
            area_id = str(area_id)
            if area_registry.async_get_area(area_id) is None or not isinstance(raw_area, dict):
                continue
            if (not isinstance(raw_area.get("devices", {}), dict)
                    or not isinstance(raw_area.get("hero_order", []), list)
                    or not isinstance(raw_area.get("flow_entities", []), list)):
                return web.json_response({"error": "invalid_selection"}, status=400)
            area_cfg: dict = {"devices": {}}
            previous = hass.data[DOMAIN]["selection_model"].get("areas", {}).get(area_id, {})
            if previous.get("auto_media") is False:
                area_cfg["auto_media"] = False
            if isinstance(raw_area.get("room_lights"), list):
                for eid in raw_area["room_lights"]:
                    if not isinstance(eid, str) or eid not in previous.get("room_lights", []):
                        continue
                    entry = entity_registry.async_get(eid)
                    if entry and not entry.disabled and _entity_area_id(entry, device_registry) == area_id:
                        area_cfg.setdefault("room_lights", []).append(eid)
                        explicit_entities.append(eid)

            area_cfg["flow_mode"] = normalize_flow_mode(raw_area.get("flow_mode"))

            room_thermostat_card_style = raw_area.get("thermostat_card_style")
            if room_thermostat_card_style in ("ring", "full_vertical", "full", "compact", "hidden"):
                area_cfg["thermostat_card_style"] = room_thermostat_card_style

            temperature = raw_area.get("temperature")
            if temperature and entity_registry.async_get(str(temperature)):
                temperatures[area_id] = str(temperature)
                area_cfg["temperature"] = str(temperature)

            humidity = raw_area.get("humidity")
            if humidity and entity_registry.async_get(str(humidity)):
                humidities[area_id] = str(humidity)
                area_cfg["humidity"] = str(humidity)

            climate = raw_area.get("climate")
            climate_entry = entity_registry.async_get(str(climate)) if climate else None
            if (
                climate_entry is not None
                and str(climate).startswith("climate.")
                and _entity_area_id(climate_entry, device_registry) == area_id
            ):
                climates[area_id] = str(climate)
                area_cfg["climate"] = str(climate)

            for device_id, raw_device in raw_area.get("devices", {}).items():
                device_id = str(device_id)
                device = device_registry.async_get(device_id)
                if device is None or not isinstance(raw_device, dict):
                    continue
                mode = raw_device.get("mode")
                if mode == "all":
                    selected_devices.append(device_id)
                    area_cfg["devices"][device_id] = {"mode": "all", "entities": []}
                    continue
                if mode != "entities":
                    continue
                if not isinstance(raw_device.get("entities", []), list):
                    return web.json_response({"error": "invalid_selection"}, status=400)
                valid_entities: list[str] = []
                for entity_id in raw_device.get("entities", []):
                    entity_id = str(entity_id)
                    entry = entity_registry.async_get(entity_id)
                    if entry is None or entry.device_id != device_id:
                        continue
                    valid_entities.append(entity_id)
                valid_entities = list(dict.fromkeys(valid_entities))
                if valid_entities:
                    explicit_entities.extend(valid_entities)
                    area_cfg["devices"][device_id] = {"mode": "entities", "entities": valid_entities}

            valid_hero_order: list[str] = []
            for entity_id in raw_area.get("hero_order", []):
                entity_id = str(entity_id)
                entry = entity_registry.async_get(entity_id)
                if entry is None or not entity_id.startswith(("light.", "switch.")):
                    continue
                if _entity_area_id(entry, device_registry) != area_id:
                    continue
                valid_hero_order.append(entity_id)
            valid_hero_order = list(dict.fromkeys(valid_hero_order))
            if valid_hero_order:
                hero_orders[area_id] = valid_hero_order
                area_cfg["hero_order"] = valid_hero_order
            else:
                hero_orders.pop(area_id, None)

            # Explicit, room-local right-column content. It is independent of
            # automatic media/camera placement and of the middle device order.
            raw_right = raw_area.get("hero_right_entities", [])
            valid_right: list[str] = []
            if isinstance(raw_right, list):
                for entity_id in raw_right:
                    if not isinstance(entity_id, str) or entity_id in valid_right:
                        continue
                    entry = entity_registry.async_get(entity_id)
                    if entry is None or entry.disabled or not entity_id.startswith(("light.", "switch.", "cover.", "scene.", "script.")):
                        continue
                    if _entity_area_id(entry, device_registry) != area_id:
                        continue
                    valid_right.append(entity_id)
                    if len(valid_right) == 12:
                        break
            if valid_right:
                area_cfg["hero_right_entities"] = valid_right
                explicit_entities.extend(valid_right)
                valid_hero_order = [entity_id for entity_id in valid_hero_order if entity_id not in valid_right]
                if valid_hero_order:
                    area_cfg["hero_order"] = valid_hero_order
                    hero_orders[area_id] = valid_hero_order
                else:
                    area_cfg.pop("hero_order", None)
                    hero_orders.pop(area_id, None)

            valid_flow_entities: list[str] = []
            for entity_id in raw_area.get("flow_entities", [])[:3]:
                entity_id = str(entity_id)
                entry = entity_registry.async_get(entity_id)
                if entry is None or entry.disabled:
                    continue
                if not entity_id.startswith((
                    "light.", "switch.", "cover.", "media_player.",
                    "scene.", "script."
                )):
                    continue
                if _entity_area_id(entry, device_registry) != area_id:
                    continue
                valid_flow_entities.append(entity_id)
            valid_flow_entities = list(dict.fromkeys(valid_flow_entities))[:3]
            if valid_flow_entities:
                area_cfg["flow_entities"] = valid_flow_entities
                explicit_entities.extend(valid_flow_entities)

            valid_timers: list[str] = []
            raw_timers = raw_area.get("timer_entities", [])
            if isinstance(raw_timers, list):
                for timer_id in raw_timers:
                    if not isinstance(timer_id, str) or not timer_id.startswith("timer."):
                        continue
                    timer_entry = entity_registry.async_get(timer_id)
                    if timer_entry is None or timer_entry.disabled or timer_id in assigned_timers:
                        continue
                    timer_area = _entity_area_id(timer_entry, device_registry)
                    if timer_area is not None and timer_area != area_id:
                        continue
                    valid_timers.append(timer_id)
                    assigned_timers.add(timer_id)
            if valid_timers:
                area_cfg["timer_entities"] = valid_timers
                explicit_entities.extend(valid_timers)

            valid_washdata_devices: list[str] = []
            raw_washdata_devices = raw_area.get("washdata_devices", [])
            if isinstance(raw_washdata_devices, list):
                for raw_device_id in raw_washdata_devices:
                    if not isinstance(raw_device_id, str) or raw_device_id in assigned_washdata_devices:
                        continue
                    device = device_registry.async_get(raw_device_id)
                    if (
                        device is None
                        or device.area_id not in (None, area_id)
                        or washdata_entry_id(device) is None
                    ):
                        continue
                    sensors = washdata_sensor_entity_ids(device, entity_registry)
                    if not sensors:
                        continue
                    valid_washdata_devices.append(raw_device_id)
                    assigned_washdata_devices.add(raw_device_id)
                    explicit_entities.extend(sensors.values())
            if valid_washdata_devices:
                area_cfg["washdata_devices"] = valid_washdata_devices

            raw_hero_layout = raw_area.get("hero_layout", {})
            if isinstance(raw_hero_layout, dict):
                allowed_layout_styles = {
                    "thermostat_card_style": {
                        "ring", "full_vertical", "full", "compact", "hidden"
                    },
                    "device_card_style": {"bubble", "tile", "toggle", "icon"},
                    "camera_card_style": {"large", "compact"},
                    "media_card_style": {"transport", "compact"},
                }
                hero_layout = {
                    key: value
                    for key, allowed in allowed_layout_styles.items()
                    if isinstance((value := raw_hero_layout.get(key)), str)
                    and value in allowed
                }
                if hero_layout:
                    hero_layouts[area_id] = hero_layout

            # Editing an unrelated setting must not turn a deliberately
            # empty (or short) profile order into an alphabetic selection.
            if raw_area.get("preserve_profile_order") is True and area_id in original_orders:
                hero_orders[area_id] = original_orders[area_id]
                if "hero_order" in previous:
                    area_cfg["hero_order"] = list(previous["hero_order"])
                else:
                    area_cfg.pop("hero_order", None)

            if area_cfg.get("temperature") or area_cfg.get("humidity") or area_cfg.get("climate") or area_cfg.get("thermostat_card_style") or area_cfg.get("hero_order") or area_cfg.get("flow_entities") or area_cfg.get("hero_right_entities") or area_cfg.get("timer_entities") or area_cfg.get("washdata_devices") or area_cfg.get("room_lights") or area_cfg["flow_mode"] != "automatic" or area_cfg["devices"]:
                model_areas[area_id] = area_cfg

        selected_devices = list(dict.fromkeys(selected_devices))
        explicit_entities = list(dict.fromkeys(explicit_entities))
        selection_model = {
            "version": SELECTION_MODEL_VERSION,
            "energy_dashboard": {
                "enabled": raw_model.get("energy_dashboard", {}).get("enabled") is True
                if isinstance(raw_model.get("energy_dashboard"), dict) else False,
            },
            "weather": weather_entity,
            "thermostat_card_style": thermostat_card_style,
            "show_room_name": show_room_name,
            "show_room_climate": show_room_climate,
            "areas": model_areas,
            "security_dashboard": security_dashboard,
        }

        # Version 2 is authoritative: no broad area selection is stored. A
        # device is expanded only when its explicit mode is "all"; otherwise
        # only the exact checked entity ids are exposed.
        data = {
            CONF_AREAS: [],
            CONF_DEVICES: selected_devices,
            CONF_ENTITIES: explicit_entities,
            CONF_EXCLUDED_ENTITIES: [],
            CONF_ROOM_TEMPERATURES: temperatures,
            CONF_ROOM_HUMIDITIES: humidities,
            CONF_ROOM_CLIMATES: climates,
            CONF_WEATHER_ENTITY: weather_entity,
            CONF_SELECTION_MODEL: selection_model,
        }
        await async_save_entities(hass, data)
        await _save_default_profile_hero_configuration(
            hass,
            hero_orders,
            hero_layouts,
        )
        resolved = _apply_selection(hass, data)
        return self.json({
            "success": True,
            "resolved_count": len(resolved),
            "temperature_count": len(temperatures),
            "humidity_count": len(humidities),
            "climate_count": len(climates),
            "hero_order_count": len(hero_orders),
            "weather_configured": weather_entity is not None,
            "area_count": len(model_areas),
            "device_count": len(selected_devices),
            "entity_count": len(explicit_entities),
        })


class CouchMateConfiguratorDataView(_ConfiguratorData, HomeAssistantView):
    url = "/api/couchmate/configurator/data"
    name = "api:couchmate:configurator:data"
    requires_auth = True

    async def get(self, request):
        denied = _admin_required(request)
        if denied is not None:
            return denied
        return self._data(request.app["hass"])


class CouchMateConfiguratorSaveView(_ConfiguratorSave, HomeAssistantView):
    url = "/api/couchmate/configurator/save"
    name = "api:couchmate:configurator:save"
    requires_auth = True

    async def post(self, request):
        denied = _admin_required(request)
        if denied is not None:
            return denied
        return await self._save(request)


class V2ClientConfiguratorPageView(HomeAssistantView):
    url = "/api/couchmate/v2/client/configurator/page"
    name = "api:couchmate:v2:client:configurator:page"
    requires_auth = False

    async def get(self, request):
        _, denied = await _configurator_access(request)
        if denied is not None:
            return client_api._no_store(denied)
        return client_api._no_store(self.json({"html": companion_html()}))


class V2ClientConfiguratorDataView(_ConfiguratorData, HomeAssistantView):
    url = "/api/couchmate/v2/client/configurator/data"
    name = "api:couchmate:v2:client:configurator:data"
    requires_auth = False

    async def get(self, request):
        _, denied = await _configurator_access(request)
        if denied is not None:
            return client_api._no_store(denied)
        return client_api._no_store(self._data(request.app["hass"]))


class V2ClientConfiguratorSaveView(_ConfiguratorSave, HomeAssistantView):
    url = "/api/couchmate/v2/client/configurator/save"
    name = "api:couchmate:v2:client:configurator:save"
    requires_auth = False

    async def post(self, request):
        client, denied = await _configurator_access(request)
        if denied is not None:
            return client_api._no_store(denied)
        return client_api._no_store(await self._save(request, client=client))


async def async_setup_configurator(hass):
    hass.http.register_view(CouchMateConfiguratorView())
    hass.http.register_view(CouchMateConfiguratorDataView())
    hass.http.register_view(CouchMateConfiguratorSaveView())
    hass.http.register_view(V2ClientConfiguratorPageView())
    hass.http.register_view(V2ClientConfiguratorDataView())
    hass.http.register_view(V2ClientConfiguratorSaveView())


HTML = r'''<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CouchMate Core Dev Preview – Geräte &amp; Funktionen</title><style>
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:20px}.tile{border:1px solid var(--line);border-radius:26px;background:var(--card);padding:26px;cursor:pointer;text-align:left;color:inherit;min-height:190px;transition:.16s ease}.tile:hover{border-color:#607078;background:var(--card2);transform:translateY(-1px)}.tile.active{outline:3px solid var(--accent);background:#17312e}.tile.partial{outline:2px solid var(--accent);background:#172523}.tile .state{display:inline-block;margin-top:12px;padding:6px 10px;border-radius:999px;background:#111719;color:var(--muted);font-size:14px}.tile.active .state,.tile.partial .state{color:var(--accent)}.icon{width:48px;height:48px;color:var(--accent);margin-bottom:26px}.icon svg{width:100%;height:100%;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}.choice-grid,.entities{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:16px}.choice,.entity{display:flex;gap:16px;align-items:center;border:1px solid var(--line);border-radius:20px;padding:21px 22px;background:var(--card);min-height:104px;cursor:pointer;overflow:hidden}.choice:hover,.entity:hover{background:var(--card2)}.choice input,.entity input{width:22px;height:22px;accent-color:var(--accent);flex:0 0 auto}.choice b,.entity b{font-size:19px}.choice .sub,.entity .sub{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:block;max-width:100%}.config-panel{border:1px solid var(--line);border-radius:26px;padding:24px;background:#141a1d;margin:0 0 32px}.config-panel h3{margin:0 0 6px;font-size:21px}.config-panel p{margin:0 0 20px}.card-select{width:100%;margin-top:8px;border:1px solid var(--line);border-radius:12px;background:var(--card2);color:#fff;padding:12px;font:inherit}.order-list{display:grid;gap:10px}.order-row{display:flex;align-items:center;gap:14px;border:1px solid var(--line);border-radius:18px;background:var(--card);padding:14px 16px}.order-row .copy{min-width:0;flex:1}.order-row b,.order-row .sub{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.order-actions{display:flex;gap:8px}.order-actions button{width:42px;height:42px;border:1px solid var(--line);border-radius:12px;background:var(--card2);color:#fff;font-size:20px;cursor:pointer}.order-actions button:disabled{opacity:.3;cursor:default}.hidden{display:none!important}.crumb{color:var(--muted);margin:10px 0 28px;font-size:19px}.back{background:none;border:0;color:var(--accent);font-size:18px;cursor:pointer;padding:0}.toast{position:fixed;right:28px;bottom:28px;max-width:520px;border:1px solid var(--line);border-radius:20px;padding:18px 22px;background:#20282c;box-shadow:0 18px 50px rgba(0,0,0,.35);z-index:20}.toast.ok{border-color:var(--ok)}.toast.error{border-color:var(--danger)}.toast strong{display:block;font-size:18px;margin-bottom:5px}@media(max-width:700px){.grid,.choice-grid{grid-template-columns:1fr}.toast{left:18px;right:18px;bottom:18px}}
</style>
<style>
#thermostatStyleGrid,#roomThermostatStyleGrid{grid-template-columns:repeat(2,minmax(0,1fr))}.thermostat-choice{display:grid;grid-template-columns:24px minmax(0,1fr);align-items:start;min-height:0;padding:20px}.thermostat-choice:has(input:checked){border-color:var(--accent);box-shadow:0 0 0 2px rgba(var(--accent-rgb),.22);background:#172523}.thermostat-choice>input{margin-top:3px}.thermostat-choice .choice-copy{display:block;min-width:0}.thermostat-choice .choice-copy>.sub{white-space:normal;margin-top:4px}.thermostat-preview{margin-top:16px;border:1px solid #526067;border-radius:20px;background:linear-gradient(145deg,#252c30,#181d20);padding:16px;color:#f8fbfb;box-shadow:0 12px 28px rgba(0,0,0,.22);cursor:pointer}.thermo-head{display:flex;align-items:center;gap:9px;font-size:14px;font-weight:750}.thermo-head .power{margin-left:auto;color:var(--accent);font-size:19px}.thermo-icon{width:21px;height:21px;color:var(--accent);flex:0 0 auto}.thermo-icon svg{width:100%;height:100%;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}.thermo-body{display:grid;gap:12px;margin-top:16px}.thermo-reading{border-radius:15px;background:rgba(255,255,255,.045);padding:12px}.thermo-label{display:block;color:var(--muted);font-size:10px;font-weight:750;letter-spacing:.09em}.thermo-number{display:block;margin-top:3px;font-size:28px;font-weight:780;letter-spacing:-.04em}.thermo-target{display:flex;align-items:center;justify-content:space-between;gap:8px}.thermo-step{display:grid;place-items:center;width:27px;height:27px;border-radius:9px;background:#313b40;color:var(--accent);font-size:18px;font-weight:650}.thermo-metrics{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.thermo-chip{display:inline-flex;align-items:center;gap:5px;padding:6px 9px;border-radius:999px;background:#101618;color:#cdd5d8;font-size:11px}.thermo-chip.accent{background:rgba(var(--accent-rgb),.14);color:var(--accent)}.thermo-chip svg{width:13px;height:13px;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}.thermo-modes{display:flex;gap:7px;margin-top:10px}.thermo-mode{padding:6px 9px;border-radius:9px;background:#313b40;color:#cdd5d8;font-size:10px}.thermo-mode.active{background:var(--accent);color:#071310;font-weight:750}.preview-full_vertical{max-width:300px;min-height:228px}.preview-full_vertical .thermo-body{grid-template-columns:1fr 1fr}.preview-full_vertical .thermo-metrics{grid-column:1/-1}.preview-full{min-height:148px}.preview-full .thermo-body{grid-template-columns:.8fr 1fr 1.15fr;align-items:stretch}.preview-full .thermo-modes{grid-column:1/-1}.preview-compact{display:grid;grid-template-columns:minmax(0,1fr) auto;grid-template-areas:"head chip" "value target";align-items:center;gap:10px 12px;min-height:92px}.preview-compact .thermo-head{grid-area:head;min-width:0}.preview-compact .compact-value{grid-area:value;font-size:24px;font-weight:780;white-space:nowrap}.preview-compact .compact-target{grid-area:target;display:flex;align-items:center;gap:6px}.preview-compact>.thermo-chip{grid-area:chip;justify-self:end}.preview-hidden{display:grid;gap:10px;background:transparent;border-style:dashed;box-shadow:none}.preview-hidden .hidden-card{display:flex;align-items:center;gap:9px;color:var(--muted);font-size:13px}.preview-hidden .room-control{border:1px solid #526067;border-radius:13px;background:#20272a;padding:11px 13px;text-align:center;color:#f4f7f7;font-size:12px;font-weight:750}.preview-inherit{display:flex;align-items:center;gap:12px;min-height:78px;border-style:dashed;background:rgba(255,255,255,.025);box-shadow:none}.preview-inherit .inherit-symbol{display:grid;place-items:center;width:34px;height:34px;border-radius:11px;background:rgba(var(--accent-rgb),.12);color:var(--accent);font-size:20px}.preview-inherit .inherit-copy{font-size:12px;color:var(--muted)}.preview-inherit .inherit-copy strong{display:block;color:#fff;font-size:14px;margin-bottom:2px}@media(max-width:900px){#thermostatStyleGrid,#roomThermostatStyleGrid{grid-template-columns:1fr}}@media(max-width:700px){.thermostat-choice{grid-template-columns:22px minmax(0,1fr);padding:17px}.preview-full .thermo-body{grid-template-columns:1fr 1fr}.preview-full .thermo-metrics,.preview-full .thermo-modes{grid-column:1/-1}.preview-full_vertical{max-width:none}}
.preview-full_vertical{min-height:300px}.preview-full_vertical .thermo-body{grid-template-columns:1fr}.preview-full_vertical .thermo-metrics{grid-column:auto}
.preview-ring{display:grid;justify-items:center;gap:12px;min-height:284px}.preview-ring .thermo-head{width:100%}.thermo-ring-dial{position:relative;display:grid;place-items:center;width:166px;height:166px;border-radius:50%;background:conic-gradient(var(--accent) 0 72%,#354147 72% 100%);box-shadow:0 0 30px rgba(var(--accent-rgb),.12)}.thermo-ring-dial::after{content:"";position:absolute;inset:11px;border-radius:50%;background:#1a2023;box-shadow:inset 0 0 0 1px rgba(255,255,255,.06)}.thermo-ring-copy{position:relative;z-index:1;text-align:center}.thermo-ring-copy .thermo-label{margin-bottom:2px}.thermo-ring-target{font-size:34px;font-weight:780;letter-spacing:-.04em}.thermo-ring-current{display:block;margin-top:3px;color:var(--muted);font-size:11px}.thermo-ring-controls{display:flex;align-items:center;justify-content:center;gap:20px}.thermo-ring-controls .thermo-step{width:34px;height:34px;border-radius:50%}
.preview-ring{width:340px;max-width:100%}
.choice{align-items:flex-start}.choice>span{min-width:0}.choice .sub{white-space:normal;overflow:visible;text-overflow:clip}.entity{align-items:center}.entity .sub{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#entityGrid .entity>span{min-width:0;overflow-wrap:anywhere}
.device-suggestion{grid-column:1/-1;display:flex;align-items:center;gap:12px;padding:14px 20px;border:1px solid var(--accent);border-radius:20px;background:#142b29}
.device-suggestion .entity{flex:1;min-width:0;background:transparent;border:0;padding:4px 0;min-height:0}
.device-suggestion .entity .sub{white-space:normal}
.device-suggestion .suggestion-label{display:block;color:var(--accent);font-size:14px;font-weight:700;margin-bottom:4px}
.device-suggestion .button{min-height:44px;font-size:15px}
@media(max-width:760px){.device-suggestion{align-items:stretch;flex-direction:column;padding:16px}}
</style><style>
.flow-entry,.flow-content-heading{display:flex;align-items:center;justify-content:space-between;gap:20px}.flow-content-heading h2{margin:0}.flow-content-heading{margin-bottom:12px}.flow-entry .button{flex-shrink:0}.button.secondary{background:var(--card2);color:#fff;border:1px solid var(--line)}.flow-room-label{display:block;font-size:19px;font-weight:700}.flow-mode-grid{grid-template-columns:repeat(3,minmax(0,1fr))}.flow-mode-grid .choice:has(input:checked){outline:2px solid var(--accent);background:#172523}.flow-preview{margin-top:24px;padding:20px;border:1px dashed var(--line);border-radius:18px;text-align:center}.flow-preview-hero{padding:20px;border-radius:12px;background:var(--card2);color:var(--muted);font-size:14px}.flow-preview-deck{display:flex;gap:8px;margin-top:10px;padding:8px;border:1px solid var(--line);border-radius:16px}.flow-preview-item{flex:1;min-width:0;padding:12px 8px;border-radius:10px;background:var(--card2);overflow-wrap:anywhere;font-size:14px}.flow-preview .sub{margin-top:12px;font-size:14px}.flow-candidates-heading{margin:26px 0 14px!important}.entity>span{min-width:0}.flow-remove{width:auto!important;padding:0 12px;font-size:14px!important}.flow-unavailable{color:var(--warning)}
@media(max-width:900px){.flow-mode-grid{grid-template-columns:1fr}}@media(max-width:760px){.flow-entry{align-items:stretch;flex-direction:column}.entities{grid-template-columns:minmax(0,1fr)}.flow-preview-deck{flex-direction:column}.flow-selected-row{flex-wrap:wrap}.flow-selected-row .order-actions{width:100%;justify-content:flex-end}}
</style><style>
.config-tabs{position:sticky;top:var(--config-tabs-top,120px);z-index:4;display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px;padding:8px;margin:14px 0 22px;border:1px solid var(--line);border-radius:18px;background:#101719;box-shadow:0 10px 25px rgba(0,0,0,.22)}
.config-tabs button{min-height:50px;border:0;border-radius:12px;background:transparent;color:var(--muted);font:inherit;font-weight:750;cursor:pointer;padding:10px 14px}.config-tabs button:hover{background:var(--surface2);color:#fff}.config-tabs button[aria-selected="true"]{background:#193b37;color:#b6fff1;box-shadow:inset 0 0 0 1px var(--accent)}.config-tabs button:focus-visible,.config-details summary:focus-visible,.room-picker input:focus-visible,.room-picker select:focus-visible,.list-toolbar input:focus-visible,.list-toolbar select:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.config-details{border:1px solid var(--line);border-radius:22px;background:#141a1d;margin:0 0 20px;overflow:hidden}.config-details>summary{cursor:pointer;padding:20px 24px;font-size:20px;font-weight:750;list-style:none}.config-details>summary::-webkit-details-marker{display:none}.config-details>summary::after{content:'⌄';float:right;color:var(--accent)}.config-details[open]>summary::after{content:'⌃'}.config-details>div{padding:0 20px 4px}.config-details .config-panel{margin-bottom:18px}
.room-picker label,.list-toolbar label{display:block;font-size:16px;font-weight:700}.room-picker select,.list-toolbar input,.list-toolbar select,.room-search{width:100%;margin-top:8px;border:1px solid var(--line);border-radius:12px;background:var(--card2);color:#fff;padding:12px;font:inherit}.list-toolbar{display:grid;grid-template-columns:minmax(0,1fr) 220px;gap:14px;margin:0 0 12px}.list-count{margin:0 0 18px}.room-search{margin:0 0 12px}.tab-empty{padding:28px;border:1px dashed var(--line);border-radius:18px;color:var(--muted)}
@media(max-width:760px){.config-tabs{top:0;grid-template-columns:repeat(2,minmax(0,1fr));margin-top:8px}.config-tabs button{padding:9px 7px;font-size:14px}.config-tabs [data-config-tab="energy"]{grid-column:1/-1}.list-toolbar{grid-template-columns:1fr}.choice-grid,.entities{grid-template-columns:minmax(0,1fr)}.config-panel{padding:18px}.config-details>summary{padding:17px 18px}.config-details>div{padding:0 12px 2px}}
.favorite-launch,.favorite-actions,.favorite-toolbar,.favorite-title{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap}
.favorite-launch{margin:0 0 20px}
.favorite-launch h2{margin:0}
.favorite-launch button,.favorite-secondary{display:inline-flex;align-items:center;justify-content:center;gap:9px;min-height:44px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:10px 15px;font:inherit;color:var(--accent);font-weight:650;cursor:pointer}
.favorite-launch button:hover,.favorite-secondary:hover{background:#193b37}
.favorite-launch button:disabled,.favorite-secondary:disabled{opacity:.5;cursor:default}
.favorite-launch svg,.favorite-title svg{height:24px;width:24px;flex:none;stroke:currentColor;fill:none;stroke-width:1.75;stroke-linecap:round;stroke-linejoin:round}
#favoriteDialog{width:min(760px,95vw);padding:0;max-height:92dvh;background:var(--bg);color:inherit;border:1px solid var(--line);border-radius:24px;box-shadow:0 28px 90px #0009}
#favoriteDialog::backdrop{background:#000b;backdrop-filter:blur(4px)}
#favoriteDialog[open]{display:flex;flex-direction:column}
#favoriteDialog h2{font-size:25px;margin:0}
#favoriteDialog header,.favorite-actions{padding:20px 24px}
#favoriteDialog header{border-bottom:1px solid var(--line)}
#favoriteDialog .sub{font-size:15px;margin:6px 0 0}
#favoriteBody{padding:18px 24px;overflow:auto;overscroll-behavior:contain}
.favorite-title{justify-content:flex-start;flex-wrap:nowrap}
.favorite-title svg{color:var(--accent)}
.favorite-toolbar{margin-bottom:14px}
.favorite-toolbar label,.favorite-group label{display:flex;align-items:center;gap:12px;cursor:pointer;min-height:44px}
#favoriteDialog input{flex:none;width:20px;height:20px;margin:0;accent-color:var(--accent)}
.favorite-group{background:var(--card);border:1px solid var(--line);border-radius:16px;margin-bottom:14px;overflow:hidden}
.favorite-group>label{padding:12px 16px;font-weight:700;font-size:18px;background:var(--card2)}
.favorite-group>label small{margin-left:auto;color:var(--accent);white-space:nowrap;font-size:14px}
.favorite-item{padding:12px 16px;border-top:1px solid var(--line);display:flex;align-items:center;gap:10px}
.favorite-item label{min-width:0;flex:1}
.favorite-item label span,.favorite-group b{overflow-wrap:anywhere;min-width:0}
.favorite-item small{display:block;color:var(--muted);margin-top:4px;font-size:14px}
.favorite-item .order-actions button{height:40px;width:40px}
.favorite-item input:disabled+span{opacity:.62}
.favorite-actions{border-top:1px solid var(--line)}
#favoriteDialog details{color:var(--muted);font-size:15px;margin:12px 0;overflow-wrap:anywhere}
#favoriteDialog summary{cursor:pointer;line-height:1.5}
#favoriteAlert{color:var(--danger);width:100%;margin:0}
#favoriteAlert:empty{display:none}
#favoriteDialog :focus-visible,.favorite-launch button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
@media(max-width:600px){
  #favoriteDialog header,.favorite-actions,#favoriteBody{padding:14px}
  #favoriteDialog h2{font-size:21px}
  .favorite-item,.favorite-group>label{padding:10px}
  .favorite-item .order-actions{gap:4px}
  .favorite-item .order-actions button{width:36px}
  .favorite-launch button{width:100%}
  .favorite-actions{gap:8px}
  .favorite-actions button{flex:1;padding:11px 8px;font-size:15px;min-height:44px}
}
</style><!--CORE_PAGE_STYLES--></head><body><main class="wrap">
<!--CORE_PAGE_HEADER-->
<nav id="configTabs" class="config-tabs" role="tablist" aria-label="Geräte und Funktionen">
<button type="button" role="tab" data-config-tab="rooms" id="tabRoomsButton" aria-controls="areas" aria-selected="true">Räume</button>
<button type="button" role="tab" data-config-tab="climate" id="tabClimateButton" aria-controls="climateTab" aria-selected="false">Klima</button>
<button type="button" role="tab" data-config-tab="security" id="tabSecurityButton" aria-controls="securityTab" aria-selected="false">Sicherheit &amp; Kameras</button>
<button type="button" role="tab" data-config-tab="devices" id="tabDevicesButton" aria-controls="devices" aria-selected="false">Geräte</button>
<button type="button" role="tab" data-config-tab="energy" id="tabEnergyButton" aria-controls="energyTab" aria-selected="false">Energie</button>
</nav>
<section id="climateTab" class="section hidden" role="tabpanel" aria-labelledby="tabClimateButton">
<div class="config-panel room-picker"><label for="climateRoomSelect">Raum auswählen</label><select id="climateRoomSelect"></select></div>
<div id="climateRoomContent"></div>
<details id="climateGlobalDetails" class="config-details"><summary>Globale Vorgaben für Klima und Wetter</summary><div id="climateGlobalContent"></div></details>
</section>
<section id="securityTab" class="section hidden" role="tabpanel" aria-labelledby="tabSecurityButton"></section>
<section id="energyTab" class="section hidden" role="tabpanel" aria-labelledby="tabEnergyButton"></section>
<section id="areas" class="section"><div id="energyDashboardPanel" class="config-panel"><h3>Energie-Dashboard</h3><p class="sub">Optionales Dashboard mit heutigen Stromsummen und Tagesverlauf aus der bestehenden Home-Assistant-Energy-Konfiguration. Dazu müssen Energiequellen und Recorder-Statistiken in Home Assistant eingerichtet sein.</p><label class="choice"><input id="energyDashboardEnabled" type="checkbox"><span><b>Energie-Dashboard anzeigen</b><span class="sub">Verwendet Netzbezug, Einspeisung, Solar- und Batteriespeicherwerte aus Home Assistant Energy. Es werden keine Steuerbefehle gesendet.</span></span></label></div><div id="securityDashboardPanel" class="config-panel"><h3>Sicherheits-Dashboard</h3><p class="sub">Optionales Dashboard für Alarmanlagen, Kamerabilder und Tür-/Fensterkontakte. Die Ansicht zeigt nur die hier gewählten Quellen. Eine PIN wird nie gespeichert.</p><label class="choice"><input id="securityDashboardEnabled" type="checkbox"><span><b>Sicherheits-Dashboard anzeigen</b><span class="sub">Scharf-/Unscharfschalten ist nur für ausdrücklich gewählte Alarmanlagen möglich.</span></span></label><h4>Alarmanlagen</h4><div id="securityAlarmGrid" class="entities"></div><h4>Kameras und Bilder</h4><div id="securityCameraGrid" class="entities"></div><h4>Tür- und Fensterkontakte</h4><div id="securityContactGrid" class="entities"></div></div><div id="weatherPanel" class="config-panel"><h3>Wettervorhersage</h3><p class="sub">Wähle optional eine globale Wetter-Entität für Uhrzeit und Forecast auf allen Apple TVs.</p><div id="weatherGrid" class="choice-grid"></div></div><div id="thermostatStylePanel" class="config-panel"><h3>Hero-Darstellung</h3><p class="sub">Der Thermostat-Standard gilt für alle Räume und kann im Raum gezielt überschrieben werden.</p><div id="thermostatStyleGrid" class="choice-grid"></div><div class="choice-grid" style="margin-top:16px"><label class="choice"><input id="showRoomName" type="checkbox"><span><b>Raumname anzeigen</b><span class="sub">Blendet nur den Raumnamen oberhalb des Hero ein oder aus.</span></span></label><label class="choice"><input id="showRoomClimate" type="checkbox"><span><b>Raumklima anzeigen</b><span class="sub">Blendet Temperatur und Humidity-Icon unabhängig vom Raumnamen ein oder aus.</span></span></label></div></div><div class="favorite-launch">
  <h2>Räume</h2>
  <button type="button" id="suggestFavorites" aria-haspopup="dialog" disabled>Favoriten automatisch vorschlagen</button>
</div>
<dialog id="favoriteDialog" aria-labelledby="favoriteHeading" aria-describedby="favoriteHelp">
  <header>
    <div class="favorite-title"><h2 id="favoriteHeading">Lichtfavoriten für Apple TV</h2></div>
    <p id="favoriteHelp" class="sub">Wähle bis zu drei Lichter pro neuem Raum. Mit „Übernehmen“ gibst du die markierten Funktionen für gekoppelte Geräte frei. Eingerichtete Räume bleiben unverändert.</p>
  </header>
  <div id="favoriteBody">
    <div class="favorite-toolbar">
      <label><input id="toggleFavorites" type="checkbox">Alle Räume auswählen</label>
      <span id="favoriteTotal" aria-live="polite" class="sub"></span>
    </div>
    <div id="favoriteGroups"></div>
    <div id="favoriteSkipped"></div>
  </div>
  <footer class="favorite-actions">
    <p id="favoriteAlert" role="alert"></p>
    <button id="cancelFavorites" class="favorite-secondary" type="button" autofocus>Abbrechen</button>
    <button id="applyFavorites" class="primary" type="button">Übernehmen</button>
  </footer>
</dialog>
<div id="areaGrid" class="grid"></div></section>
<section id="devices" class="section hidden" role="tabpanel" aria-labelledby="tabDevicesButton"><button class="back" id="backAreas">← Räume</button><div class="crumb" id="areaName"></div>
<div class="config-panel room-picker"><label for="deviceRoomSelect">Raum auswählen</label><select id="deviceRoomSelect"></select></div>
<div id="deviceListSection"><div class="list-toolbar"><label for="deviceSearch">Gerät suchen<input id="deviceSearch" type="search" placeholder="Name, Typ oder Hersteller" autocomplete="off"></label><label for="deviceSort">Sortieren nach<select id="deviceSort"><option value="name">Name A–Z</option><option value="type">Typ, dann Name</option></select></label></div><p id="deviceCount" class="sub list-count" aria-live="polite"></p></div>
<details id="deviceHelpersDetails" class="config-details"><summary>Timer und WashData</summary><div id="deviceHelpersContent"></div></details>
<details id="deviceHeroDetails" class="config-details"><summary>Hero, Flow und Karten</summary><div id="deviceHeroContent"></div></details>
<div class="config-panel flow-entry"><div><h3>Flow-Leiste</h3><div class="sub">Inhalte unter der Hero Card für diesen Raum festlegen.</div></div><button id="openRoomFlow" class="button secondary" type="button">Flow konfigurieren</button></div>
<div id="climatePanel" class="config-panel"><h3>Thermostat</h3><p class="sub">Dieses Thermostat wird direkt im Hero bedienbar. Ohne Auswahl verwendet CouchMate automatisch das einzige freigegebene Thermostat.</p><div id="climateGrid" class="choice-grid"></div></div>
<div id="roomThermostatStylePanel" class="config-panel"><h3>Darstellung im Hero</h3><p class="sub">Optional kann dieser Raum vom globalen Thermostat-Layout abweichen.</p><div id="roomThermostatStyleGrid" class="choice-grid"></div></div>
<div id="heroCardStylePanel" class="config-panel"><h3>Kartenarten im Hero</h3><p class="sub">Links sind 340 pt reserviert, rechts 410 pt. Geräte verwenden maximal zwei Spalten mit je 190 pt. Diese Auswahl wird auch von der Companion gespiegelt.</p><div class="choice-grid"><label class="choice"><span><b>Geräte · 190 pt je Karte</b><select id="deviceCardStyle" class="card-select"><option value="bubble">Bubble</option><option value="tile">Kachel</option><option value="toggle">Schalter</option><option value="icon">Nur Icon</option></select></span></label><label class="choice"><span><b>Kamera · 410 pt</b><select id="cameraCardStyle" class="card-select"><option value="large">Große Vorschau</option><option value="compact">Kompakt</option></select></span></label><label class="choice"><span><b>Media · 410 pt</b><select id="mediaCardStyle" class="card-select"><option value="transport">Mit Steuerung</option><option value="compact">Kompakt</option></select></span></label></div></div>
<div id="temperaturePanel" class="config-panel"><h3>Raumtemperatur</h3><p class="sub">Eine explizite Quelle überschreibt den Istwert des Thermostats.</p><div id="temperatureGrid" class="choice-grid"></div></div>
<div id="humidityPanel" class="config-panel"><h3>Luftfeuchtigkeit</h3><p class="sub">Eine explizite Quelle überschreibt die Luftfeuchte des Thermostats.</p><div id="humidityGrid" class="choice-grid"></div></div>
<div id="timerPanel" class="config-panel"><h3>Timer</h3><p class="sub">Wähle Home-Assistant-Timer für diesen Raum. Timer ohne Home-Assistant-Bereich kannst du hier genau einem Raum zuordnen.</p><div id="timerGrid" class="entities"></div><p id="timerEmpty" class="sub hidden">Keine Timer-Helfer vorhanden. Erstelle einen Timer unter Einstellungen → Geräte &amp; Dienste → Helfer.</p></div>
<div id="washdataPanel" class="config-panel"><h3>WashData-Geräte</h3><p class="sub">Wähle Waschmaschine, Trockner oder Spülmaschine für die Restzeit-Anzeige. Geräte ohne Home-Assistant-Bereich kannst du hier einem CouchMate-Raum zuordnen.</p><div id="washdataGrid" class="entities"></div><p id="washdataEmpty" class="sub hidden">Keine WashData-Geräte vorhanden.</p></div>
<div id="heroOrderPanel" class="config-panel"><h3>Anordnung im Hero</h3><p class="sub">Sortiere die ausgewählten Lichter und Schalter. Dieselbe Reihenfolge kann später auch in der Companion geändert werden.</p><div id="heroOrderGrid" class="order-list"></div></div>

<div id="heroRightPanel" class="config-panel"><h3>Rechter Hero-Bereich</h3><p class="sub">Eigene Lichter, Schalter, Rollläden, Szenen und Skripte unter Kamera und Mediaplayern. Ohne Auswahl bleibt der freie Bereich leer. Geräte erscheinen in zwei Spalten mit je 190 pt Breite. Überschüssige Karten bleiben über die Raumsteuerung erreichbar. XXL ist nur ohne weitere Karten in diesem Bereich verfügbar.</p><div id="heroRightSelection" class="order-list"></div><h3>Funktionen auswählen</h3><div id="heroRightGrid" class="entities"></div></div>
<h2>Geräte</h2><div id="deviceGrid" class="grid"></div></section>
<section id="entities" class="section hidden"><button class="back" id="backDevices">← Geräte</button><div class="crumb" id="deviceName"></div><div class="config-panel"><label class="entity"><input id="selectWholeDevice" type="checkbox"><span><b>Ganzes Gerät verwenden</b><span class="sub">Alle aktuellen und zukünftigen Funktionen dieses Geräts an CouchMate übertragen.</span></span></label></div><h2>Funktionen</h2><div id="entityGrid" class="entities"></div></section>
<section id="flowSection" class="section hidden" aria-label="Flow konfigurieren">
<div class="config-panel"><label class="flow-room-label" for="flowRoomSelect">Raum auswählen</label><select id="flowRoomSelect" class="card-select"></select></div>
<div id="flowNoRooms" class="config-panel hidden"><h2>Noch keine Räume vorhanden</h2><p class="sub">Lege in Home Assistant einen Bereich an und ordne ihm Geräte oder Funktionen zu. Anschließend kannst du hier seine Flow-Leiste konfigurieren.</p></div>
<div id="flowSettings">
<div class="config-panel"><h2>Darstellung der Flow-Leiste</h2><div id="flowModeGrid" class="choice-grid flow-mode-grid">
<label class="choice"><input type="radio" name="flowMode" value="automatic"><span><b>Automatisch</b><span class="sub">Passende Aktionen erscheinen automatisch. Deine Inhalte füllen bis zu drei freie Plätze.</span></span></label>
<label class="choice"><input type="radio" name="flowMode" value="custom"><span><b>Eigene Inhalte</b><span class="sub">Zeigt ausschließlich deine Auswahl in der von dir festgelegten Reihenfolge.</span></span></label>
<label class="choice"><input type="radio" name="flowMode" value="hidden"><span><b>Ausblenden</b><span class="sub">Keine Flow-Leiste in diesem Raum. Deine Inhaltsauswahl bleibt gespeichert.</span></span></label>
</div><div id="flowPreview" class="flow-preview" aria-label="Vorschau der Flow-Leiste"></div></div>
<div id="flowPanel" class="config-panel"><div class="flow-content-heading"><h2>Inhalte</h2><span id="flowCount" class="sub" aria-live="polite"></span></div><p id="flowContentHint" class="sub"></p><div id="flowSelection" class="order-list"></div><h3 class="flow-candidates-heading">Verfügbare Funktionen</h3><p id="flowNoCandidates" class="sub hidden">Diesem Raum sind noch keine geeigneten Funktionen zugeordnet. Ordne ihm in Home Assistant Lichter, Schalter, Rollläden, Mediaplayer, Szenen oder Skripte zu.</p><div id="flowGrid" class="entities"></div></div>
</div></section>
</main><div id="toast" class="toast hidden" role="status" aria-live="polite"></div><script>
let data,area,device,flowArea;
const selected={energyEnabled:false,securityEnabled:false,securityAlarms:[],securityCameras:[],securityContacts:[],devices:new Map(),temperatures:{},humidities:{},climates:{},timers:{},washdata:{},orders:{},right:{},flows:{},flowModes:{},layouts:{},thermostatStyle:'full',thermostatStyles:{},showRoomName:true,showRoomClimate:true,weather:null};
const paths={
  room:'<path d="M4 10.5 12 4l8 6.5V20H4z"/><path d="M9 20v-6h6v6"/>',
  kitchen:'<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M4 8h16M8 5h.01M12 5h.01M16 5h.01"/><circle cx="12" cy="15" r="3"/>',
  living:'<path d="M5 12V8a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v4M4 12a2 2 0 0 0-2 2v4h20v-4a2 2 0 0 0-2-2 2 2 0 0 0-2 2H6a2 2 0 0 0-2-2ZM5 18v2m14-2v2"/>',
  bedroom:'<path d="M3 20V8m0 8h18M6 16v-5h15v9M6 11V8a2 2 0 0 1 2-2h3a2 2 0 0 1 2 2v3"/>',
  bathroom:'<path d="M3 13h18v2a6 6 0 0 1-6 6H9a6 6 0 0 1-6-6v-2ZM5 13V6a3 3 0 0 1 6 0M9 6h4M7 21v1m10-1v1"/>',
  office:'<path d="M3 12h18v2H3zM6 14v7m12-7v7M9 8V4h7v8"/><path d="M9 8h7"/>',
  dining:'<path d="M4 11h16v3H4zM6 14v6m12-6v6M4 4v5m2-5v5m-2 0h2m12-5v5m2-5v5m-2 0h2"/>',
  laundry:'<rect x="4" y="2" width="16" height="20" rx="2"/><circle cx="12" cy="13" r="5"/><path d="M7 5h.01M10 5h.01M13 5h4"/>',
  garage:'<path d="M3 9 12 3l9 6v12H3zM6 12h12v9H6zM6 16h12"/>',
  garden:'<path d="M12 3 5 13h4l-3 5h12l-3-5h4L12 3ZM12 18v4"/>',
  hallway:'<rect x="6" y="3" width="12" height="18" rx="1"/><path d="M14 12h.01M3 21h18"/>',
  light:'<path d="M9 18h6M10 22h4M8.5 14.5A6 6 0 1 1 15.5 14.5c-1 .8-1.5 1.8-1.5 3h-4c0-1.2-.5-2.2-1.5-3Z"/>',
  switch:'<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M12 8v8M9 10h6"/>',
  plug:'<path d="M8 3v5m8-5v5M5 8h14v5a7 7 0 0 1-14 0V8ZM12 20v2"/>',
  media_player:'<rect x="3" y="4" width="18" height="14" rx="2"/><path d="m10 8 5 3-5 3zM8 22h8"/>',
  climate:'<path d="M14 14.8V5a2 2 0 0 0-4 0v9.8a4 4 0 1 0 4 0ZM12 11v6"/>',
  cover:'<rect x="4" y="3" width="16" height="18" rx="1"/><path d="M4 8h16M4 13h16M4 18h16"/>',
  camera:'<rect x="3" y="6" width="15" height="13" rx="2"/><circle cx="10.5" cy="12.5" r="3"/><path d="m18 10 3-2v9l-3-2M7 6l1-2h5l1 2"/>',
  alarm:'<path d="M12 2 4 5v6c0 5 3.5 8.5 8 11 4.5-2.5 8-6 8-11V5zM12 7v6m0 3h.01"/>',
  contact:'<rect x="4" y="3" width="10" height="18" rx="1"/><path d="M14 4h6v16h-6M11 12h.01"/>',
  sensor:'<path d="M4 19V5M4 19h16m-13-4 3-4 3 2 5-7"/>',
  vacuum:'<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3"/><path d="M8 4V2m8 2V2"/>',
  dishwasher:'<rect x="4" y="2" width="16" height="20" rx="2"/><path d="M4 7h16M8 5h.01M11 5h.01"/><path d="m8 16 2 2 5-5"/>',
  scene:'<path d="m12 2 1.9 6.1L20 10l-6.1 1.9L12 18l-1.9-6.1L4 10l6.1-1.9L12 2ZM19 18l.6 1.4L21 20l-1.4.6L19 22l-.6-1.4L17 20l1.4-.6L19 18Z"/>',
  script:'<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8m-8 4h4"/>',
  lock:'<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3M12 15v2"/>',
  fan:'<circle cx="12" cy="12" r="2"/><path d="M12 10c-2-6 1-8 3-7s2 5-1 7M14 12c6-2 8 1 7 3s-5 2-7-1M12 14c2 6-1 8-3 7s-2-5 1-7M10 12c-6 2-8-1-7-3s5-2 7 1"/>',
  timer:'<circle cx="12" cy="13" r="8"/><path d="M12 13V8m0 5 3 2M9 2h6"/>',
  default:'<rect x="4" y="4" width="16" height="16" rx="4"/><path d="M9 9h6v6H9z"/>'
};
function icon(kind){const aliases={alarm_control_panel:'alarm',binary_sensor:'contact',image:'camera',weather:'garden'};return `<svg viewBox="0 0 24 24" aria-hidden="true">${paths[aliases[kind]||kind]||paths.default}</svg>`}
const iconText=value=>String(value||'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'');
function roomKind(area){
  const mdi=iconText(area.icon).replace(/^mdi:/,'');
  // HA area icon is authoritative when it names a recognizable room/object.
  const groups=[
    [/sofa|couch|living|television/, 'living'],
    [/table-(chair|dining)|silverware-fork-knife/, 'dining'],
    [/stove|oven|pot-steam|silverware|chef-hat|fridge|food|kitchen/, 'kitchen'],
    [/bed|sleep/, 'bedroom'],
    [/bathtub|shower|toilet|bathroom|water-pump/, 'bathroom'],
    [/desk|laptop|office|briefcase/, 'office'],
    [/washing-machine|tumble-dryer|laundry/, 'laundry'],
    [/garage|car/, 'garage'],
    [/tree|flower|garden|patio|pool/, 'garden'],
    [/door|stairs|hallway/, 'hallway'],
    [/lightbulb|lamp/, 'light']
  ];
  for(const [pattern,kind] of groups)if(pattern.test(mdi))return kind;
  const name=iconText(area.name).replace(/ß/g,'ss');
  if(/wohn|living|lounge|sofa/.test(name))return 'living';
  if(/kuch|kuech|kitch|koch/.test(name))return 'kitchen';
  if(/schlaf|bed|gastzimmer/.test(name))return 'bedroom';
  if(/bad|bath|dusch|wc|toilet/.test(name))return 'bathroom';
  if(/buro|buero|office|arbeit/.test(name))return 'office';
  if(/esszimmer|dining/.test(name))return 'dining';
  if(/wasch|laundry|hauswirtschaft/.test(name))return 'laundry';
  if(/garage|carport/.test(name))return 'garage';
  if(/garten|garden|terrass|balkon|outdoor/.test(name))return 'garden';
  if(/flur|diele|hall|eingang/.test(name))return 'hallway';
  return 'room';
}
function deviceKind(device){
  const name=iconText([device.name,device.model].join(' ')).replace(/ß/g,'ss');
  const domains=new Set((device.entities||[]).map(e=>e.domain));
  // Appliance names beat a generic sensor/switch domain.
  if(/waschmaschine|washer|washing.machine|trockner|dryer/.test(name))return 'laundry';
  if(/spulmaschine|spuelmaschine|dishwasher/.test(name))return 'dishwasher';
  if(/saugroboter|robot.vacuum|staubsauger|vacuum/.test(name)||domains.has('vacuum'))return 'vacuum';
  if(/kamera|camera|doorbell|turklingel|tuerklingel/.test(name)||domains.has('camera'))return 'camera';
  if(/alarm|sirene|siren/.test(name)||domains.has('alarm_control_panel'))return 'alarm';
  if(/thermostat|heizung|radiator/.test(name)||domains.has('climate'))return 'climate';
  if(/rollladen|rolladen|jalousie|markise|blind|shutter/.test(name)||domains.has('cover'))return 'cover';
  if(/fernseher|tv|lautsprecher|speaker|sonos/.test(name)||domains.has('media_player'))return 'media_player';
  if(/steckdose|plug|socket/.test(name))return 'plug';
  if(/turkontakt|tuerkontakt|fensterkontakt|door.sensor|window.sensor/.test(name))return 'contact';
  if(domains.has('light'))return 'light';
  if(domains.has('switch'))return 'switch';
  if(domains.has('sensor')||domains.has('binary_sensor'))return 'sensor';
  return 'default';
}
const esc=v=>String(v??'').replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));
/*CORE_CONFIG_TRANSPORT*/
function showToast(type,title,text){toast.className='toast '+type;toast.innerHTML=`<strong>${esc(title)}</strong><span>${esc(text)}</span>`;clearTimeout(showToast.timer);showToast.timer=setTimeout(()=>toast.classList.add('hidden'),6000)}
let activeConfigTab='rooms';
const configTabNames=new Set(['rooms','climate','security','devices','energy']);
function setupConfigTabs(){
    areas.setAttribute('role','tabpanel');areas.setAttribute('aria-labelledby','tabRoomsButton');
    securityTab.append(securityDashboardPanel);
    climateRoomContent.append(climatePanel,roomThermostatStylePanel,temperaturePanel,humidityPanel);
    climateGlobalContent.append(weatherPanel,thermostatStylePanel);
    deviceHelpersContent.append(timerPanel,washdataPanel);
    deviceHeroContent.append(openRoomFlow.closest('.config-panel'),heroCardStylePanel,heroOrderPanel,heroRightPanel);
    energyTab.append(energyDashboardPanel);
    deviceListSection.append(deviceGrid.previousElementSibling,deviceGrid);
    const search=document.createElement('input');search.id='roomSearch';search.type='search';search.className='room-search';search.placeholder='Raum suchen';search.setAttribute('aria-label','Raum suchen');search.autocomplete='off';search.oninput=renderRoomTiles;areas.insertBefore(search,areaGrid);
    const count=document.createElement('p');count.id='roomCount';count.className='sub list-count';count.setAttribute('aria-live','polite');areas.insertBefore(count,areaGrid);
    for(const [name,grid,open] of [['Alarmanlagen',securityAlarmGrid,true],['Kameras und Bilder',securityCameraGrid,false],['Tür- und Fensterkontakte',securityContactGrid,false]]){
        const heading=grid.previousElementSibling;
        const details=document.createElement('details');details.className='config-details';details.open=open;
        const summary=document.createElement('summary');summary.textContent=name;
        heading.replaceWith(details);details.append(summary,grid);
    }
    const buttons=[...configTabs.querySelectorAll('[data-config-tab]')];
    for(const button of buttons){
        button.onclick=()=>showConfigTab(button.dataset.configTab,area?.id,true);
        button.onkeydown=event=>{
            const index=buttons.indexOf(button),next=event.key==='ArrowRight'?buttons[(index+1)%buttons.length]:event.key==='ArrowLeft'?buttons[(index+buttons.length-1)%buttons.length]:event.key==='Home'?buttons[0]:event.key==='End'?buttons[buttons.length-1]:null;
            if(next){event.preventDefault();next.focus();next.click()}
        };
    }
    climateRoomSelect.onchange=()=>showConfigTab('climate',climateRoomSelect.value,true);
    deviceRoomSelect.onchange=()=>showConfigTab('devices',deviceRoomSelect.value,true);
    deviceSearch.oninput=renderDeviceGrid;
    try{const saved=localStorage.getItem('couchmate.configurator.deviceSort');if(['name','type'].includes(saved))deviceSort.value=saved}catch(e){}
    deviceSort.onchange=()=>{try{localStorage.setItem('couchmate.configurator.deviceSort',deviceSort.value)}catch(e){}renderDeviceGrid()};
    const header=document.querySelector('.top');
    if(header&&window.ResizeObserver){const update=()=>document.documentElement.style.setProperty('--config-tabs-top',`${header.getBoundingClientRect().height}px`);new ResizeObserver(update).observe(header);update()}
}
function renderRoomSelectors(){
    const options=data.areas.map(item=>`<option value="${esc(item.id)}">${esc(item.name)}</option>`).join('');
    for(const select of [climateRoomSelect,deviceRoomSelect]){select.innerHTML=options;select.disabled=!data.areas.length;if(area)select.value=area.id}
}
function updateConfigTabState(tab){
    activeConfigTab=tab;
    for(const button of configTabs.querySelectorAll('[data-config-tab]')){
        const active=button.dataset.configTab===tab;button.setAttribute('aria-selected',String(active));button.tabIndex=active?0:-1;
    }
    configTabs.classList.remove('hidden');
    areas.classList.toggle('hidden',tab!=='rooms');
    climateTab.classList.toggle('hidden',tab!=='climate');
    securityTab.classList.toggle('hidden',tab!=='security');
    devices.classList.toggle('hidden',tab!=='devices');
    energyTab.classList.toggle('hidden',tab!=='energy');
    entities.classList.add('hidden');
}
function showConfigTab(tab,roomID,recordHistory=false){
    if(!configTabNames.has(tab))tab='rooms';
    const nextArea=data.areas.find(item=>item.id===roomID)||area||data.areas[0];
    if(nextArea?.id!==area?.id&&deviceSearch)deviceSearch.value='';
    area=nextArea;
    showCoreSection('configurator');
    if(tab==='rooms')renderAreas();
    else if(tab==='security')renderSecurityDashboard();
    else if(tab==='energy')renderEnergyDashboard();
    else renderRoomSettings();
    renderRoomSelectors();
    updateConfigTabState(tab);
    if(recordHistory){
        const url=configRoute();url.searchParams.delete('section');
        if(tab==='rooms')url.searchParams.delete('tab');else url.searchParams.set('tab',tab);
        if(area)url.searchParams.set('room',area.id);else url.searchParams.delete('room');
        pushConfigRoute(url);
    }
    window.scrollTo({top:0});
}
function deviceState(d){return selected.devices.get(d.id)||{mode:'none',entities:new Set()}}
function setDeviceState(id,state){if(state.mode==='none'||(state.mode==='entities'&&!state.entities.size))selected.devices.delete(id);else selected.devices.set(id,state)}
function tile(title,sub,kind,state,fn){const b=document.createElement('button');const cls=state==='all'?' active':state==='partial'?' partial':'';b.className='tile'+cls;const status=state==='all'?'Alle Funktionen':state==='partial'?sub.selection:'';b.innerHTML=`<div class="icon">${icon(kind)}</div><h3>${esc(title)}</h3><div class="sub">${esc(sub.text)}</div>${status?`<span class="state">${esc(status)}</span>`:''}`;b.onclick=fn;return b}
function renderChoices(panel,grid,candidates,current,setValue,group,noneTitle,noneSubtitle){grid.innerHTML='';panel.classList.remove('hidden');const choices=[{entity_id:null,name:noneTitle,subtitle:noneSubtitle},...candidates];for(const choice of choices){const row=document.createElement('label');row.className='choice';row.innerHTML=`<input type="radio" name="${group}"><span><b>${esc(choice.name)}</b><span class="sub">${esc(choice.subtitle??choice.entity_id)}</span></span>`;const input=row.querySelector('input');input.checked=(current??null)===(choice.entity_id??null);input.onchange=()=>setValue(choice.entity_id);grid.append(row)}}
function thermostatPreview(style){
  const climateIcon='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 14.8V5a2 2 0 0 0-4 0v9.8a4 4 0 1 0 4 0Z"/><path d="M12 11v6"/></svg>';
  const dropIcon='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3s6 6.2 6 11a6 6 0 0 1-12 0c0-4.8 6-11 6-11Z"/></svg>';
  if(style===null)return `<div class="thermostat-preview preview-inherit"><span class="inherit-symbol">↳</span><span class="inherit-copy"><strong>Globale Karte</strong>Zeigt hier die oben gewählte Darstellung.</span></div>`;
  if(style==='hidden')return `<div class="thermostat-preview preview-hidden"><div class="hidden-card"><span class="thermo-icon">${climateIcon}</span><span>Thermostat wird nicht angezeigt</span></div><div class="room-control">Raumsteuerung öffnen</div></div>`;
  if(style==='ring')return `<div class="thermostat-preview preview-ring"><div class="thermo-head"><span class="thermo-icon">${climateIcon}</span><span>Raumthermostat</span><span class="thermo-chip">${dropIcon}48 %</span></div><div class="thermo-ring-dial"><div class="thermo-ring-copy"><span class="thermo-label">SOLL</span><span class="thermo-ring-target">22°</span><span class="thermo-ring-current">Ist 21,5° · Heizt</span></div></div><div class="thermo-ring-controls"><span class="thermo-step">−</span><span class="thermo-mode active">Auto</span><span class="thermo-step">+</span></div></div>`;
  if(style==='compact')return `<div class="thermostat-preview preview-compact"><div class="thermo-head"><span class="thermo-icon">${climateIcon}</span><span>Raumthermostat</span></div><span class="compact-value">21,5°</span><div class="compact-target"><span class="thermo-step">−</span><strong>22°</strong><span class="thermo-step">+</span></div><span class="thermo-chip">${dropIcon}48 %</span></div>`;
  return `<div class="thermostat-preview preview-${style}"><div class="thermo-head"><span class="thermo-icon">${climateIcon}</span><span>Raumthermostat</span><span class="power">⌁</span></div><div class="thermo-body"><div class="thermo-reading"><span class="thermo-label">IST</span><span class="thermo-number">21,5°</span></div><div class="thermo-reading thermo-target"><span class="thermo-step">−</span><span><span class="thermo-label">SOLL</span><strong>22°</strong></span><span class="thermo-step">+</span></div><div class="thermo-metrics"><span class="thermo-chip">${dropIcon}48 %</span><span class="thermo-chip accent">● Heizt</span></div><div class="thermo-modes"><span class="thermo-mode active">Auto</span><span class="thermo-mode">Heizen</span><span class="thermo-mode">Aus</span></div></div></div>`;
}
function renderThermostatStyles(panel,grid,current,setValue,group,allowInherit){
  grid.innerHTML='';panel.classList.remove('hidden');const choices=[];
  if(allowInherit)choices.push({id:null,name:'Globalen Standard verwenden',subtitle:'Übernimmt die Auswahl auf der Raumübersicht.'});
  choices.push(
    {id:'ring',name:'Thermostat-Ring',subtitle:'Runde Sollwertsteuerung mit Istwert, Humidity-Icon und Heizstatus.'},
    {id:'full_vertical',name:'Vollständig · vertikal',subtitle:'Istwert, Sollwert, Humidity-Icon, Heizstatus und Modi untereinander auf 340 pt Breite.'},
    {id:'full',name:'Vollständig',subtitle:'Istwert, Sollwert, Humidity-Icon, Heizstatus und verfügbare Modi.'},
    {id:'compact',name:'Kompakt',subtitle:'Schmale Temperatursteuerung mit weniger Zusatzinformationen.'},
    {id:'hidden',name:'Ausblenden',subtitle:'Kein Thermostat im Hero; die Raumsteuerung bleibt verfügbar.'}
  );
  for(const choice of choices){const row=document.createElement('label');row.className='choice thermostat-choice';row.innerHTML=`<input type="radio" name="${group}"><span class="choice-copy"><b>${esc(choice.name)}</b><span class="sub">${esc(choice.subtitle)}</span>${thermostatPreview(choice.id)}</span>`;const input=row.querySelector('input');input.checked=(current??null)===(choice.id??null);input.onchange=()=>setValue(choice.id);grid.append(row)}
}
function roomHeroLayout(a){return selected.layouts[a.id]||(selected.layouts[a.id]={device_card_style:'bubble',camera_card_style:'large',media_card_style:'transport'})}
function renderHeroCardStyles(){const layout=roomHeroLayout(area);deviceCardStyle.value=layout.device_card_style||'bubble';cameraCardStyle.value=layout.camera_card_style||'large';mediaCardStyle.value=layout.media_card_style||'transport';deviceCardStyle.onchange=()=>layout.device_card_style=deviceCardStyle.value;cameraCardStyle.onchange=()=>layout.camera_card_style=cameraCardStyle.value;mediaCardStyle.onchange=()=>layout.media_card_style=mediaCardStyle.value}
function areaSelectionState(a){let count=0,all=0;for(const d of a.devices){const st=deviceState(d);if(st.mode==='all')all++;else if(st.mode==='entities')count+=st.entities.size}if(all)return 'partial';if(count||selected.temperatures[a.id]||selected.humidities[a.id]||selected.climates[a.id]||selected.thermostatStyles[a.id]||(selected.timers[a.id]||[]).length||(selected.washdata[a.id]||[]).length||(selected.orders[a.id]||[]).length||(selected.right[a.id]||[]).length||(selected.flows[a.id]||[]).length||['custom','hidden'].includes(selected.flowModes[a.id]))return 'partial';return 'none'}
function deviceSelectionState(d){const st=deviceState(d);return st.mode==='all'?'all':st.mode==='entities'&&st.entities.size?'partial':'none'}
function selectedHeroEntities(a){const result=[];for(const d of a.devices){const st=deviceState(d);for(const e of d.entities){if(!['light','switch'].includes(e.domain)||(selected.right[a.id]||[]).includes(e.entity_id))continue;if(st.mode==='all'||(st.mode==='entities'&&st.entities.has(e.entity_id)))result.push(e)}}const seen=new Set();return result.filter(e=>!seen.has(e.entity_id)&&seen.add(e.entity_id))}
function normalizedHeroOrder(a){const candidates=selectedHeroEntities(a);const byID=new Map(candidates.map(e=>[e.entity_id,e]));const ordered=[];for(const id of selected.orders[a.id]||[]){if(byID.has(id)){ordered.push(byID.get(id));byID.delete(id)}}ordered.push(...[...byID.values()].sort((x,y)=>x.name.localeCompare(y.name)));selected.orders[a.id]=ordered.map(e=>e.entity_id);return ordered}
function renderHeroOrder(){heroOrderGrid.innerHTML='';const ordered=normalizedHeroOrder(area);heroOrderPanel.classList.toggle('hidden',!ordered.length);ordered.forEach((e,index)=>{const row=document.createElement('div');row.className='order-row';row.innerHTML=`<div class="icon" style="width:34px;height:34px;margin:0">${icon(e.domain)}</div><div class="copy"><b>${esc(e.name)}</b><span class="sub">${esc(e.entity_id)}</span></div><div class="order-actions"><button type="button" aria-label="Nach oben" ${index===0?'disabled':''}>↑</button><button type="button" aria-label="Nach unten" ${index===ordered.length-1?'disabled':''}>↓</button></div>`;const buttons=row.querySelectorAll('button');buttons[0].onclick=()=>moveHero(index,-1);buttons[1].onclick=()=>moveHero(index,1);heroOrderGrid.append(row)})}
function renderHeroRight(){
    const candidates=area.hero_right_candidates||[],byID=new Map(candidates.map(e=>[e.entity_id,e]));
    const ids=selected.right[area.id]||[];
    heroRightSelection.innerHTML='';heroRightGrid.innerHTML='';
    if(!ids.length){const hint=document.createElement('p');hint.className='sub';hint.textContent='Keine zusätzlichen Karten ausgewählt.';heroRightSelection.append(hint)}
    ids.forEach((id,index)=>{
        const entity=byID.get(id),row=document.createElement('div');row.className='order-row flow-selected-row';
        row.innerHTML=`<div class="copy"><b>${index+1}. ${esc(entity?.name||id)}</b><span class="sub">${esc(id)}</span></div><div class="order-actions"><button type="button" aria-label="Nach oben" ${index===0?'disabled':''}>↑</button><button type="button" aria-label="Nach unten" ${index===ids.length-1?'disabled':''}>↓</button><button type="button" class="flow-remove">Entfernen</button></div>`;
        const buttons=row.querySelectorAll('button');
        const move=delta=>{const next=[...ids];[next[index],next[index+delta]]=[next[index+delta],next[index]];selected.right[area.id]=next;renderHeroRight()};
        buttons[0].onclick=()=>move(-1);buttons[1].onclick=()=>move(1);buttons[2].onclick=()=>{selected.right[area.id]=ids.filter(value=>value!==id);renderHeroRight();renderHeroOrder()};heroRightSelection.append(row);
    });
    for(const entity of candidates){
        const row=document.createElement('label');row.className='entity';row.innerHTML=`<input type="checkbox"><span><b>${esc(entity.name)}</b><span class="sub">${esc(entity.entity_id)}</span></span>`;
        const input=row.querySelector('input');input.checked=ids.includes(entity.entity_id);input.disabled=!input.checked&&ids.length>=12;
        input.onchange=()=>{selected.right[area.id]=input.checked?[...ids,entity.entity_id]:ids.filter(id=>id!==entity.entity_id);renderHeroRight();renderHeroOrder()};heroRightGrid.append(row);
    }
}
function moveHero(index,delta){const order=selected.orders[area.id]||[];const target=index+delta;if(target<0||target>=order.length)return;[order[index],order[target]]=[order[target],order[index]];selected.orders[area.id]=order;renderHeroOrder()}
function showCoreSection(section){
    const isFlow=section==='flow';
    flowSection.classList.toggle('hidden',!isFlow);
    configTabs.classList.toggle('hidden',isFlow);
    if(isFlow){climateTab.classList.add('hidden');securityTab.classList.add('hidden');energyTab.classList.add('hidden')}
    pageTitle.textContent=isFlow?'Flow-Leiste':'Geräte & Funktionen';
    pageDescription.textContent=isFlow?'Vorschläge und eigene Inhalte unter der Hero Card':'Räume, Quellen und Funktionen';
    document.title='CouchMate Core Dev Preview – '+pageTitle.textContent;
    document.querySelectorAll('.nav a[data-core-section]').forEach(link=>{if(link.dataset.coreSection===section)link.setAttribute('aria-current','page');else link.removeAttribute('aria-current')});
}
function navigateCore(section,roomID){
    const url=configRoute();
    if(section==='flow')url.searchParams.set('section','flow');else url.searchParams.delete('section');
    pushConfigRoute(url);
    if(section==='flow')renderFlowPage(roomID);else showConfigTab(activeConfigTab,roomID||area?.id);
    window.scrollTo({top:0});
}
function renderFlowPage(roomID){
    showCoreSection('flow');
    areas.classList.add('hidden');climateTab.classList.add('hidden');securityTab.classList.add('hidden');energyTab.classList.add('hidden');devices.classList.add('hidden');entities.classList.add('hidden');
    flowArea=data.areas.find(item=>item.id===(roomID||flowArea?.id||area?.id))||data.areas[0];
    flowRoomSelect.innerHTML=data.areas.map(item=>`<option value="${esc(item.id)}">${esc(item.name)}</option>`).join('');
    flowRoomSelect.disabled=!flowArea;
    flowSettings.classList.toggle('hidden',!flowArea);flowNoRooms.classList.toggle('hidden',!!flowArea);
    if(!flowArea)return;
    flowRoomSelect.value=flowArea.id;
    flowRoomSelect.onchange=()=>renderFlowPage(flowRoomSelect.value);
    renderFlowChoices();
}
function moveFlow(index,delta){
    const ids=selected.flows[flowArea.id]||[],target=index+delta;
    if(target<0||target>=ids.length)return;
    [ids[index],ids[target]]=[ids[target],ids[index]];renderFlowChoices();
}
function renderFlowChoices(){
    if(!flowArea)return;
    const candidates=flowArea.flow_candidates||[],byID=new Map(candidates.map(item=>[item.entity_id,item]));
    const ids=selected.flows[flowArea.id]||[],mode=selected.flowModes[flowArea.id]||'automatic';
    flowModeGrid.querySelectorAll('input').forEach(input=>{input.checked=input.value===mode;input.onchange=()=>{selected.flowModes[flowArea.id]=input.value;renderFlowChoices()}});
    flowCount.textContent=`${ids.length} von 3 gewählt`;
    flowContentHint.textContent=mode==='custom'?'Wähle bis zu drei Funktionen. Mit den Pfeilen legst du ihre Reihenfolge fest. Ohne Auswahl bleibt die Leiste leer.':mode==='hidden'?'Die Leiste ist ausgeblendet. Du kannst deine Inhalte für später weiter bearbeiten.':'Automatische Aktionen haben Vorrang. Deine Auswahl füllt freie Plätze. Wähle „Eigene Inhalte“, wenn ausschließlich diese Funktionen erscheinen sollen.';
    const names=ids.map(id=>byID.get(id)?.name||id);
    const previewItems=mode==='automatic'?['Automatische Aktionen',...(names.length?names.slice(0,2):['Freier Platz','Freier Platz'])]:names;
    flowPreview.innerHTML='<div class="flow-preview-hero">Hero Card</div>'+(mode==='hidden'?'<div class="sub">Flow-Leiste ausgeblendet</div>':previewItems.length?`<div class="flow-preview-deck">${previewItems.map(name=>`<div class="flow-preview-item">${esc(name)}</div>`).join('')}</div>`:'<div class="sub">Wähle unten deine ersten Inhalte.</div>');
    flowSelection.innerHTML='';
    ids.forEach((id,index)=>{
        const entity=byID.get(id),row=document.createElement('div');
        row.className='order-row flow-selected-row';
        row.innerHTML=`<div class="copy"><b>${index+1}. ${esc(entity?.name||id)}</b><span class="sub ${entity?'':'flow-unavailable'}">${entity?esc(id):'Nicht mehr verfügbar – entferne diese Auswahl, um den Platz freizugeben.'}</span></div><div class="order-actions"><button type="button" aria-label="${esc(entity?.name||id)} nach oben" ${index===0?'disabled':''}>↑</button><button type="button" aria-label="${esc(entity?.name||id)} nach unten" ${index===ids.length-1?'disabled':''}>↓</button><button type="button" class="flow-remove" aria-label="${esc(entity?.name||id)} entfernen">Entfernen</button></div>`;
        const buttons=row.querySelectorAll('button');buttons[0].onclick=()=>moveFlow(index,-1);buttons[1].onclick=()=>moveFlow(index,1);buttons[2].onclick=()=>{selected.flows[flowArea.id]=ids.filter(value=>value!==id);renderFlowChoices()};
        flowSelection.append(row);
    });
    flowNoCandidates.classList.toggle('hidden',!!candidates.length);
    flowGrid.innerHTML='';
    for(const entity of candidates){
        const row=document.createElement('label');row.className='entity';
        row.innerHTML=`<input type="checkbox"><div class="icon" style="width:34px;height:34px;margin:0">${icon(entity.domain)}</div><span><b>${esc(entity.name)}</b><span class="sub">${esc(entity.entity_id)}</span></span>`;
        const input=row.querySelector('input');input.checked=ids.includes(entity.entity_id);input.disabled=!input.checked&&ids.length>=3;
        input.onchange=()=>{const next=[...(selected.flows[flowArea.id]||[])],index=next.indexOf(entity.entity_id);if(input.checked&&index<0&&next.length<3)next.push(entity.entity_id);if(!input.checked&&index>=0)next.splice(index,1);selected.flows[flowArea.id]=next;renderFlowChoices()};
        flowGrid.append(row);
    }
}

function renderSecurityDashboard(){
    securityDashboardEnabled.checked=selected.securityEnabled;
    securityDashboardEnabled.onchange=()=>selected.securityEnabled=securityDashboardEnabled.checked;
    for(const [kind,grid,field] of [
        ['alarm',securityAlarmGrid,'securityAlarms'],
        ['camera',securityCameraGrid,'securityCameras'],
        ['contact',securityContactGrid,'securityContacts'],
    ]){
        grid.innerHTML='';
        const candidates=data.security_candidates?.[kind]||[];
        if(!candidates.length){const empty=document.createElement('p');empty.className='sub';empty.textContent='Keine passenden Home-Assistant-Entitäten vorhanden.';grid.append(empty);continue}
        for(const entity of candidates){
            const row=document.createElement('label');row.className='entity';
            row.innerHTML=`<input type="checkbox"><div class="icon" style="width:34px;height:34px;margin:0">${icon(kind)}</div><span><b>${esc(entity.name)}</b><span class="sub">${esc(entity.entity_id)}</span></span>`;
            const input=row.querySelector('input');input.checked=selected[field].includes(entity.entity_id);
            input.onchange=()=>{selected[field]=input.checked?[...new Set([...selected[field],entity.entity_id])]:selected[field].filter(id=>id!==entity.entity_id)};
            grid.append(row);
        }
    }
}
function renderWeather(){renderChoices(weatherPanel,weatherGrid,data.weather_candidates,selected.weather,value=>selected.weather=value,'globalWeather','Automatisch','Erste verfügbare Wetter-Entität verwenden')}
function renderEnergyDashboard(){
    energyDashboardEnabled.checked=selected.energyEnabled;
    energyDashboardEnabled.onchange=()=>selected.energyEnabled=energyDashboardEnabled.checked;
}
function renderTimerChoices(){
    const candidates=area.timer_candidates||[];
    timerGrid.innerHTML='';
    timerEmpty.classList.toggle('hidden',!!candidates.length);
    for(const timer of candidates){
        const row=document.createElement('label');row.className='entity';
        const assignedRoom=Object.keys(selected.timers).find(id=>id!==area.id&&(selected.timers[id]||[]).includes(timer.entity_id));
        const assignment=timer.area_unassigned?(assignedRoom?`Bisher ${data.areas.find(item=>item.id===assignedRoom)?.name||'anderem Raum'} zugeordnet`:'Ohne Home-Assistant-Bereich'):'Home-Assistant-Bereich';
        row.innerHTML=`<input type="checkbox"><span><b>${esc(timer.name)}</b><span class="sub">${esc(timer.entity_id)} · ${esc(assignment)}</span></span>`;
        const input=row.querySelector('input');input.checked=(selected.timers[area.id]||[]).includes(timer.entity_id);
        input.onchange=()=>{
            if(input.checked){
                for(const id of Object.keys(selected.timers))selected.timers[id]=(selected.timers[id]||[]).filter(value=>value!==timer.entity_id);
                selected.timers[area.id]=[...(selected.timers[area.id]||[]),timer.entity_id];
            }else selected.timers[area.id]=(selected.timers[area.id]||[]).filter(value=>value!==timer.entity_id);
            renderTimerChoices();
        };
        timerGrid.append(row);
    }
}
function renderWashdataChoices(){
    const candidates=area.washdata_candidates||[];
    washdataGrid.innerHTML='';
    washdataEmpty.classList.toggle('hidden',!!candidates.length);
    for(const appliance of candidates){
        const row=document.createElement('label');row.className='entity';
        const assignedRoom=Object.keys(selected.washdata).find(id=>id!==area.id&&(selected.washdata[id]||[]).includes(appliance.device_id));
        const assignment=appliance.area_unassigned?(assignedRoom?`Bisher ${data.areas.find(item=>item.id===assignedRoom)?.name||'anderem Raum'} zugeordnet`:'Ohne Home-Assistant-Bereich'):'Home-Assistant-Bereich';
        row.innerHTML=`<input type="checkbox"><span><b>${esc(appliance.name)}</b><span class="sub">${esc(assignment)}</span></span>`;
        const input=row.querySelector('input');input.checked=(selected.washdata[area.id]||[]).includes(appliance.device_id);
        input.onchange=()=>{
            if(input.checked){
                for(const id of Object.keys(selected.washdata))selected.washdata[id]=(selected.washdata[id]||[]).filter(value=>value!==appliance.device_id);
                selected.washdata[area.id]=[...(selected.washdata[area.id]||[]),appliance.device_id];
            }else selected.washdata[area.id]=(selected.washdata[area.id]||[]).filter(value=>value!==appliance.device_id);
            renderWashdataChoices();
        };
        washdataGrid.append(row);
    }
}
let savedSelection, applyingFavorites = false;
const originalControls = new Map();
const favoriteDraft = new Map();
const favoriteUI = Object.fromEntries([...document.querySelectorAll('#favoriteDialog, #favoriteDialog [id], #suggestFavorites')].map(el=>[el.id,el]));
favoriteUI.suggestFavorites.insertAdjacentHTML('afterbegin',icon('light'));
favoriteUI.favoriteHeading.parentElement.insertAdjacentHTML('afterbegin',icon('light'));

function syncFavoriteTotals(){
    const drafts = [...favoriteDraft.values()];
    const count = drafts.filter(d=>d.active).length;
    const total = drafts.reduce((n,d)=>n+(d.active?d.order.length:0),0);
    favoriteUI.favoriteTotal.textContent = count+' '+(count===1?'Raum':'Räume')+' · '+total+' '+(total===1?'Favorit':'Favoriten');
    favoriteUI.toggleFavorites.checked = count>0 && count===drafts.length;
    favoriteUI.toggleFavorites.indeterminate = count>0 && count<drafts.length;
    favoriteUI.applyFavorites.disabled = total===0 || applyingFavorites;
}

function renderFavoriteRoom(draft, focusID, action){
    const {room,card,order,active} = draft;
    const items = room.light_suggestions;
    const ranked = [...order.map(id=>items.find(e=>e.entity_id===id)), ...items.filter(e=>!order.includes(e.entity_id))];
    card.innerHTML = '<label><input type="checkbox"><b>'+esc(room.name)+'</b><small>'+(active?order.length:0)+' / 3</small></label>';
    const roomToggle = card.querySelector('input');
    roomToggle.checked = active;
    roomToggle.onchange = ()=>{
        draft.active = roomToggle.checked;
        if(!order.length)draft.order=items.slice(0,3).map(e=>e.entity_id);
        renderFavoriteRoom(draft);
        card.querySelector('input').focus({preventScroll:true});
    };
    let nextFocus;
    if(active) for(const item of ranked){
        const id = item.entity_id, index = order.indexOf(id);
        const row = document.createElement('div');
        row.className='favorite-item';
        row.innerHTML='<label><input type="checkbox"><span><b>'+esc(item.name)+'</b><small>'+esc(item.reason)+'</small><small>'+esc(id)+'</small></span></label>';
        const check=row.querySelector('input');
        check.checked=index>=0;
        check.disabled=index<0 && order.length>=3;
        check.onchange=()=>{
            if(index>=0)order.splice(index,1);
            else if(order.length<3)order.push(id);
            if(!order.length)draft.active=false;
            renderFavoriteRoom(draft,id);
        };
        if(id===focusID)nextFocus=check;
        if(index>=0 && order.length>1){
            const actions=document.createElement('div');actions.className='order-actions';
            for(const step of [-1,1]){
                const button=document.createElement('button');button.type='button';
                button.textContent=step<0?'↑':'↓';
                button.setAttribute('aria-label',item.name+(step<0?' nach oben':' nach unten'));
                button.disabled=index+step<0||index+step>=order.length;
                button.onclick=()=>{
                    order.splice(index,1);order.splice(index+step,0,id);
                    renderFavoriteRoom(draft,id,step);
                };
                if(id===focusID && action===step && !button.disabled)nextFocus=button;
                actions.append(button);
            }
            row.append(actions);
        }
        card.append(row);
    }
    if(active && items.length>3 && order.length===3){
        const note=document.createElement('p');note.className='favorite-item sub';
        note.textContent='Entferne ein Häkchen, um ein anderes Licht zu wählen.';
        card.insertBefore(note,card.children[4]);
    }
    if(focusID)(nextFocus||roomToggle).focus({preventScroll:true});
    syncFavoriteTotals();
}

function showFavorites(){
    const ui=favoriteUI;
    if(!data || save.disabled)return;
    if(JSON.stringify(buildSelectionModel())!==savedSelection){
        showToast('','Ungespeicherte Änderungen','Speichere zuerst deine aktuelle Auswahl. Danach kannst du die Vorschläge prüfen.');
        return;
    }
    ui.favoriteAlert.textContent='';
    ui.favoriteGroups.replaceChildren();ui.favoriteSkipped.replaceChildren();
    favoriteDraft.clear();
    const protectedNames=[],emptyNames=[];
    for(const room of data.areas){
        const items=room.light_suggestions;
        if(!items){protectedNames.push(room.name);continue}
        if(!items.length){emptyNames.push(room.name);continue}
        const card=document.createElement('section');card.className='favorite-group';
        const draft={room,card,active:true,order:items.slice(0,3).map(item=>item.entity_id)};
        favoriteDraft.set(room.id,draft);
        ui.favoriteGroups.append(card);
        renderFavoriteRoom(draft);
    }
    ui.toggleFavorites.parentElement.classList.toggle('hidden',!favoriteDraft.size);
    ui.toggleFavorites.disabled=!favoriteDraft.size;
    if(!favoriteDraft.size)ui.favoriteGroups.textContent='Keine neuen Räume mit passenden Lichtern gefunden.';
    for(const [names,title] of [[protectedNames,'Bereits eingerichtet oder ausgeschlossen'],[emptyNames,'Keine geeigneten Lichter']]){
        if(!names.length)continue;
        const note=document.createElement('details');
        const summary=document.createElement('summary');summary.textContent=title+' ('+names.length+')';
        note.append(summary,document.createTextNode(names.join(' · ')));
        ui.favoriteSkipped.append(note);
    }
    syncFavoriteTotals();
    ui.favoriteDialog.showModal();
    ui.favoriteBody.scrollTop=0;
}

favoriteUI.toggleFavorites.onchange=()=>{
    const active=favoriteUI.toggleFavorites.checked;
    for(const draft of favoriteDraft.values()){
        draft.active=active;
        if(active && !draft.order.length)draft.order=draft.room.light_suggestions.slice(0,3).map(e=>e.entity_id);
        renderFavoriteRoom(draft);
    }
};
favoriteUI.suggestFavorites.onclick=showFavorites;
favoriteUI.cancelFavorites.onclick=()=>favoriteUI.favoriteDialog.close();
favoriteUI.favoriteDialog.oncancel=e=>{if(applyingFavorites)e.preventDefault()};
favoriteUI.applyFavorites.onclick=async()=>{
    const ui=favoriteUI;
    const favorites=Object.fromEntries([...favoriteDraft].filter(([,d])=>d.active && d.order.length).map(([id,d])=>[id,d.order]));
    if(!Object.keys(favorites).length||applyingFavorites)return;
    applyingFavorites=true;
    ui.favoriteBody.inert=true;
    ui.cancelFavorites.disabled=ui.applyFavorites.disabled=true;
    ui.applyFavorites.textContent='Speichert …';
    ui.favoriteAlert.textContent='';
    try{
        const r=await api('/api/couchmate/configurator/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({favorites})});
        const result=await r.json();
        if(!result.success)throw new Error('SAVE');
        await reloadConfig();
    }catch(error){
        ui.favoriteAlert.textContent=error.message==='HTTP 409'?'Die Räume oder Lichter haben sich geändert. Lade die Seite neu und prüfe die Vorschläge erneut.':
            error.message==='AUTH'?'Bitte melde dich in Home Assistant als Administrator an.':'Die Favoriten konnten nicht gespeichert werden. Prüfe die Verbindung und lade die Seite neu.';
        applyingFavorites=false;
        ui.favoriteBody.inert=false;
        ui.cancelFavorites.disabled=false;
        ui.applyFavorites.textContent='Übernehmen';
        syncFavoriteTotals();
    }
};

function renderAreas(){
    showCoreSection('configurator');
    areas.classList.remove('hidden');devices.classList.add('hidden');entities.classList.add('hidden');
    renderWeather();
    renderSecurityDashboard();
    renderEnergyDashboard();
    renderThermostatStyles(thermostatStylePanel,thermostatStyleGrid,selected.thermostatStyle,value=>selected.thermostatStyle=value||'full','globalThermostatStyle',false);
    showRoomName.checked=selected.showRoomName;
    showRoomName.onchange=()=>selected.showRoomName=showRoomName.checked;
    showRoomClimate.checked=selected.showRoomClimate;
    showRoomClimate.onchange=()=>selected.showRoomClimate=showRoomClimate.checked;
    renderRoomTiles();
}
function renderRoomTiles(){
    areaGrid.innerHTML='';
    const query=document.getElementById('roomSearch')?.value.trim().toLocaleLowerCase('de')||'';
    const rooms=[...data.areas].sort((a,b)=>a.name.localeCompare(b.name,'de',{numeric:true,sensitivity:'base'})).filter(item=>!query||item.name.toLocaleLowerCase('de').includes(query));
    document.getElementById('roomCount').textContent=`${rooms.length} von ${data.areas.length} Räumen`;
    if(!rooms.length){const empty=document.createElement('p');empty.className='tab-empty';empty.textContent=data.areas.length?'Kein Raum passt zur Suche.':'Noch keine Räume in Home Assistant vorhanden.';areaGrid.append(empty)}
    for(const a of rooms){
        const selectedCount=a.devices.reduce((n,d)=>{
            const st=deviceState(d);
            return n+(st.mode==='all'?d.entities.length:st.mode==='entities'?st.entities.size:0);
        },0)+(selected.timers[a.id]||[]).length+(selected.washdata[a.id]||[]).length;
        const timerCount=(a.timer_candidates||[]).filter(timer=>!timer.area_unassigned||(selected.timers[a.id]||[]).includes(timer.entity_id)).length;
        const washdataCount=(a.washdata_candidates||[]).filter(item=>!item.area_unassigned||(selected.washdata[a.id]||[]).includes(item.device_id)).length;
        const subtitle=`${a.devices.length} Geräte${timerCount?` · ${timerCount} Timer`:''}${washdataCount?` · ${washdataCount} WashData`:''}`;
        areaGrid.append(tile(a.name,{text:subtitle,selection:selectedCount?`${selectedCount} Funktionen gewählt`:''},roomKind(a),areaSelectionState(a),()=>showConfigTab('devices',a.id,true)));
    }
}
function deviceType(d){const kind=deviceKind(d);return kind==='default'?d.entities[0]?.domain||'default':kind}
function deviceTypeName(kind){return ({light:'Licht',switch:'Schalter',plug:'Steckdose',cover:'Rollladen',climate:'Klima',camera:'Kamera',image:'Bild',media_player:'Medien',sensor:'Sensor',binary_sensor:'Kontakt',contact:'Tür-/Fensterkontakt',fan:'Ventilator',lock:'Schloss',vacuum:'Staubsauger',alarm_control_panel:'Alarmanlage',alarm:'Alarmanlage',laundry:'Waschen & Trocknen',dishwasher:'Spülmaschine',scene:'Szene',script:'Skript',timer:'Timer'})[kind]||'Sonstiges'}
function renderDeviceGrid(){
    deviceGrid.innerHTML='';
    if(!area){deviceCount.textContent='Keine Räume vorhanden.';return}
    const query=deviceSearch.value.trim().toLocaleLowerCase('de');
    const collator=new Intl.Collator('de',{numeric:true,sensitivity:'base'});
    const devices=[...area.devices].filter(d=>!query||[d.name,d.manufacturer,d.model,deviceTypeName(deviceType(d)),...d.entities.map(e=>e.name),...d.entities.map(e=>e.entity_id)].some(value=>String(value||'').toLocaleLowerCase('de').includes(query)));
    devices.sort((a,b)=>deviceSort.value==='type'
        ?collator.compare(deviceTypeName(deviceType(a)),deviceTypeName(deviceType(b)))||collator.compare(a.name,b.name)
        :collator.compare(a.name,b.name));
    deviceCount.textContent=`${devices.length} von ${area.devices.length} Geräten${query?' · Die Suche ändert keine Auswahl.':''}`;
    if(!devices.length){const empty=document.createElement('p');empty.className='tab-empty';empty.textContent=area.devices.length?'Kein Gerät passt zur Suche.':'In diesem Raum sind keine Geräte vorhanden.';deviceGrid.append(empty)}
    for(const d of devices){
        const st=deviceState(d),kind=deviceType(d);
        const subtitle=[deviceTypeName(kind),d.manufacturer,d.model].filter(Boolean).join(' · ');
        deviceGrid.append(tile(d.name,{text:subtitle,selection:st.mode==='entities'?`${st.entities.size} ${st.entities.size===1?'Funktion':'Funktionen'} gewählt`:''},deviceKind(d),deviceSelectionState(d),()=>{device=d;renderEntities();window.scrollTo({top:0})}));
    }
}
function renderRoomSettings(){
    if(!area){
        areaName.textContent='Noch keine Räume vorhanden';
        climateRoomContent.classList.add('hidden');
        deviceHelpersDetails.classList.add('hidden');deviceHeroDetails.classList.add('hidden');
        renderDeviceGrid();
        return;
    }
    climateRoomContent.classList.remove('hidden');
    deviceHelpersDetails.classList.remove('hidden');deviceHeroDetails.classList.remove('hidden');
    areaName.textContent=area.name;
    openRoomFlow.onclick=()=>navigateCore('flow',area.id);
    renderChoices(climatePanel,climateGrid,area.climate_candidates,selected.climates[area.id],value=>{if(value)selected.climates[area.id]=value;else delete selected.climates[area.id]},`climate-${area.id}`,'Automatisch','Einziges freigegebenes Thermostat verwenden');
    renderThermostatStyles(roomThermostatStylePanel,roomThermostatStyleGrid,selected.thermostatStyles[area.id]??null,value=>{if(value)selected.thermostatStyles[area.id]=value;else delete selected.thermostatStyles[area.id]},`roomThermostatStyle-${area.id}`,true);
    renderHeroCardStyles();
    renderChoices(temperaturePanel,temperatureGrid,area.temperature_candidates,selected.temperatures[area.id],value=>{if(value)selected.temperatures[area.id]=value;else delete selected.temperatures[area.id]},`temperature-${area.id}`,'Thermostat-Fallback','Istwert des Thermostats verwenden');
    renderChoices(humidityPanel,humidityGrid,area.humidity_candidates,selected.humidities[area.id],value=>{if(value)selected.humidities[area.id]=value;else delete selected.humidities[area.id]},`humidity-${area.id}`,'Thermostat-Fallback','Luftfeuchte des Thermostats verwenden');
    renderHeroOrder();renderHeroRight();renderTimerChoices();renderWashdataChoices();renderDeviceGrid();
}
function renderDevices(){showConfigTab('devices',area?.id)}

function renderEntities(){
    devices.classList.add('hidden');
    entities.classList.remove('hidden');
    deviceName.textContent=area.name+' · '+device.name;
    entityGrid.innerHTML='';
    const current=deviceState(device);
    const all=current.mode==='all';
    selectWholeDevice.checked=all;
    selectWholeDevice.onchange=()=>{
        setDeviceState(device.id,{mode:selectWholeDevice.checked?'all':'none',entities:new Set()});
        renderEntities();
    };
    const suggested=device.entities.length>1 && device.entities.find(e=>e.entity_id===device.suggested_entity_id&&!e.excluded);
    const ordered=suggested?[suggested,...device.entities.filter(e=>e!==suggested)]:device.entities;
    let useOnly;
    function updateAction(){
        if(!useOnly)return;
        const state=deviceState(device);
        const only=state.mode==='entities'&&state.entities.size===1&&state.entities.has(suggested.entity_id);
        useOnly.disabled=only;
        useOnly.textContent=only?'Einzige Auswahl':'Nur diese Funktion auswählen';
    }
    for(const e of ordered){
        const row=document.createElement('label');
        row.className='entity';
        row.innerHTML='<input type="checkbox"><span><b>'+esc(e.name)+'</b><span class="sub">'+esc(e.entity_id)+'</span></span>';
        const input=row.querySelector('input');
        input.checked=all||current.entities.has(e.entity_id);
        input.disabled=all;
        input.onchange=()=>{
            const ids=new Set(deviceState(device).entities);
            if(input.checked)ids.add(e.entity_id);else ids.delete(e.entity_id);
            setDeviceState(device.id,{mode:'entities',entities:ids});
            updateAction();
        };
        if(e!==suggested){entityGrid.append(row);continue}
        const panel=document.createElement('div');
        panel.className='device-suggestion';
        const badge=document.createElement('span');
        badge.className='suggestion-label';
        badge.textContent='Empfohlen fürs Dashboard · '+deviceTypeName(e.domain);
        row.querySelector('span').prepend(badge);
        useOnly=document.createElement('button');
        useOnly.id='useSuggestedEntity';
        useOnly.type='button';
        useOnly.className='button';
        useOnly.onclick=()=>{
            setDeviceState(device.id,{mode:'entities',entities:new Set([e.entity_id])});
            renderEntities();
            entityGrid.querySelector('input').focus({preventScroll:true});
        };
        updateAction();
        panel.append(row,useOnly);
        entityGrid.append(panel);
    }
}
function buildSelectionModel(){
    const model={
        version:2, energy_dashboard:{enabled:selected.energyEnabled},
        security_dashboard:{
            enabled:selected.securityEnabled,
            alarm_entity_ids:[...new Set(selected.securityAlarms)],
            camera_entity_ids:[...new Set(selected.securityCameras)],
            contact_entity_ids:[...new Set(selected.securityContacts)]
        },
        weather:selected.weather, thermostat_card_style:selected.thermostatStyle,
        show_room_name:selected.showRoomName, show_room_climate:selected.showRoomClimate, areas:{}
    };
    for(const a of data.areas){
        const cfg={devices:{}};
        const flowMode=selected.flowModes[a.id]||'automatic';
        if(flowMode!=='automatic')cfg.flow_mode=flowMode;
        if(selected.temperatures[a.id])cfg.temperature=selected.temperatures[a.id];
        if(selected.humidities[a.id])cfg.humidity=selected.humidities[a.id];
        if(selected.climates[a.id])cfg.climate=selected.climates[a.id];
        if(selected.thermostatStyles[a.id])cfg.thermostat_card_style=selected.thermostatStyles[a.id];
        cfg.hero_layout={...roomHeroLayout(a),thermostat_card_style:selected.thermostatStyles[a.id]??selected.thermostatStyle};
        const order=normalizedHeroOrder(a).map(e=>e.entity_id);
        if(order.length)cfg.hero_order=order;
        if(a.has_profile_order && originalControls.get(a.id)===JSON.stringify(order))cfg.preserve_profile_order=true;
        const right=(selected.right[a.id]||[]).slice(0,12);
        if(right.length)cfg.hero_right_entities=right;
        const flow=(selected.flows[a.id]||[]).slice(0,3);
        if(flow.length)cfg.flow_entities=flow;
        const timers=[...new Set(selected.timers[a.id]||[])];
        if(timers.length)cfg.timer_entities=timers;
        const washdata=[...new Set(selected.washdata[a.id]||[])];
        if(washdata.length)cfg.washdata_devices=washdata;
        for(const d of a.devices){
            const st=deviceState(d);
            if(d.room_light){
                if(st.mode==='all'||st.entities.has(d.entities[0].entity_id)){
                    (cfg.room_lights??=[]).push(d.entities[0].entity_id);
                }
                continue;
            }
            if(st.mode==='all')cfg.devices[d.id]={mode:'all',entities:[]};
            else if(st.mode==='entities'&&st.entities.size)cfg.devices[d.id]={mode:'entities',entities:[...st.entities]};
        }
        if(cfg.temperature||cfg.humidity||cfg.climate||cfg.thermostat_card_style||cfg.hero_order||
           cfg.hero_right_entities||cfg.flow_entities||cfg.timer_entities||cfg.washdata_devices||
           cfg.room_lights||cfg.flow_mode||Object.keys(cfg.devices).length)model.areas[a.id]=cfg;
    }
    return model;
}
setupConfigTabs();
/*CORE_PAGE_LOAD*/
if(configRoute().searchParams.get('section')==='flow')showCoreSection('flow');
loadCorePage('/api/couchmate/configurator/data',j=>{
if(!Array.isArray(j?.areas))throw new Error('Invalid configuration');
data=j;selected.energyEnabled=j.energy_dashboard?.enabled===true;selected.securityEnabled=j.security_dashboard?.enabled===true;selected.securityAlarms=[...new Set(j.security_dashboard?.alarm_entity_ids||[])];selected.securityCameras=[...new Set(j.security_dashboard?.camera_entity_ids||[])];selected.securityContacts=[...new Set(j.security_dashboard?.contact_entity_ids||[])];selected.weather=j.weather_entity??null;selected.thermostatStyle=j.thermostat_card_style??'full';selected.showRoomName=j.show_room_name??true;selected.showRoomClimate=j.show_room_climate??true;for(const a of data.areas){if(a.temperature_entity)selected.temperatures[a.id]=a.temperature_entity;if(a.humidity_entity)selected.humidities[a.id]=a.humidity_entity;if(a.climate_entity)selected.climates[a.id]=a.climate_entity;const heroLayout=a.hero_layout||{};selected.layouts[a.id]={device_card_style:heroLayout.device_card_style||'bubble',camera_card_style:heroLayout.camera_card_style||'large',media_card_style:heroLayout.media_card_style||'transport'};if(heroLayout.thermostat_card_style)selected.thermostatStyles[a.id]=heroLayout.thermostat_card_style;else if(a.thermostat_card_style)selected.thermostatStyles[a.id]=a.thermostat_card_style;selected.orders[a.id]=a.hero_order||[];selected.right[a.id]=[...new Set(a.hero_right_entities||[])].slice(0,12);selected.flows[a.id]=[...new Set(a.flow_entities||[])].slice(0,3);selected.timers[a.id]=[...new Set(a.timer_entities||[])];selected.washdata[a.id]=[...new Set(a.washdata_devices||[])];selected.flowModes[a.id]=['automatic','custom','hidden'].includes(a.flow_mode)?a.flow_mode:'automatic';for(const d of a.devices){const ids=new Set(d.entities.filter(e=>e.selected).map(e=>e.entity_id));if(d.selection_mode==='all')selected.devices.set(d.id,{mode:'all',entities:new Set()});else if(ids.size)selected.devices.set(d.id,{mode:'entities',entities:ids})}}
for(const room of data.areas){
    if(room.has_profile_order)originalControls.set(room.id,JSON.stringify(normalizedHeroOrder(room).map(e=>e.entity_id)));
}
savedSelection=JSON.stringify(buildSelectionModel());favoriteUI.suggestFavorites.disabled=false;renderAreas();const route=configRoute();if(route.searchParams.get('section')==='flow')renderFlowPage(route.searchParams.get('room'));else showConfigTab(route.searchParams.get('tab')||'rooms',route.searchParams.get('room'));
save.disabled=false;
});
document.querySelectorAll('.nav a[data-core-section]').forEach(link=>{
    if(link.dataset.coreSection==='management')return;
    if(link.dataset.coreSection==='studio'){
        link.onclick=event=>{
            if(data && !event.metaKey && !event.ctrlKey && JSON.stringify(buildSelectionModel())!==savedSelection
               && !confirm('Die Geräteauswahl wurde noch nicht gespeichert. Trotzdem ins TV-Studio wechseln?'))event.preventDefault();
        };
        return;
    }
    link.onclick=event=>{if(!data)return;event.preventDefault();navigateCore(link.dataset.coreSection)};
});
window.addEventListener('popstate',()=>{if(!data)return;const route=configRoute();if(route.searchParams.get('section')==='flow')renderFlowPage(route.searchParams.get('room'));else showConfigTab(route.searchParams.get('tab')||'rooms',route.searchParams.get('room'))});
backAreas.onclick=()=>showConfigTab('rooms',area?.id,true);
backDevices.onclick=()=>showConfigTab('devices',area?.id);
save.onclick=async()=>{
    if(!data || save.disabled)return;
    save.disabled=true;
    save.textContent='Speichert …';
    showToast('', 'Auswahl wird gespeichert','Bitte einen Moment warten.');
    try{
        const model=buildSelectionModel();
        const r=await api('/api/couchmate/configurator/save',{
            method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({selection_model:model})
        });
        const j=await r.json();
        if(!j.success)throw new Error('Unbekannter Speicherfehler');
        for(const room of data.areas){
            const sent=model.areas[room.id];
            if(!sent)continue;
            room.light_suggestions=null;
            if(sent.hero_order){
                room.has_profile_order=true;
                originalControls.set(room.id,JSON.stringify(sent.hero_order));
                sent.preserve_profile_order=true;
            }
        }
        savedSelection=JSON.stringify(model);
        showToast('ok','Auswahl erfolgreich gespeichert',[
            j.area_count+' Räume',j.entity_count+' einzelne Funktionen',j.climate_count+' Thermostate',
            'Wetter '+(j.weather_configured?'fest gewählt':'automatisch')
        ].join(' · '));
    }catch(e){
        showToast('error','Speichern fehlgeschlagen',e.message==='AUTH'?
            'Die Home-Assistant-Anmeldung ist abgelaufen. Bitte Home Assistant neu laden.':e.message);
    }finally{
        save.disabled=false;
        save.textContent='Auswahl speichern';
    }
};
</script></body></html>'''


_COMPANION_HTML = render_page(HTML, "configurator", companion=True)
STUDIO_HTML = render_page(STUDIO_DOCUMENT, "studio")
HTML = render_page(HTML, "configurator")


def companion_html() -> str:
    """The paired Companion renderer has no browser session or admin links."""
    return _COMPANION_HTML
