"""REST API for CouchMate Core Dev Preview."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import re
from collections.abc import Mapping
from datetime import date, datetime
from enum import Enum
from time import monotonic
from typing import Any

from aiohttp import web
import voluptuous as vol

from homeassistant.components import persistent_notification
from homeassistant.components.camera import (
    async_get_image as async_get_camera_image,
    async_request_stream,
)
from homeassistant.components.http import HomeAssistantView
from homeassistant.components.image import async_get_image as async_get_image_entity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event

from .const import CONFIGURATION_MANAGER, DIAGNOSTICS_MANAGER, DOMAIN, PAIRING_MANAGER
from .diagnostics import DiagnosticsManager, SCREENSHOT_MAX_BYTES
from .energy_dashboard import async_energy_dashboard_payload
from .flow import flow_modes_for_selection
from .pairing import PairingManager, PairingStatus
from .room_access import access_fields, client_areas
from .room_entities import (
    _effective_client_entity_ids,
    allowed_entities,
    area_icon_fields,
    entity_area,
    room_attributes,
    supports_light_color,
    valid_room_service_data,
)
from .security_dashboard import (
    ALARM_SERVICES,
    alarm_metadata,
    configured_security_dashboard,
    contact_metadata,
    normalize_security_dashboard,
    validate_alarm_action,
    valid_security_entity,
)
from .storage import async_save_entities
from .washdata import selected_washdata_rooms, washdata_entry_id, washdata_sensor_entity_ids

_LOGGER = logging.getLogger(__name__)
_LIVE_TIMEOUT_SECONDS = 12


def _is_admin(request: web.Request) -> bool:
    return getattr(request.get("hass_user"), "is_admin", False) is True


def _manager(hass: HomeAssistant) -> PairingManager:
    return hass.data[DOMAIN][PAIRING_MANAGER]


def _diagnostics(hass: HomeAssistant) -> DiagnosticsManager:
    return hass.data[DOMAIN][DIAGNOSTICS_MANAGER]


def _profile_hero_configuration(
    profile: dict[str, Any],
) -> tuple[dict[str, list[str]], dict[str, dict[str, str]]]:
    """Return the normalized v1 Hero layout assigned to this client."""
    settings = profile.get("settings", {})
    companion = settings.get("companion", {}) if isinstance(settings, dict) else {}
    if not isinstance(companion, dict):
        return {}, {}

    raw_orders = companion.get("hero_entity_order", {})
    hero_orders = {
        str(area_id): list(dict.fromkeys(
            str(entity_id)
            for entity_id in entity_ids
            if isinstance(entity_id, str) and entity_id
        ))[:3]
        for area_id, entity_ids in raw_orders.items()
        if isinstance(area_id, str) and isinstance(entity_ids, list)
    } if isinstance(raw_orders, dict) else {}

    allowed_styles = {
        "thermostat_card_style": {"ring", "full_vertical", "full", "compact", "hidden"},
        "device_card_style": {"bubble", "tile", "toggle", "icon"},
        "camera_card_style": {"large", "compact"},
        "media_card_style": {"transport", "compact"},
    }
    raw_layouts = companion.get("hero_layouts", {})
    hero_layouts: dict[str, dict[str, str]] = {}
    if isinstance(raw_layouts, dict):
        for area_id, raw_layout in raw_layouts.items():
            if not isinstance(area_id, str) or not isinstance(raw_layout, dict):
                continue
            normalized = {
                key: value
                for key, choices in allowed_styles.items()
                if isinstance((value := raw_layout.get(key)), str)
                and value in choices
            }
            if normalized:
                hero_layouts[area_id] = normalized

    return hero_orders, hero_layouts


def _pairing_response(payload: Mapping[str, Any], status: int = 200) -> web.Response:
    """Return sensitive pairing state without allowing intermediary caching."""
    return web.json_response(
        payload,
        status=status,
        headers={"Cache-Control": "no-store"},
    )


def _json_safe(value: Any) -> Any:
    """Convert Home Assistant values into JSON-safe primitives."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Enum):
        return _json_safe(value.value)
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_json_safe(item) for item in value]
    if hasattr(value, "as_dict"):
        try:
            return _json_safe(value.as_dict())
        except Exception:  # noqa: BLE001
            pass
    return str(value)


def _forecast_rows(raw: Any, limit: int) -> list[dict[str, Any]]:
    """Keep broken provider rows from invalidating the entire client dashboard."""
    rows = []
    if not isinstance(raw, list):
        return rows
    for item in raw:
        if not isinstance(item, Mapping):
            continue
        stamp = item.get("datetime")
        if isinstance(stamp, (datetime, date)):
            stamp = stamp.isoformat()
        if not isinstance(stamp, str) or not stamp:
            continue
        row = {"datetime": stamp}
        if isinstance(item.get("condition"), str):
            row["condition"] = item["condition"]
        for key in ("temperature", "templow", "precipitation_probability"):
            value = item.get(key)
            if isinstance(value, bool):
                continue
            try:
                number = float(value)
            except (TypeError, ValueError, OverflowError):
                continue
            if math.isfinite(number):
                row[key] = number
        rows.append(row)
        if len(rows) == limit:
            break
    return rows


async def _weather_forecasts(hass: HomeAssistant, entity_id: str, features: Any) -> dict[str, list]:
    """Share one bounded forecast for the selected station across full snapshots."""
    runtime = hass.data[DOMAIN]
    # WeatherEntityFeature.FORECAST_DAILY and FORECAST_HOURLY. Older
    # providers without a feature mask continue to request the daily feed.
    mask = features if isinstance(features, int) else 1
    units = getattr(hass.config, "units", None)
    key = (entity_id, mask, getattr(units, "temperature_unit", None))
    cached = runtime.get("weather_forecast_cache")
    if cached and cached["key"] == key and cached["expires"] > monotonic():
        return cached["rows"]

    async def fetch(kind: str, limit: int) -> list:
        try:
            response = await asyncio.wait_for(hass.services.async_call(
                "weather", "get_forecasts", {"type": kind}, blocking=True,
                target={"entity_id": entity_id}, return_response=True,
            ), timeout=4)
            if isinstance(response, Mapping):
                source = response.get(entity_id, response)
                if isinstance(source, Mapping):
                    return _forecast_rows(source.get("forecast"), limit)
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Unable to load %s forecast for %s", kind, entity_id)
        return []

    requests = {}
    if mask & 1:
        requests["forecast"] = fetch("daily", 7)
    if mask & 2:
        requests["hourly"] = fetch("hourly", 24)
    rows = {"forecast": [], "hourly": []}
    # Keep both feeds within a single timeout window on a slow station.
    if requests:
        rows.update(zip(requests, await asyncio.gather(*requests.values())))
    lifetime = 900 if all(rows[field] for field in requests) else 60
    runtime["weather_forecast_cache"] = {"key": key, "expires": monotonic() + lifetime, "rows": rows}
    return rows


def _entity_payload(hass: HomeAssistant, entity_id: str) -> dict[str, Any] | None:
    """Build one robust client entity payload from current registries and state."""
    state = hass.states.get(entity_id)
    if state is None:
        return None

    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    area_reg = ar.async_get(hass)
    entry = ent_reg.async_get(entity_id)
    device = dev_reg.async_get(entry.device_id) if entry and entry.device_id else None
    area_id = entity_area(hass, entity_id, entry, device)
    area = area_reg.async_get_area(area_id) if area_id else None

    name = None
    if entry:
        name = entry.name or entry.original_name
    if not name:
        name = state.attributes.get("friendly_name")

    return {
        "entity_id": entity_id,
        "state": state.state,
        "attributes": _json_safe(dict(state.attributes)),
        "last_changed": state.last_changed.isoformat(),
        "last_updated": state.last_updated.isoformat(),
        "area_id": area_id,
        "area_name": area.name if area else None,
        "device_id": entry.device_id if entry else None,
        "device_name": (device.name_by_user or device.name) if device else None,
        "name": name,
        "icon": (entry.icon or entry.original_icon) if entry else None,
        "device_class": entry.device_class if entry else None,
        "unit_of_measurement": entry.unit_of_measurement if entry else None,
    }


def _washdata_appliance_payloads(
    hass: HomeAssistant,
    exposed_entity_ids: set[str],
    full_device_ids: list[str],
) -> list[dict[str, Any]]:
    """Describe selected WashData appliances with rename-safe sensor roles."""
    selection_model = hass.data.get(DOMAIN, {}).get("selection_model", {})
    room_by_device = selected_washdata_rooms(selection_model)
    device_registry = dr.async_get(hass)
    entity_registry = er.async_get(hass)
    area_registry = ar.async_get(hass)
    result = []
    for device_id in sorted(set(room_by_device) | set(full_device_ids)):
        device = device_registry.async_get(device_id)
        if device is None or washdata_entry_id(device) is None:
            continue
        area_id = room_by_device.get(device_id) or device.area_id
        area = area_registry.async_get_area(area_id) if area_id else None
        if area is None:
            continue
        sensors = {
            key: entity_id
            for key, entity_id in washdata_sensor_entity_ids(device, entity_registry).items()
            if entity_id in exposed_entity_ids
        }
        if not sensors:
            continue
        result.append({
            "device_id": device_id,
            "name": device.name_by_user or device.name or device_id,
            "area_id": area_id,
            "area_name": area.name,
            "sensor_entity_ids": sensors,
        })
    return sorted(result, key=lambda item: (item["area_name"].casefold(), item["name"].casefold()))


def _resolved_room_climate_ids(
    hass: HomeAssistant,
    effective_entity_ids: list[str],
) -> dict[str, str]:
    """Resolve one controllable thermostat per room without guessing.

    An explicitly configured climate source always wins.  Otherwise a room
    receives a fallback only when exactly one exposed, available climate
    entity belongs to it.
    """
    configured = {
        str(area_id): str(entity_id)
        for area_id, entity_id in dict(
            hass.data.get(DOMAIN, {}).get("room_climates", {})
        ).items()
        if area_id and entity_id and hass.states.get(str(entity_id)) is not None
    }
    candidates: dict[str, list[str]] = {}

    for entity_id in effective_entity_ids:
        if not entity_id.startswith("climate."):
            continue
        state = hass.states.get(entity_id)
        if state is None or state.state in ("unknown", "unavailable"):
            continue
        payload = _entity_payload(hass, entity_id)
        area_id = payload.get("area_id") if payload else None
        if area_id:
            candidates.setdefault(str(area_id), []).append(entity_id)

    for area_id, entity_ids in candidates.items():
        unique_ids = list(dict.fromkeys(entity_ids))
        if area_id not in configured and len(unique_ids) == 1:
            configured[area_id] = unique_ids[0]

    return configured


class CouchMateEntitiesView(HomeAssistantView):
    url = "/api/couchmate/entities"
    name = "api:couchmate:entities"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        if not _is_admin(request):
            return web.json_response({"error": "admin_required"}, status=403)
        hass = request.app["hass"]
        if DOMAIN not in hass.data:
            return web.json_response({"error": "CouchMate Core Dev Preview not configured"}, status=400)
        selected = list(hass.data[DOMAIN].get("entities", []))
        detailed_entities: list[dict[str, Any]] = []
        skipped: list[str] = []
        for entity_id in selected:
            try:
                payload = _entity_payload(hass, entity_id)
                if payload is None:
                    skipped.append(entity_id)
                    continue
                detailed_entities.append(payload)
            except Exception as err:  # noqa: BLE001
                _LOGGER.exception("Unable to serialize CouchMate entity %s", entity_id)
                skipped.append(f"{entity_id}: {err}")

        return web.json_response(
            {"entities": detailed_entities, "count": len(detailed_entities), "skipped": skipped},
            headers={"Cache-Control": "no-store, no-cache, must-revalidate", "Pragma": "no-cache"},
        )

    async def post(self, request: web.Request) -> web.Response:
        if not _is_admin(request):
            return web.json_response({"error": "admin_required"}, status=403)
        hass = request.app["hass"]
        try:
            data = vol.Schema({vol.Required("entities"): [str]})(await request.json())
        except (ValueError, vol.Invalid) as err:
            return web.json_response({"error": f"Invalid data: {err}"}, status=400)
        valid = [entity_id for entity_id in data["entities"] if hass.states.get(entity_id)]
        hass.data[DOMAIN]["entities"] = valid
        await async_save_entities(hass, {"entities": valid})
        return web.json_response({"success": True, "entities": valid, "count": len(valid)})


class CouchMateInfoView(HomeAssistantView):
    url = "/api/couchmate/info"
    name = "api:couchmate:info"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        if not _is_admin(request):
            return web.json_response({"error": "admin_required"}, status=403)
        hass = request.app["hass"]
        return web.json_response({
            "integration": "CouchMate Core Dev Preview",
            "version": "1.4.0-beta.27",
            "domain": DOMAIN,
            "filtered_entities_count": len(hass.data.get(DOMAIN, {}).get("entities", [])),
            "pairing": True,
            "status": "active",
        })


class PairingCreateView(HomeAssistantView):
    url = "/api/couchmate/pairing/create"
    name = "api:couchmate:pairing:create"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        hass = request.app["hass"]
        if DOMAIN not in hass.data:
            return _pairing_response({"error": "not_configured"}, status=503)
        try:
            data = await request.json()
        except Exception:
            data = {}
        capabilities = data.get("capabilities", [])
        if not isinstance(capabilities, list):
            capabilities = []
        session = _manager(hass).create_session(
            str(data.get("device_name", "Apple TV")),
            capabilities=[str(item) for item in capabilities],
        )
        requested_rights = []
        if "configuration:write" in session.capabilities:
            requested_rights.append("Layout im zugewiesenen Profil ändern")
        if "dashboard:write" in session.capabilities:
            requested_rights.append("Dashboard-Kacheln im zugewiesenen Profil anordnen")
        if "backgrounds:write" in session.capabilities:
            requested_rights.append("Raumbilder hochladen und entfernen")
        rights_notice = (
            " Angefragte Rechte: **" + ", ".join(requested_rights) + "**."
            if requested_rights
            else ""
        )
        persistent_notification.async_create(
            hass,
            f"Ein Gerät namens **{session.device_name}** möchte sich mit CouchMate verbinden. "
            f"Kopplungscode: **{session.code}**.{rights_notice} Öffne in der Sidebar "
            "**CouchMate Core Dev Preview → Apple TVs & Design**, oder bestätige ihn "
            f"über den Dienst `{DOMAIN}.approve_pairing`.",
            title="CouchMate Core Dev Preview – Kopplungsanfrage",
            notification_id=f"{DOMAIN}_pairing_{session.session_id}",
        )
        return _pairing_response(session.public_dict())


class PairingStatusView(HomeAssistantView):
    url = "/api/couchmate/pairing/status"
    name = "api:couchmate:pairing:status"
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        session_id = request.query.get("session_id", "")
        session = _manager(request.app["hass"]).get_by_session_id(session_id)
        if not session:
            return _pairing_response({"error": "session_not_found"}, status=404)
        payload = session.public_dict()
        if session.status == PairingStatus.APPROVED:
            payload["exchange_token"] = session.exchange_token
        return _pairing_response(payload)


class PairingApproveView(HomeAssistantView):
    url = "/api/couchmate/pairing/approve"
    name = "api:couchmate:pairing:approve"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        if not _is_admin(request):
            return _pairing_response({"error": "admin_required"}, status=403)
        data = await request.json()
        manager = _manager(request.app["hass"])
        code = str(data.get("code", ""))
        pending = manager.get_by_code(code)
        if not pending:
            return _pairing_response({"error": "code_not_found"}, status=404)
        session = manager.approve(code)
        return _pairing_response(session.public_dict())


class PairingExchangeView(HomeAssistantView):
    url = "/api/couchmate/pairing/exchange"
    name = "api:couchmate:pairing:exchange"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        data = await request.json()
        credentials = await _manager(request.app["hass"]).async_exchange(
            str(data.get("session_id", "")), str(data.get("exchange_token", ""))
        )
        if not credentials:
            return _pairing_response({"error": "exchange_denied"}, status=403)
        return _pairing_response(credentials)


async def _client_id_from_request(request: web.Request) -> str | None:
    """Validate a CouchMate client bearer token."""
    authorization = request.headers.get("Authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    hass = request.app["hass"]
    manager = hass.data.get(DOMAIN, {}).get(PAIRING_MANAGER)
    if manager is None:
        return None
    client_id = await manager.async_validate_client_token(token)
    return client_id if hass.data.get(DOMAIN, {}).get(PAIRING_MANAGER) is manager else None


def _still_paired(hass: HomeAssistant, client_id: str) -> bool:
    """A revoked client has no assignment. Never give it the default profile."""
    manager = hass.data.get(DOMAIN, {}).get(PAIRING_MANAGER)
    return manager is not None and manager.client_info(client_id) is not None


class PairingCancelView(HomeAssistantView):
    url = "/api/couchmate/pairing/cancel"
    name = "api:couchmate:pairing:cancel"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        try:
            data = await request.json()
        except Exception:
            data = {}
        session = _manager(request.app["hass"]).cancel(
            str(data.get("session_id", ""))
        )
        if not session:
            return _pairing_response({"error": "session_not_found"}, status=404)
        persistent_notification.async_dismiss(
            request.app["hass"], f"{DOMAIN}_pairing_{session.session_id}"
        )
        return _pairing_response(session.public_dict())


class CouchMateClientInfoView(HomeAssistantView):
    url = "/api/couchmate/client/info"
    name = "api:couchmate:client:info"
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        client_id = await _client_id_from_request(request)
        if client_id is None:
            return web.json_response({"error": "unauthorized"}, status=401)
        hass = request.app["hass"]
        areas = client_areas(hass, client_id)
        count = (len(hass.data.get(DOMAIN, {}).get("entities", [])) if areas is None
                 else len(allowed_entities(hass, areas, client_id)))
        return web.json_response({
            "client_id": client_id,
            "integration": "CouchMate Core Dev Preview",
            "version": "1.4.0-beta.27",
            "status": "active",
            "entities_count": count,
        }, headers={"Cache-Control": "no-store"})


def _live_revision(
    hass: HomeAssistant, access: dict, profile: dict, entity_ids: list[str]
) -> str:
    """Fingerprint only this client's visible state, including attribute changes."""
    states = []
    for eid in sorted(entity_ids):
        state = hass.states.get(eid)
        states.append((eid, state.state, state.last_updated.isoformat()) if state else (eid, None, None))
    payload = (access, profile.get("revision"), states)
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


async def _async_wait_for_entities(hass: HomeAssistant, entity_ids: list[str]) -> None:
    """Register synchronously after comparing revisions. Never forward raw events."""
    wake = asyncio.Event()
    waiters = hass.data[DOMAIN].setdefault("live_waiters", set())

    @callback
    def changed(_event):
        wake.set()

    unsubscribe = async_track_state_change_event(hass, entity_ids, changed) if entity_ids else None
    waiters.add(wake)
    try:
        await asyncio.wait_for(wake.wait(), timeout=_LIVE_TIMEOUT_SECONDS)
    except asyncio.TimeoutError:
        pass
    finally:
        waiters.discard(wake)
        if unsubscribe is not None:
            unsubscribe()


class CouchMateClientEntitiesView(HomeAssistantView):
    url = "/api/couchmate/client/entities"
    name = "api:couchmate:client:entities"
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        hass = request.app["hass"]
        runtime = hass.data.get(DOMAIN)
        query = getattr(request, "query", {})
        live = query.get("live") == "1"
        since = query.get("since") if live else None
        live_fields = {}
        while True:
            # Validate the bearer and its linked HA account again after a wait.
            client_id = await _client_id_from_request(request)
            if runtime is not hass.data.get(DOMAIN):
                return web.json_response({"error": "access_changed"}, status=403)
            if client_id is None:
                return web.json_response({"error": "unauthorized"}, status=401)
            if since is not None and not re.fullmatch(r"[a-f0-9]{64}", since):
                return web.json_response({"error": "invalid_since"}, status=400)
            access = access_fields(hass, client_id)
            areas = client_areas(hass, client_id)
            scope = None if areas is None else allowed_entities(hass, areas, client_id)
            effective_selected = _effective_client_entity_ids(hass) if scope is None else list(scope)
            manager = runtime.get(CONFIGURATION_MANAGER)
            profile = manager.client_snapshot(client_id)["profile"] if manager is not None else {}
            if not live:
                break
            revision = _live_revision(hass, access, profile, effective_selected)
            if since != revision:
                live_fields["live_revision"] = revision
                break
            # A matching cursor can wait only once. Even a timeout returns a
            # fresh snapshot, with new grants and registry assignments applied.
            await _async_wait_for_entities(hass, effective_selected)
            if runtime is not hass.data.get(DOMAIN):
                return web.json_response({"error": "access_changed"}, status=403)
            since = None

        selection_generation = runtime.get("energy_dashboard_generation", 0)
        selected = list(hass.data.get(DOMAIN, {}).get("entities", []))
        explicit_entity_ids = list(hass.data.get(DOMAIN, {}).get("explicit_entities", []))
        full_device_ids = list(hass.data.get(DOMAIN, {}).get("devices", []))
        room_temperature_ids = dict(hass.data.get(DOMAIN, {}).get("room_temperatures", {}))
        room_humidity_ids = dict(hass.data.get(DOMAIN, {}).get("room_humidities", {}))
        selection_model = dict(hass.data.get(DOMAIN, {}).get("selection_model", {}))
        if scope is not None:
            selection_model["areas"] = {
                area_id: room for area_id, room in selection_model.get("areas", {}).items()
                if area_id in areas
            }
            selection_model.pop("security_dashboard", None)
        thermostat_card_style = selection_model.get("thermostat_card_style", "full")
        if thermostat_card_style not in ("ring", "full_vertical", "full", "compact", "hidden"):
            thermostat_card_style = "full"
        show_room_name = selection_model.get("show_room_name", True)
        if not isinstance(show_room_name, bool):
            show_room_name = True
        show_room_climate = selection_model.get("show_room_climate", True)
        if not isinstance(show_room_climate, bool):
            show_room_climate = True
        room_thermostat_card_styles = {
            str(area_id): str(area_cfg["thermostat_card_style"])
            for area_id, area_cfg in dict(selection_model.get("areas", {})).items()
            if isinstance(area_cfg, dict)
            and area_cfg.get("thermostat_card_style")
            in ("ring", "full_vertical", "full", "compact", "hidden")
        }
        hero_entity_order = {
            str(area_id): [str(entity_id) for entity_id in area_cfg.get("hero_order", [])]
            for area_id, area_cfg in dict(selection_model.get("areas", {})).items()
            if isinstance(area_cfg, dict) and isinstance(area_cfg.get("hero_order"), list)
        }
        hero_right_entity_order = {
            str(area_id): list(area_cfg["hero_right_entities"])
            for area_id, area_cfg in dict(selection_model.get("areas", {})).items()
            if isinstance(area_cfg, dict) and isinstance(area_cfg.get("hero_right_entities"), list)
        }
        flow_entity_order = {
            str(area_id): [
                str(entity_id)
                for entity_id in area_cfg.get("flow_entities", [])[:3]
            ]
            for area_id, area_cfg in dict(selection_model.get("areas", {})).items()
            if isinstance(area_cfg, dict)
            and isinstance(area_cfg.get("flow_entities"), list)
        }
        profile_hero_order, hero_layouts = _profile_hero_configuration(profile)
        # A profile can override just one room. Even [] is an explicit choice.
        hero_entity_order.update(profile_hero_order)
        room_climate_ids = _resolved_room_climate_ids(hass, effective_selected)
        if scope is not None:
            # Keep entity references out of *all* metadata maps, even when
            # stale profile overrides or renamed devices cross room boundaries.
            def scoped_orders(orders):
                return {
                    area: [eid for eid in ids if isinstance(eid, str) and scope.get(eid) == area]
                    for area, ids in orders.items() if area in areas
                }

            def scoped_sources(sources):
                return {area: eid for area, eid in sources.items() if scope.get(eid) == area}

            hero_entity_order = scoped_orders(hero_entity_order)
            hero_right_entity_order = scoped_orders(hero_right_entity_order)
            flow_entity_order = scoped_orders(flow_entity_order)
            hero_layouts = {area: layout for area, layout in hero_layouts.items() if area in areas}
            room_temperature_ids = scoped_sources(room_temperature_ids)
            room_humidity_ids = scoped_sources(room_humidity_ids)
            room_climate_ids = scoped_sources(room_climate_ids)
            selected = [eid for eid in selected if eid in scope]
        entities: list[dict[str, Any]] = []
        skipped: list[str] = []

        for entity_id in effective_selected:
            try:
                payload = _entity_payload(hass, entity_id)
                if payload is None:
                    skipped.append(entity_id)
                    continue
                if scope is not None:
                    payload["attributes"] = room_attributes(entity_id, payload["attributes"])
                    # A device may have entities spread across several rooms.
                    # Never grant sibling access or disclose a foreign device.
                    device_id = payload["device_id"]
                    device = dr.async_get(hass).async_get(device_id) if device_id else None
                    if device is not None and device.area_id and device.area_id != scope[entity_id]:
                        payload["device_id"] = payload["device_name"] = None
                if entity_id.startswith(("camera.", "image.")):
                    # The paired-client boundary has its own snapshot proxy.
                    # Never leak Home Assistant's rotating image access token
                    # or a signed entity_picture URL into client state/logs.
                    payload["attributes"].pop("access_token", None)
                    payload["attributes"].pop("entity_picture", None)
                if entity_id.startswith("alarm_control_panel."):
                    # An alarm integration may add arbitrary state attributes.
                    # Only the UI metadata is needed by a paired client.
                    payload["attributes"] = {
                        key: payload["attributes"][key]
                        for key in ("supported_features", "code_format", "code_arm_required")
                        if key in payload["attributes"]
                    }
                entities.append(payload)
            except Exception as err:  # noqa: BLE001
                _LOGGER.exception("Unable to serialize CouchMate client entity %s", entity_id)
                skipped.append(entity_id if scope is not None else f"{entity_id}: {err}")

        washdata_appliances = _washdata_appliance_payloads(
            hass,
            {entity["entity_id"] for entity in entities},
            full_device_ids,
        )
        if scope is not None:
            washdata_appliances = [
                appliance for appliance in washdata_appliances
                if appliance["area_id"] in areas
                and all(scope.get(eid) == appliance["area_id"]
                        for eid in appliance["sensor_entity_ids"].values())
            ]
            # An allowed entity never implies all entities of its device.
            full_device_ids = []
            explicit_entity_ids = [entity["entity_id"] for entity in entities]
        security_selection = normalize_security_dashboard(
            selection_model.get("security_dashboard"), er.async_get(hass), hass.states
        )
        security_entities = {entity["entity_id"]: entity for entity in entities}
        security_dashboard = {
            "enabled": security_selection["enabled"],
            "alarms": [
                alarm_metadata(security_entities[entity_id])
                for entity_id in security_selection["alarm_entity_ids"]
                if entity_id in security_entities
            ] if security_selection["enabled"] else [],
            "camera_entity_ids": [
                entity_id for entity_id in security_selection["camera_entity_ids"]
                if entity_id in security_entities
            ] if security_selection["enabled"] else [],
            "contacts": [
                contact_metadata(security_entities[entity_id])
                for entity_id in security_selection["contact_entity_ids"]
                if entity_id in security_entities
            ] if security_selection["enabled"] else [],
        }
        explicit_entity_ids = list(dict.fromkeys([
            *explicit_entity_ids,
            *(
                entity_id
                for appliance in washdata_appliances
                if appliance["device_id"] not in full_device_ids
                for entity_id in appliance["sensor_entity_ids"].values()
            ),
        ]))
        # Clients build rooms from `entities`, not just the `areas` list.
        # Tell them which sources came solely from the optional dashboard so
        # an area-assigned door camera does not create an ordinary room card.
        from . import _resolve_filter
        regular_entity_ids = _resolve_filter(
            hass,
            areas=list(hass.data[DOMAIN].get("areas", [])),
            devices=full_device_ids,
            entities=list(hass.data[DOMAIN].get("explicit_entities", [])),
            excluded_entities=list(hass.data[DOMAIN].get("excluded_entities", [])),
        )
        security_only_entity_ids = (
            {
                entity_id
                for field in ("alarm_entity_ids", "camera_entity_ids", "contact_entity_ids")
                for entity_id in security_selection[field]
                if entity_id in security_entities
            }
            - regular_entity_ids
        )

        # Send the exact Home Assistant areas that belong to the exposed
        # entities. This guarantees that an individually selected entity
        # creates its room in CouchMate without exposing every other entity
        # from that area.
        areas_by_id: dict[str, dict[str, str]] = {}
        for entity in entities:
            if entity["entity_id"] in security_only_entity_ids:
                continue
            area_id = entity.get("area_id")
            area_name = entity.get("area_name")
            if area_id and area_name and area_id not in areas_by_id:
                entry = ar.async_get(hass).async_get_area(area_id)
                areas_by_id[area_id] = {"id": area_id, "name": area_name, **area_icon_fields(entry)}

        room_temperatures: dict[str, dict[str, Any]] = {}
        entities_by_id = {item["entity_id"]: item for item in entities}
        for area_id, entity_id in room_temperature_ids.items():
            payload = entities_by_id.get(entity_id)
            if payload is None:
                continue
            room_temperatures[area_id] = {
                "area_id": area_id,
                "area_name": payload.get("area_name"),
                "entity_id": entity_id,
                "state": payload.get("state"),
                "unit_of_measurement": payload.get("unit_of_measurement")
                    or payload.get("attributes", {}).get("unit_of_measurement"),
                "name": payload.get("name"),
            }

        # A room thermostat is the fallback climate source for each value that
        # has no dedicated sensor selection. The thermostat itself remains in
        # the entity list so the client can render it as a real control.
        for area_id, entity_id in room_climate_ids.items():
            if area_id in room_temperatures:
                continue
            payload = entities_by_id.get(entity_id)
            current_temperature = (
                payload.get("attributes", {}).get("current_temperature")
                if payload is not None
                else None
            )
            if payload is None or current_temperature is None:
                continue
            room_temperatures[area_id] = {
                "area_id": area_id,
                "area_name": payload.get("area_name"),
                "entity_id": entity_id,
                "state": str(current_temperature),
                "unit_of_measurement": payload.get("attributes", {}).get("temperature_unit")
                    or hass.config.units.temperature_unit,
                "name": payload.get("name"),
            }

        room_humidities: dict[str, dict[str, Any]] = {}
        for area_id, entity_id in room_humidity_ids.items():
            payload = entities_by_id.get(entity_id)
            if payload is None:
                continue
            room_humidities[area_id] = {
                "area_id": area_id,
                "area_name": payload.get("area_name"),
                "entity_id": entity_id,
                "state": payload.get("state"),
                "unit_of_measurement": payload.get("unit_of_measurement")
                    or payload.get("attributes", {}).get("unit_of_measurement"),
                "name": payload.get("name"),
            }

        for area_id, entity_id in room_climate_ids.items():
            if area_id in room_humidities:
                continue
            payload = entities_by_id.get(entity_id)
            attributes = payload.get("attributes", {}) if payload is not None else {}
            current_humidity = attributes.get("current_humidity", attributes.get("humidity"))
            if payload is None or current_humidity is None:
                continue
            room_humidities[area_id] = {
                "area_id": area_id,
                "area_name": payload.get("area_name"),
                "entity_id": entity_id,
                "state": str(current_humidity),
                "unit_of_measurement": "%",
                "name": payload.get("name"),
            }

        weather: dict[str, Any] | None = None
        configured_weather_entity = hass.data.get(DOMAIN, {}).get("weather_entity")
        weather_entity_ids = (
            [str(configured_weather_entity)]
            if configured_weather_entity
            else [entity_id for entity_id in selected if entity_id.startswith("weather.")]
        )
        if scope is not None:
            weather_entity_ids = []
        elif not weather_entity_ids:
            weather_entity_ids = [state.entity_id for state in hass.states.async_all("weather") if state.state not in ("unknown", "unavailable")]

        if weather_entity_ids:
            weather_entity_id = weather_entity_ids[0]
            weather_state = hass.states.get(weather_entity_id)
            if weather_state is not None:
                weather = {
                    "entity_id": weather_entity_id,
                    "state": weather_state.state,
                    "attributes": _json_safe(dict(weather_state.attributes)),
                    "forecast": [],
                    "hourly": [],
                }
                # The editor needs the current temperature. Keep the forecast
                # service out of the frequent live state requests.
                if not live:
                    weather.update(await _weather_forecasts(
                        hass, weather_entity_id, weather_state.attributes.get("supported_features"),
                    ))

        screenshot_request = None
        energy_dashboard = {"enabled": False}
        if scope is None:
            energy_dashboard = await async_energy_dashboard_payload(hass, selection_model)
            # Weather and energy lookups can yield while an admin changes access.
            if (runtime is not hass.data.get(DOMAIN)
                    or selection_generation != runtime.get("energy_dashboard_generation", 0)
                    or configured_weather_entity != runtime.get("weather_entity")
                    or not _still_paired(hass, client_id) or access != access_fields(hass, client_id)):
                return web.json_response({"error": "access_changed"}, status=403)
            screenshot_request = _diagnostics(hass).pending_for_target(client_id)
            if screenshot_request and not _is_screenshot_controller(hass, screenshot_request.requester_client_id):
                screenshot_request = None

        return web.json_response(
            {
                **access,
                **live_fields,
                "client_id": client_id,
                "weather": weather,
                "entities": entities,
                "washdata_appliances": washdata_appliances,
                "energy_dashboard": energy_dashboard,
                "security_dashboard": security_dashboard,
                "security_only_entity_ids": sorted(security_only_entity_ids),
                "areas": sorted(areas_by_id.values(), key=lambda item: item["name"].casefold()),
                "room_temperature_entity_ids": room_temperature_ids,
                "room_temperatures": room_temperatures,
                "room_humidity_entity_ids": room_humidity_ids,
                "room_humidities": room_humidities,
                "room_climate_entity_ids": room_climate_ids,
                "hero_entity_order": hero_entity_order,
                "hero_right_entity_order": hero_right_entity_order,
                "flow_entity_order": flow_entity_order,
                "flow_modes": flow_modes_for_selection(selection_model),
                "hero_layout_version": 1,
                "hero_layouts": hero_layouts,
                "thermostat_card_style": thermostat_card_style,
                "room_thermostat_card_styles": room_thermostat_card_styles,
                "show_room_name": show_room_name,
                "show_room_climate": show_room_climate,
                "diagnostic_screenshot_request": (
                    screenshot_request.metadata() if screenshot_request else None
                ),
                # Selection model v2 metadata. Clients must use this as the
                # authoritative whitelist: exact entity ids are rendered exactly,
                # while sibling entities are allowed only for devices explicitly
                # selected in mode "all".
                "selection_model_version": 2,
                "explicit_entity_ids": explicit_entity_ids,
                "full_device_ids": full_device_ids,
                "count": len(entities),
                "selected_count": len(selected),
                "effective_selected_count": len(effective_selected),
                "skipped": skipped,
            },
            headers={"Cache-Control": "no-store, no-cache, must-revalidate", "Pragma": "no-cache"},
        )


def _client_entities(hass: HomeAssistant, client_id: str) -> set[str]:
    areas = client_areas(hass, client_id)
    if areas is not None:
        return set(allowed_entities(hass, areas, client_id))
    return set(_effective_client_entity_ids(hass))


class CouchMateClientSnapshotView(HomeAssistantView):
    """Serve one selected Home Assistant camera/image to a paired client."""

    url = "/api/couchmate/client/snapshot/{entity_id}"
    name = "api:couchmate:client:snapshot"
    requires_auth = False

    async def get(self, request: web.Request, entity_id: str) -> web.Response:
        client_id = await _client_id_from_request(request)
        if client_id is None:
            return web.json_response({"error": "unauthorized"}, status=401)

        hass = request.app["hass"]
        entity_domain = entity_id.split(".", 1)[0]
        if entity_domain not in {"camera", "image"}:
            return web.json_response({"error": "invalid_image_entity"}, status=400)
        if entity_id not in _client_entities(hass, client_id):
            return web.json_response({"error": "entity_not_selected"}, status=403)
        entry = er.async_get(hass).async_get(entity_id)
        if entry is not None and entry.disabled:
            return web.json_response({"error": "entity_not_found"}, status=404)
        if hass.states.get(entity_id) is None:
            return web.json_response({"error": "entity_not_found"}, status=404)

        try:
            if entity_domain == "camera":
                image = await async_get_camera_image(
                    hass,
                    entity_id,
                    timeout=10,
                    width=1280,
                    height=720,
                )
            else:
                image = await async_get_image_entity(
                    hass,
                    entity_id,
                    timeout=10,
                )
        except (HomeAssistantError, TimeoutError, ValueError, KeyError) as err:
            _LOGGER.warning(
                "Unable to load camera snapshot %s for CouchMate client %s: %s",
                entity_id,
                client_id,
                err,
            )
            return web.json_response(
                {"error": "snapshot_unavailable"},
                status=502,
                headers={"Cache-Control": "no-store"},
            )

        if not _still_paired(hass, client_id) or entity_id not in _client_entities(hass, client_id):
            return web.json_response({"error": "entity_not_selected"}, status=403)
        return web.Response(
            body=image.content,
            content_type=image.content_type,
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate",
                "Pragma": "no-cache",
            },
        )


class CouchMateClientStreamView(HomeAssistantView):
    """Start one selected camera's tokenized Home Assistant HLS stream."""

    url = "/api/couchmate/client/stream/{entity_id}"
    name = "api:couchmate:client:stream"
    requires_auth = False

    async def post(self, request: web.Request, entity_id: str) -> web.Response:
        client_id = await _client_id_from_request(request)
        if client_id is None:
            return web.json_response({"error": "unauthorized"}, status=401)

        hass = request.app["hass"]
        if not entity_id.startswith("camera."):
            return web.json_response({"error": "invalid_camera"}, status=400)
        # HLS segments use a separate HA bearer URL. Only snapshots can
        # enforce the current profile on every fetch.
        if client_areas(hass, client_id) is not None or entity_id not in _client_entities(hass, client_id):
            return web.json_response({"error": "entity_not_selected"}, status=403)
        entry = er.async_get(hass).async_get(entity_id)
        if entry is not None and entry.disabled:
            return web.json_response({"error": "entity_not_found"}, status=404)
        if hass.states.get(entity_id) is None:
            return web.json_response({"error": "entity_not_found"}, status=404)

        try:
            stream_url = await async_request_stream(hass, entity_id, "hls")
        except (HomeAssistantError, TimeoutError, ValueError, KeyError) as err:
            _LOGGER.warning(
                "Unable to start camera stream %s for CouchMate client %s: %s",
                entity_id,
                client_id,
                err,
            )
            return web.json_response(
                {"error": "stream_unavailable"},
                status=422,
                headers={"Cache-Control": "no-store"},
            )

        if (not _still_paired(hass, client_id) or client_areas(hass, client_id) is not None
                or entity_id not in _client_entities(hass, client_id)):
            return web.json_response({"error": "entity_not_selected"}, status=403)
        return web.json_response(
            {
                "entity_id": entity_id,
                "url": stream_url,
                "content_type": "application/vnd.apple.mpegurl",
            },
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate",
                "Pragma": "no-cache",
            },
        )


_ALLOWED_SERVICES: dict[str, set[str]] = {
    "light": {"turn_on", "turn_off", "toggle"},
    "switch": {"turn_on", "turn_off", "toggle"},
    "media_player": {
        "media_play_pause",
        "media_play",
        "media_pause",
        "turn_on",
        "turn_off",
        "volume_up",
        "volume_down",
        "volume_set",
        "volume_mute",
    },
    "climate": {"turn_on", "turn_off", "set_temperature", "set_hvac_mode"},
    "cover": {"open_cover", "close_cover", "stop_cover", "set_cover_position"},
    "scene": {"turn_on"},
    "script": {"turn_on"},
    "timer": {"start", "pause", "cancel", "finish", "change"},
    "alarm_control_panel": set(ALARM_SERVICES),
}


def _validated_timer_service_data(service: str, data: dict[str, Any]) -> dict[str, Any] | None:
    """Accept only the documented timer duration argument for paired clients."""
    if set(data) - {"duration"}:
        return None
    if service not in {"start", "change"}:
        return {} if not data else None
    if "duration" not in data:
        return {} if service == "start" else None

    raw = data["duration"]
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        seconds = raw
    elif isinstance(raw, float):
        if not math.isfinite(raw) or not raw.is_integer():
            return None
        seconds = int(raw)
    elif isinstance(raw, str):
        value = raw.strip()
        if re.fullmatch(r"-?[0-9]{1,8}", value):
            seconds = int(value)
        else:
            match = re.fullmatch(r"(-?)(\d{1,4}):(\d{2}):(\d{2})", value)
            if match is None or int(match[3]) >= 60 or int(match[4]) >= 60:
                return None
            seconds = (int(match[2]) * 3600 + int(match[3]) * 60 + int(match[4]))
            if match[1]:
                seconds = -seconds
    else:
        return None

    if seconds == 0 or abs(seconds) > 2_678_400 or (service == "start" and seconds < 0):
        return None
    return {"duration": seconds}


class CouchMateClientServiceView(HomeAssistantView):
    url = "/api/couchmate/client/service"
    name = "api:couchmate:client:service"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        client_id = await _client_id_from_request(request)
        if client_id is None:
            return web.json_response({"error": "unauthorized"}, status=401)

        hass = request.app["hass"]
        try:
            payload = await request.json()
            domain = str(payload.get("domain", "")).strip()
            service = str(payload.get("service", "")).strip()
            entity_ids = [str(item) for item in payload.get("entity_ids", [])]
            service_data = dict(payload.get("data", {}) or {})
        except (ValueError, TypeError, AttributeError):
            return web.json_response({"error": "invalid_json"}, status=400)

        if not _still_paired(hass, client_id):
            return web.json_response({"error": "unauthorized"}, status=401)
        if service not in _ALLOWED_SERVICES.get(domain, set()):
            return web.json_response({"error": "service_not_allowed"}, status=403)
        if domain == "timer":
            validated_data = _validated_timer_service_data(service, service_data)
            if validated_data is None:
                return web.json_response({"error": "invalid_timer_data"}, status=400)
            service_data = validated_data
        if not entity_ids:
            return web.json_response({"error": "missing_entity_ids"}, status=400)

        restricted = client_areas(hass, client_id) is not None
        color_change = domain == "light" and "hs_color" in service_data
        if (restricted or color_change) and not valid_room_service_data(domain, service, service_data):
            return web.json_response({"error": "service_not_allowed"}, status=403)

        if domain == "alarm_control_panel":
            # The regular room/device whitelist is not sufficient for a
            # security-sensitive action. A panel must be explicitly enabled
            # in the security dashboard, and calls always target one panel.
            selection = configured_security_dashboard(
                hass.data.get(DOMAIN, {}).get("selection_model", {})
            )
            if (
                not selection["enabled"]
                or len(entity_ids) != 1
                or entity_ids[0] not in selection["alarm_entity_ids"]
            ):
                return web.json_response({"error": "alarm_not_selected"}, status=403)
            entry = er.async_get(hass).async_get(entity_ids[0])
            state = hass.states.get(entity_ids[0])
            if not valid_security_entity(entity_ids[0], "alarm", entry, state):
                return web.json_response({"error": "alarm_unavailable"}, status=409)
            validated_data = validate_alarm_action(service, service_data, state)
            if validated_data is None:
                return web.json_response({"error": "alarm_action_not_available_or_code_required"}, status=400)
            service_data = validated_data

        # Use the same effective boundary as the entities endpoint. Anything
        # displayed as a controllable client entity must also be authorized.
        selected = _client_entities(hass, client_id)
        denied = [entity_id for entity_id in entity_ids if entity_id not in selected]
        if denied:
            return web.json_response({"error": "entity_not_selected", "entities": denied}, status=403)

        wrong_domain = [entity_id for entity_id in entity_ids if entity_id.split(".", 1)[0] != domain]
        if wrong_domain:
            return web.json_response({"error": "domain_mismatch", "entities": wrong_domain}, status=400)

        existing = [entity_id for entity_id in entity_ids if hass.states.get(entity_id) is not None]
        if len(existing) != len(entity_ids):
            missing = sorted(set(entity_ids) - set(existing))
            return web.json_response({"error": "entity_not_found", "entities": missing}, status=404)
        if color_change and any(
            not supports_light_color(hass.states.get(entity_id).attributes) for entity_id in entity_ids
        ):
            return web.json_response({"error": "unsupported_light_color"}, status=400)

        try:
            await hass.services.async_call(
                domain,
                service,
                service_data,
                blocking=True,
                target={"entity_id": entity_ids},
            )
        except Exception as err:  # noqa: BLE001
            if domain == "alarm_control_panel":
                # HA integrations can put submitted codes in exception text.
                # Do not echo the message or log an exception traceback.
                return web.json_response({"error": "alarm_action_failed"}, status=422)
            _LOGGER.exception("CouchMate service call failed for client %s", client_id)
            if restricted or not _still_paired(hass, client_id) or client_areas(hass, client_id) is not None:
                return web.json_response({"error": "service_call_failed"}, status=500)
            return web.json_response({"error": "service_call_failed", "message": str(err)}, status=500)

        return web.json_response({
            "success": True,
            "client_id": client_id,
            "domain": domain,
            "service": service,
            "entity_ids": entity_ids,
        })


def _is_screenshot_controller(hass: HomeAssistant, client_id: str) -> bool:
    """Only configuration-authorized clients may request diagnostic images."""
    return (_still_paired(hass, client_id)
            and client_areas(hass, client_id) is None
            and _manager(hass).client_has_capability(client_id, "configuration:write"))


def _screenshot_target(hass: HomeAssistant, client_id: str) -> dict[str, Any] | None:
    """Return one eligible Apple-TV client without exposing credentials."""
    if client_areas(hass, client_id) is not None:
        return None
    client = _manager(hass).client_info(client_id)
    if client is None or "configuration:write" in set(client.get("capabilities", [])):
        return None
    return {
        "client_id": client_id,
        "device_name": client.get("device_name", "Apple TV"),
        "last_seen": client.get("last_seen"),
    }


class CouchMateClientDiagnosticScreenshotsView(HomeAssistantView):
    """List screenshot targets and create an on-demand capture request."""

    url = "/api/couchmate/v2/client/diagnostics/screenshots"
    name = "api:couchmate:v2:client:diagnostics:screenshots"
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        requester_id = await _client_id_from_request(request)
        hass = request.app["hass"]
        if requester_id is None:
            return web.json_response({"error": "unauthorized"}, status=401)
        if not _is_screenshot_controller(hass, requester_id):
            return web.json_response({"error": "capability_required"}, status=403)
        targets = [
            target
            for client in _manager(hass).list_clients()
            if client["client_id"] != requester_id
            and (target := _screenshot_target(hass, client["client_id"])) is not None
        ]
        targets.sort(key=lambda item: str(item["device_name"]).casefold())
        return web.json_response(
            {"targets": targets},
            headers={"Cache-Control": "no-store"},
        )

    async def post(self, request: web.Request) -> web.Response:
        requester_id = await _client_id_from_request(request)
        hass = request.app["hass"]
        if requester_id is None:
            return web.json_response({"error": "unauthorized"}, status=401)
        if not _is_screenshot_controller(hass, requester_id):
            return web.json_response({"error": "capability_required"}, status=403)
        try:
            payload = await request.json()
            target_client_id = str(payload.get("target_client_id", "")).strip()
        except (ValueError, TypeError):
            return web.json_response({"error": "invalid_json"}, status=400)
        if not target_client_id:
            return web.json_response({"error": "target_client_id_required"}, status=400)
        if not _is_screenshot_controller(hass, requester_id):
            return web.json_response({"error": "capability_required"}, status=403)
        if target_client_id == requester_id or _screenshot_target(hass, target_client_id) is None:
            return web.json_response({"error": "target_not_found"}, status=404)
        screenshot_request = _diagnostics(hass).create_screenshot_request(
            requester_id,
            target_client_id,
        )
        return web.json_response(
            screenshot_request.metadata(),
            status=201,
            headers={"Cache-Control": "no-store"},
        )


class CouchMateClientDiagnosticScreenshotResultView(HomeAssistantView):
    """Return screenshot request state or its protected image data."""

    url = "/api/couchmate/v2/client/diagnostics/screenshots/{request_id}"
    name = "api:couchmate:v2:client:diagnostics:screenshot-result"
    requires_auth = False

    async def get(self, request: web.Request, request_id: str) -> web.Response:
        requester_id = await _client_id_from_request(request)
        hass = request.app["hass"]
        if requester_id is None:
            return web.json_response({"error": "unauthorized"}, status=401)
        if not _is_screenshot_controller(hass, requester_id):
            return web.json_response({"error": "capability_required"}, status=403)
        screenshot_request = _diagnostics(hass).request_for_requester(
            request_id,
            requester_id,
        )
        if screenshot_request is None or _screenshot_target(hass, screenshot_request.target_client_id) is None:
            return web.json_response({"error": "screenshot_not_found"}, status=404)
        if request.query.get("download") == "1":
            if screenshot_request.status != "ready" or screenshot_request.image_data is None:
                return web.json_response(
                    {"error": "screenshot_not_ready", **screenshot_request.metadata()},
                    status=409,
                )
            return web.Response(
                body=screenshot_request.image_data,
                headers={
                    "Content-Type": screenshot_request.content_type or "image/jpeg",
                    "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff",
                },
            )
        return web.json_response(
            screenshot_request.metadata(),
            headers={"Cache-Control": "no-store"},
        )


class CouchMateClientDiagnosticScreenshotUploadView(HomeAssistantView):
    """Accept a screenshot only from the Apple TV named by its request."""

    url = "/api/couchmate/client/diagnostics/screenshots/{request_id}"
    name = "api:couchmate:client:diagnostics:screenshot-upload"
    requires_auth = False

    async def put(self, request: web.Request, request_id: str) -> web.Response:
        target_client_id = await _client_id_from_request(request)
        if target_client_id is None:
            return web.json_response({"error": "unauthorized"}, status=401)
        hass = request.app["hass"]
        if _screenshot_target(hass, target_client_id) is None:
            return web.json_response({"error": "capability_required"}, status=403)
        content_type = request.content_type.lower()
        if content_type not in {"image/jpeg", "image/png"}:
            return web.json_response({"error": "unsupported_image"}, status=415)
        if request.content_length is not None and request.content_length > SCREENSHOT_MAX_BYTES:
            return web.json_response({"error": "image_too_large"}, status=413)
        image_data = await request.read()
        if not image_data or len(image_data) > SCREENSHOT_MAX_BYTES:
            return web.json_response({"error": "invalid_image_size"}, status=413)
        signature_is_valid = (
            content_type == "image/jpeg" and image_data.startswith(b"\xff\xd8\xff")
        ) or (
            content_type == "image/png" and image_data.startswith(b"\x89PNG\r\n\x1a\n")
        )
        if not signature_is_valid:
            return web.json_response({"error": "invalid_image"}, status=422)
        if _screenshot_target(hass, target_client_id) is None:
            return web.json_response({"error": "capability_required"}, status=403)
        pending = _diagnostics(hass).pending_for_target(target_client_id)
        if (pending is None or pending.request_id != request_id
                or not _is_screenshot_controller(hass, pending.requester_client_id)):
            return web.json_response({"error": "screenshot_not_found"}, status=404)
        screenshot_request = _diagnostics(hass).complete_screenshot_request(
            request_id,
            target_client_id,
            image_data,
            content_type,
        )
        if screenshot_request is None:
            return web.json_response({"error": "screenshot_not_found"}, status=404)
        return web.json_response(
            screenshot_request.metadata(),
            headers={"Cache-Control": "no-store"},
        )


async def async_setup_api(hass: HomeAssistant) -> None:
    for view in (
        CouchMateEntitiesView(),
        CouchMateInfoView(),
        PairingCreateView(),
        PairingStatusView(),
        PairingApproveView(),
        PairingExchangeView(),
        PairingCancelView(),
        CouchMateClientInfoView(),
        CouchMateClientEntitiesView(),
        CouchMateClientSnapshotView(),
        CouchMateClientStreamView(),
        CouchMateClientServiceView(),
        CouchMateClientDiagnosticScreenshotsView(),
        CouchMateClientDiagnosticScreenshotResultView(),
        CouchMateClientDiagnosticScreenshotUploadView(),
    ):
        hass.http.register_view(view)
    _LOGGER.info("CouchMate Core Dev Preview REST and pairing API endpoints registered")
