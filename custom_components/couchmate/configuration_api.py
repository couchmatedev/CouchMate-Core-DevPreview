"""Additive CouchMate configuration and private-background API."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import logging
from pathlib import Path
import re
from typing import Any
from urllib.parse import quote

from aiohttp import web
from homeassistant.components import persistent_notification
from homeassistant.components.http import HomeAssistantView
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .backgrounds import (
    BackgroundManager,
    BackgroundProcessingUnavailable,
    BackgroundValidationError,
    MAX_UPLOAD_BYTES,
    VARIANT_1080P,
    VARIANT_2160P,
    VARIANT_THUMBNAIL,
)
from .configuration import ConfigurationManager, ConflictError, NotFoundError, ValidationError, admin_managed
from .const import BACKGROUND_MANAGER, CONFIGURATION_MANAGER, DEFAULT_PROFILE_ID, DOMAIN, PAIRING_MANAGER
from .pairing import PairingManager, PairingSession, PairingStatus
from .room_access import access_fields, client_areas
from .room_layout import RoomLayout, has_studio

_VARIANTS = {VARIANT_THUMBNAIL, VARIANT_1080P, VARIANT_2160P}
_PRESET_DIR = Path(__file__).with_name("presets")
_BACKGROUND_PRESETS = {
    "classic": "Klassisch", "mountains": "Abendberge", "amber": "Bernstein",
    "coast": "Mondküste", "linen": "Leinen", "forest": "Tannenwald",
}
_REVISION_RE = re.compile(r"^[a-f0-9]{64}$")
_PAIRING_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{32,128}$")
_CLIENT_REPRESENTATION_VERSION = 4
_LOGGER = logging.getLogger(__name__)


def _configuration(hass) -> ConfigurationManager:
    return hass.data[DOMAIN][CONFIGURATION_MANAGER]


def _backgrounds(hass) -> BackgroundManager:
    return hass.data[DOMAIN][BACKGROUND_MANAGER]


def _pairing(hass) -> PairingManager:
    return hass.data[DOMAIN][PAIRING_MANAGER]


def _error(code: str, status: int, message: str | None = None, **extra) -> web.Response:
    payload: dict[str, Any] = {"error": code, **extra}
    if message:
        payload["message"] = message
    return web.json_response(payload, status=status)


def _require_admin(request: web.Request) -> web.Response | None:
    user = request.get("hass_user")
    return None if user is not None and getattr(user, "is_admin", False) else _error("admin_required", 403)


def _no_store(response: web.Response) -> web.Response:
    response.headers["Cache-Control"] = "no-store"
    return response


def _admin_pairing_payload(session: PairingSession) -> dict[str, Any]:
    """Serialize a pairing request without exposing its exchange secret."""
    status = session.refresh_status()
    return {
        "session_id": session.session_id,
        "code": session.code,
        "device_name": session.device_name,
        "status": status.value,
        "created_at": session.created_at.isoformat(),
        "expires_at": session.expires_at.isoformat(),
        "expires_in": session.remaining_seconds,
        "capabilities": list(session.capabilities),
    }


def _admin_pairing_for_action(
    request: web.Request,
    session_id: str,
) -> tuple[PairingSession | None, web.Response | None]:
    """Resolve one pending request and return a precise lifecycle error."""
    if not _PAIRING_SESSION_ID_RE.fullmatch(session_id):
        return None, _error("invalid_session_id", 400)
    session = _pairing(request.app["hass"]).get_by_session_id(session_id)
    if session is None:
        return None, _error("pairing_not_found", 404)
    status = session.refresh_status()
    if status != PairingStatus.WAITING:
        return None, _error(
            "pairing_not_pending",
            409,
            pairing_status=status.value,
        )
    return session, None


async def _client_id(request: web.Request) -> str | None:
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    hass = request.app["hass"]
    pairing = hass.data.get(DOMAIN, {}).get(PAIRING_MANAGER)
    if pairing is None:
        return None
    client_id = await pairing.async_validate_client_token(token)
    return client_id if hass.data.get(DOMAIN, {}).get(PAIRING_MANAGER) is pairing else None


async def _json_body(request: web.Request) -> dict[str, Any]:
    try:
        body = await request.json()
    except (ValueError, json.JSONDecodeError) as err:
        raise ValidationError("request body must be valid JSON") from err
    if not isinstance(body, dict):
        raise ValidationError("request body must be an object")
    return body


def _operation_error(error: Exception) -> web.Response:
    if isinstance(error, PermissionError):
        return _error("room_access_denied", 403)
    if isinstance(error, ConflictError):
        return _error("revision_conflict", 409, str(error), current_revision=error.current_revision)
    if isinstance(error, NotFoundError):
        return _error("not_found", 404, str(error))
    if isinstance(error, ValidationError):
        return _error("invalid_configuration", 400, str(error))
    if isinstance(error, BackgroundProcessingUnavailable):
        return _error("image_processing_unavailable", 503, str(error))
    if isinstance(error, BackgroundValidationError):
        text = str(error)
        lowered = text.lower()
        if "10 mib" in lowered:
            return _error("image_too_large", 413, text)
        if "jpeg" in lowered or "png" in lowered or "content type" in lowered:
            return _error("unsupported_image", 415, text)
        return _error("invalid_image", 422, text)
    _LOGGER.exception("Unexpected CouchMate configuration API error")
    return _error("internal_error", 500)


def _allowed_area_ids(hass) -> set[str]:
    """Resolve areas from the established global entity authorization boundary."""
    runtime = hass.data.get(DOMAIN, {})
    selection_model = runtime.get("selection_model")
    model_areas = selection_model.get("areas", {}) if isinstance(selection_model, dict) else {}
    allowed = {str(area_id) for area_id in model_areas if area_id}
    allowed.update(str(area_id) for area_id in runtime.get("areas", []) if area_id)
    allowed.update(map(str, runtime.get("room_temperatures", {})))
    allowed.update(map(str, runtime.get("room_humidities", {})))
    allowed.update(map(str, runtime.get("room_climates", {})))
    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)
    for entity_id in runtime.get("entities", []):
        entry = entity_registry.async_get(entity_id)
        if entry is None:
            continue
        device = device_registry.async_get(entry.device_id) if entry.device_id else None
        area_id = entry.area_id or (device.area_id if device else None)
        if area_id:
            allowed.add(str(area_id))
    return allowed.intersection(map(str, ar.async_get(hass).areas))


def _client_background_areas(hass, client_id: str) -> set[str]:
    allowed = _allowed_area_ids(hass)
    areas = client_areas(hass, client_id)
    return allowed if areas is None else allowed.intersection(areas)


def _expected_revision(manager, body: dict, key: str = "expected_revision") -> int:
    # Validate before authorization-dependent transformations AND in the
    # manager's write lock. Guessing a future revision cannot bypass revocation.
    expected = body.get(key)
    if type(expected) is not int or expected < 0:
        raise ValidationError("must be a non-negative integer", path=key)
    current = manager.snapshot()["revision"]
    if current != expected:
        raise ConflictError(expected, current)
    return expected


def _area_id(room_key: str) -> str:
    prefix = "core:area:"
    return room_key[len(prefix):] if room_key.startswith(prefix) else room_key


def _revision(metadata: Any) -> str | None:
    if not isinstance(metadata, dict):
        return None
    value = str(metadata.get("etag", "")).strip().strip('"').lower()
    return value if _REVISION_RE.fullmatch(value) else None


def _public_background(
    area_id: str | None,
    metadata: Any,
    *,
    admin: bool,
) -> dict[str, Any] | None:
    revision = _revision(metadata)
    variants = metadata.get("variants") if isinstance(metadata, dict) else None
    if revision is None or not isinstance(variants, dict):
        return None
    if admin:
        preview_base = (
            "/api/couchmate/v2/admin/home-background"
            if area_id is None
            else "/api/couchmate/v2/admin/backgrounds/"
            f"{quote(area_id, safe='')}"
        )
    elif area_id is None:
        return None
    else:
        preview_base = ""
    public_variants = {}
    for name, item in variants.items():
        if name not in _VARIANTS or not isinstance(item, dict):
            continue
        url = (
            f"{preview_base}?variant={quote(name, safe='')}"
            if admin
            else "/api/couchmate/v2/client/backgrounds/"
            f"{quote(area_id, safe='')}/{revision}/{quote(name, safe='')}"
        )
        public_variants[name] = {
            "url": url,
            "width": item.get("width"),
            "height": item.get("height"),
            "content_type": item.get("mime_type", "image/jpeg"),
            "etag": item.get("etag"),
        }
    if not public_variants:
        return None
    result = {
        "revision": revision,
        "updated_at": metadata.get("updated_at"),
        "focal_point": deepcopy(metadata.get("focal_point")),
        "variants": public_variants,
    }
    if admin:
        result["admin_preview_url"] = f"{preview_base}?variant={VARIANT_THUMBNAIL}"
    return result


def _public_home(
    home: dict[str, Any],
    allowed: set[str] | None,
) -> dict[str, Any]:
    """Return free-form home settings without collapsing area-key aliases.

    Older clients may use ``core:area:<id>`` while the background manager uses
    the bare Home Assistant area id.  Both keys are valid free-form settings
    and can coexist.  Keeping every authorized entry is the only lossless
    representation; effective image assets are published separately from this
    document so they cannot overwrite user-defined design fields.
    """
    result = deepcopy(home)
    if allowed is None:
        return result

    raw_rooms = result.get("rooms", {})
    if isinstance(raw_rooms, dict):
        result["rooms"] = {
            key: room
            for key, room in raw_rooms.items()
            if _area_id(str(key)) in allowed
        }
    if isinstance(result.get("room_order"), list):
        result["room_order"] = [
            key
            for key in result["room_order"]
            if _area_id(str(key)) in allowed
        ]
    return result


def _public_client_backgrounds(hass, allowed: set[str]) -> dict[str, Any]:
    """Publish effective room assets outside the free-form home document."""
    background_manager = _backgrounds(hass)
    rooms: dict[str, dict[str, Any]] = {}
    for area_id in sorted(allowed):
        metadata = background_manager.effective_background_for_area(area_id)
        background = _public_background(area_id, metadata, admin=False)
        source = background_manager.background_source_for_area(area_id)
        rooms[area_id] = {
            "source": source if background is not None and source else "generated",
            "background": background,
        }
    return {"rooms": rooms}


def _client_response(request: web.Request, client_id: str) -> web.Response:
    hass = request.app["hass"]
    manager = _configuration(hass)
    document = manager.snapshot()
    effective = manager.client_snapshot(client_id)
    profile = effective["profile"]
    allowed_area_ids = _client_background_areas(hass, client_id)
    scope = RoomLayout.for_client(hass, client_id)
    fields = access_fields(hass, client_id)
    if scope is not None:
        profile = {
            "id": profile["id"], "name": profile["name"], "revision": profile["revision"],
            "settings": scope.settings(profile["settings"]),
            "dashboard_layout": scope.layout(profile["dashboard_layout"]),
        }
    elif has_studio(profile["settings"]):
        profile["settings"] = RoomLayout.unrestricted_studio(hass).settings(profile["settings"])
    # Legacy, free-form home settings can refer to unrelated rooms.
    home = (_public_home(effective["home"], allowed_area_ids) if scope is None else
            {"rooms": {}, "room_order": profile["dashboard_layout"]["room_order"]})
    client = _pairing(hass).client_info(client_id)
    if client is None:
        return _error("unauthorized", 401)
    # Neither administrative grant is a capability a client can negotiate.
    capabilities = [
        cap for cap in client.get("capabilities", ())
        if cap not in ("room-access:manage", "configurator:manage")
    ]
    if manager.manages_rooms(client_id):
        capabilities.append("room-access:manage")
    if manager.manages_configurator(client_id):
        capabilities.append("configurator:manage")
    authorization_scope = json.dumps([
        client_id, sorted(allowed_area_ids), fields, scope.entities if scope else {}, capabilities,
        profile["settings"]["companion"]["studio_layouts"] if has_studio(profile["settings"]) else None,
    ], sort_keys=True)
    client_device_name = str(client.get("device_name", "Apple TV"))
    etag_value = hashlib.sha256(
        (
            f"v{_CLIENT_REPRESENTATION_VERSION}:"
            f"{document['revision']}:{profile['id']}:{profile['revision']}:"
            f"{authorization_scope}:{client_device_name}"
        ).encode()
    ).hexdigest()
    etag = f'"{etag_value}"'
    headers = {"ETag": etag, "Cache-Control": "private, no-cache", "Vary": "Authorization"}
    if _etag_matches(request.headers.get("If-None-Match"), etag):
        return web.Response(status=304, headers=headers)
    return web.json_response({
        **fields,
        "schema_version": document["schema_version"],
        "revision": document["revision"],
        "sync_token": effective["sync_token"],
        "client": {
            "client_id": client_id,
            "device_name": client.get("device_name", "Apple TV"),
            "created_at": client.get("created_at"),
            "last_seen": client.get("last_seen"),
            "assigned_profile_id": effective["assignment"]["profile_id"],
            "capabilities": capabilities,
        },
        "home": home,
        "backgrounds": _public_client_backgrounds(hass, allowed_area_ids),
        "profile": profile,
        "available_profiles": [{key: profile[key] for key in ("id", "name", "revision")}],
    }, headers=headers)


class V2ClientConfigurationView(HomeAssistantView):
    url = "/api/couchmate/v2/client/configuration"
    name = "api:couchmate:v2:client:configuration"
    requires_auth = False

    async def get(self, request):
        client_id = await _client_id(request)
        return _error("unauthorized", 401) if client_id is None else _client_response(request, client_id)


class V2ClientProfilesView(HomeAssistantView):
    url = "/api/couchmate/v2/client/profiles"
    name = "api:couchmate:v2:client:profiles"
    requires_auth = False

    async def get(self, request):
        client_id = await _client_id(request)
        if client_id is None:
            return _error("unauthorized", 401)
        profile = _configuration(request.app["hass"]).client_snapshot(client_id)["profile"]
        return _no_store(web.json_response({"profiles": [
            {key: profile[key] for key in ("id", "name", "revision")}
        ]}))


class V2ClientProfileView(HomeAssistantView):
    url = "/api/couchmate/v2/client/profile"
    name = "api:couchmate:v2:client:profile"
    requires_auth = False

    async def put(self, request):
        if await _client_id(request) is None:
            return _error("unauthorized", 401)
        # A layout writer must never be able to choose another identity.
        return _error("room_manager_required", 403)


class V2ClientSettingsView(HomeAssistantView):
    url = "/api/couchmate/v2/client/settings"
    name = "api:couchmate:v2:client:settings"
    requires_auth = False

    async def put(self, request):
        client_id = await _client_id(request)
        if client_id is None:
            return _error("unauthorized", 401)
        hass = request.app["hass"]
        if not _pairing(hass).client_has_capability(client_id, "configuration:write"):
            return _error("capability_required", 403)
        try:
            body = await _json_body(request)
            if (await _client_id(request) != client_id
                    or not _pairing(hass).client_has_capability(client_id, "configuration:write")):
                return _error("unauthorized", 401)
            manager = _configuration(hass)
            settings = body.get("settings")
            expected = _expected_revision(manager, body)
            if set(body) != {"expected_revision", "settings"}:
                raise ValidationError("unsupported fields", path="settings")
            await manager.async_update_assigned_profile_settings(client_id, settings, expected)
            if (await _client_id(request) != client_id or manager is not _configuration(hass)
                    or not _pairing(hass).client_has_capability(client_id, "configuration:write")):
                return _error("unauthorized", 401)
            return _client_response(request, client_id)
        except Exception as err:  # noqa: BLE001
            return _operation_error(err)


def _layout_writer(hass, manager, client_id: str) -> bool:
    return hass.data.get(DOMAIN, {}).get(CONFIGURATION_MANAGER) is manager and any(
        _pairing(hass).client_has_capability(client_id, capability)
        for capability in ("dashboard:write", "configuration:write")
    )


def _client_layout(hass, client_id: str) -> dict:
    layout = _configuration(hass).client_dashboard_layout(client_id)
    scope = RoomLayout.for_client(hass, client_id)
    return scope.layout(layout) if scope is not None else layout


class V2ClientDashboardLayoutView(HomeAssistantView):
    """Read a shared profile layout and update only one tile order."""

    url = "/api/couchmate/v2/client/dashboard-layout"
    name = "api:couchmate:v2:client:dashboard-layout"
    requires_auth = False

    async def get(self, request):
        client_id = await _client_id(request)
        if client_id is None:
            return _no_store(_error("unauthorized", 401))
        return _no_store(web.json_response(
            _client_layout(request.app["hass"], client_id)
        ))

    async def put(self, request):
        client_id = await _client_id(request)
        if client_id is None:
            return _no_store(_error("unauthorized", 401))
        hass = request.app["hass"]
        manager = _configuration(hass)
        if not _layout_writer(hass, manager, client_id):
            return _no_store(_error("capability_required", 403, capability="dashboard:write"))
        try:
            body = await _json_body(request)
            if not _layout_writer(hass, manager, client_id):
                return _no_store(_error("unauthorized", 401))
            _expected_revision(manager, body, "base_revision")
            scope = RoomLayout.for_client(hass, client_id)
            if scope is not None:
                body = scope.merge_order(manager.client_dashboard_layout(client_id), body)
            await manager.async_update_client_dashboard_layout(client_id, body)
            if not _layout_writer(hass, manager, client_id):
                return _no_store(_error("unauthorized", 401))
            return _no_store(web.json_response(_client_layout(hass, client_id)))
        except ConflictError as err:
            if not _layout_writer(hass, manager, client_id):
                return _no_store(_error("unauthorized", 401))
            return _no_store(_error(
                "revision_conflict", 409, str(err),
                current_revision=err.current_revision,
                layout=_client_layout(hass, client_id),
            ))
        except Exception as err:  # noqa: BLE001
            return _no_store(_operation_error(err))


class V2ClientHeroGlowView(HomeAssistantView):
    """Read or narrowly edit glow settings for the assigned profile."""

    url = "/api/couchmate/v2/client/hero-glow"
    name = "api:couchmate:v2:client:hero-glow"
    requires_auth = False

    async def get(self, request):
        client_id = await _client_id(request)
        if client_id is None:
            return _no_store(_error("unauthorized", 401))
        return _no_store(web.json_response(
            _configuration(request.app["hass"]).client_hero_glow(client_id)
        ))

    async def put(self, request):
        client_id = await _client_id(request)
        if client_id is None:
            return _no_store(_error("unauthorized", 401))
        hass = request.app["hass"]
        manager = _configuration(hass)
        if not _layout_writer(hass, manager, client_id):
            return _no_store(_error("capability_required", 403, capability="dashboard:write"))
        try:
            body = await _json_body(request)
            if not _layout_writer(hass, manager, client_id):
                return _no_store(_error("unauthorized", 401))
            glow = await manager.async_update_client_hero_glow(client_id, body)
            if not _layout_writer(hass, manager, client_id):
                return _no_store(_error("unauthorized", 401))
            return _no_store(web.json_response(glow))
        except ConflictError as err:
            if not _layout_writer(hass, manager, client_id):
                return _no_store(_error("unauthorized", 401))
            return _no_store(_error(
                "revision_conflict", 409, str(err),
                current_revision=err.current_revision,
                hero_glow=manager.client_hero_glow(client_id),
            ))
        except Exception as err:  # noqa: BLE001
            return _no_store(_operation_error(err))


def _file_response(
    request: web.Request,
    metadata: Any,
    path,
    variant: str,
    *,
    immutable: bool,
) -> web.StreamResponse:
    variants = metadata.get("variants", {}) if isinstance(metadata, dict) else {}
    variant_data = variants.get(variant, {}) if isinstance(variants, dict) else {}
    if path is None or not isinstance(variant_data, dict):
        return _error("not_found", 404)
    etag = variant_data.get("etag", "")
    headers = {
        "Content-Type": variant_data.get("mime_type", "image/jpeg"),
        "ETag": etag,
        "Cache-Control": "private, max-age=31536000, immutable" if immutable else "private, no-cache",
        "Vary": "Authorization",
        "X-Content-Type-Options": "nosniff",
    }
    if _etag_matches(request.headers.get("If-None-Match"), etag):
        return web.Response(status=304, headers=headers)
    return web.FileResponse(path, headers=headers)


def _etag_matches(header: str | None, etag: Any) -> bool:
    """Match an HTTP If-None-Match value without weakening opaque ETags."""
    if not header or not isinstance(etag, str) or not etag:
        return False
    expected = etag.removeprefix("W/")
    return any(
        candidate == "*" or candidate.removeprefix("W/") == expected
        for candidate in (part.strip() for part in header.split(","))
    )


def _effective_area_file_response(
    request: web.Request,
    area_id: str,
    variant: str,
    *,
    immutable: bool,
) -> web.StreamResponse:
    manager = _backgrounds(request.app["hass"])
    return _file_response(
        request,
        manager.effective_background_for_area(area_id),
        manager.effective_variant_path(area_id, variant),
        variant,
        immutable=immutable,
    )


def _home_file_response(
    request: web.Request, variant: str, *, immutable: bool
) -> web.StreamResponse:
    manager = _backgrounds(request.app["hass"])
    return _file_response(
        request,
        manager.home_background(),
        manager.home_variant_path(variant),
        variant,
        immutable=immutable,
    )


async def _background_upload(
    request: web.Request,
) -> tuple[bytes, float, float, bool, str | None] | web.Response:
    if (
        request.content_length is not None
        and request.content_length > MAX_UPLOAD_BYTES
    ):
        return _error("image_too_large", 413)
    try:
        focal_x = float(request.query.get("focal_x", "0.5"))
        focal_y = float(request.query.get("focal_y", "0.5"))
    except ValueError as err:
        raise BackgroundValidationError("Focal coordinates must be numbers") from err
    payload = bytearray()
    while True:
        chunk = await request.content.readany()
        if not chunk:
            break
        payload.extend(chunk)
        if len(payload) > MAX_UPLOAD_BYTES:
            return _error("image_too_large", 413)
    return (
        bytes(payload),
        focal_x,
        focal_y,
        request.query.get("include_4k", "1").lower()
        not in {"0", "false", "no"},
        request.headers.get("Content-Type"),
    )


async def _store_background(
    request: web.Request, area_id: str, *, client_id: str | None = None
) -> web.Response:
    hass = request.app["hass"]
    if ar.async_get(hass).async_get_area(area_id) is None:
        return _error("not_found", 404)
    try:
        upload = await _background_upload(request)
        if isinstance(upload, web.Response):
            return upload
        payload, focal_x, focal_y, include_4k, content_type = upload
        expected = None
        if client_id is not None:
            if (not _pairing(hass).client_has_capability(client_id, "backgrounds:write")
                    or area_id not in _client_background_areas(hass, client_id)):
                return _error("not_found", 404)
            expected = _configuration(hass).snapshot()["revision"]
        metadata = await _backgrounds(hass).async_store_background(
            area_id,
            payload,
            focal_x=focal_x,
            focal_y=focal_y,
            include_4k=include_4k,
            content_type=content_type,
            expected_revision=expected,
        )
        return web.json_response(
            {"background": _public_background(area_id, metadata, admin=client_id is None)}
        )
    except Exception as err:  # noqa: BLE001
        return _operation_error(err)


async def _store_home_background(request: web.Request) -> web.Response:
    try:
        upload = await _background_upload(request)
        if isinstance(upload, web.Response):
            return upload
        payload, focal_x, focal_y, include_4k, content_type = upload
        metadata = await _backgrounds(
            request.app["hass"]
        ).async_store_home_background(
            payload,
            focal_x=focal_x,
            focal_y=focal_y,
            include_4k=include_4k,
            content_type=content_type,
        )
        return web.json_response(
            {"home_background": _public_background(None, metadata, admin=True)}
        )
    except Exception as err:  # noqa: BLE001
        return _operation_error(err)


class V2ClientBackgroundView(HomeAssistantView):
    url = "/api/couchmate/v2/client/backgrounds/{area_id}/{revision}/{variant}"
    name = "api:couchmate:v2:client:background"
    requires_auth = False

    async def get(
        self,
        request,
        area_id: str,
        revision: str,
        variant: str,
    ):
        client_id = await _client_id(request)
        if client_id is None:
            return _error("unauthorized", 401)
        hass = request.app["hass"]
        metadata = _backgrounds(hass).effective_background_for_area(area_id)
        if (
            area_id not in _client_background_areas(hass, client_id)
            or variant not in _VARIANTS
            or _revision(metadata) != revision
        ):
            return _error("not_found", 404)
        return _effective_area_file_response(
            request, area_id, variant, immutable=False
        )


class V2ClientBackgroundMutationView(HomeAssistantView):
    url = "/api/couchmate/v2/client/backgrounds/{area_id}"
    name = "api:couchmate:v2:client:background:mutation"
    requires_auth = False

    async def put(self, request, area_id: str):
        client_id = await _client_id(request)
        if client_id is None:
            return _error("unauthorized", 401)
        hass = request.app["hass"]
        if not _pairing(hass).client_has_capability(client_id, "backgrounds:write"):
            return _error("capability_required", 403)
        if area_id not in _client_background_areas(hass, client_id):
            return _error("not_found", 404)
        return await _store_background(request, area_id, client_id=client_id)

    async def delete(self, request, area_id: str):
        client_id = await _client_id(request)
        if client_id is None:
            return _error("unauthorized", 401)
        hass = request.app["hass"]
        if not _pairing(hass).client_has_capability(client_id, "backgrounds:write"):
            return _error("capability_required", 403)
        if area_id not in _client_background_areas(hass, client_id):
            return _error("not_found", 404)
        try:
            await _backgrounds(hass).async_remove_background(
                area_id, expected_revision=_configuration(hass).snapshot()["revision"]
            )
        except ConflictError as err:
            return _operation_error(err)
        return web.json_response({"success": True})


def _checked_areas(hass, body: dict) -> list[str] | None:
    areas = body["allowed_area_ids"]
    if areas is not None:
        registry = ar.async_get(hass).areas
        if not isinstance(areas, list) or not all(isinstance(a, str) and a in registry for a in areas):
            raise ValidationError("must contain registered Home Assistant areas", path="allowed_area_ids")
    return areas


def _checked_cameras(hass, body: dict, areas: list[str] | None) -> list[str] | None:
    """A grant can only narrow the existing selection, including room membership."""
    from .room_entities import selectable_cameras

    ids = body["allowed_camera_ids"]
    if ids is None:
        return None
    available = {c["id"] for c in selectable_cameras(hass)
                 if areas is None or c["area_id"] in areas}
    if not isinstance(ids, list) or not all(isinstance(eid, str) and eid in available for eid in ids):
        raise ValidationError(
            "Wähle nur verfügbare Kameras aus freigegebenen Räumen.", path="allowed_camera_ids"
        )
    return ids


async def _check_profile_account(hass, profile_id: str) -> None:
    """Do not newly assign missing or disabled HA users."""
    if not isinstance(profile_id, str):
        raise ValidationError("must be a string", path="profile_id")
    profile = _configuration(hass).snapshot()["profiles"].get(profile_id)
    if profile is None:
        raise NotFoundError("profile", profile_id)
    if uid := profile.get("ha_user_id"):
        user = await hass.auth.async_get_user(uid)
        if user is None or not user.is_active or user.system_generated:
            raise ValidationError("Dieses Nutzerkonto ist nicht aktiv.", path="profile_id")


def _management_response(hass, client_id: str) -> web.Response:
    """Expose just enough for the native editor. No settings, keys or images."""
    manager = _configuration(hass)
    if not manager.manages_rooms(client_id) or not _pairing(hass).client_info(client_id):
        return _no_store(web.json_response({"access_revoked": True}))
    document = manager.snapshot()
    # Older companion apps cannot display or edit HA bindings and camera
    # permissions. Do not let them silently undo either by reassigning a TV.
    protected = {pid for pid, p in document["profiles"].items() if admin_managed(p)}
    return _no_store(web.json_response({
        "revision": document["revision"],
        "profiles": [
            {"id": p["id"], "name": p["name"], "allowed_area_ids": p.get("allowed_area_ids")}
            for p in manager.list_profiles() if p["id"] not in protected
        ],
        "areas": [
            {"id": a.id, "name": a.name}
            for a in sorted(ar.async_get(hass).areas.values(), key=lambda a: a.name.casefold())
        ],
        "clients": [
            {"client_id": c["client_id"], "device_name": c["device_name"],
             "profile_id": document["client_assignments"].get(c["client_id"], "default"),
             "can_manage_room_access": manager.manages_rooms(c["client_id"])}
            for c in _pairing(hass).list_clients()
            if document["client_assignments"].get(c["client_id"], "default") not in protected
        ],
    }))


class V2ClientRoomAccessView(HomeAssistantView):
    """Delegation is never requested during pairing or granted by this endpoint."""
    url = "/api/couchmate/v2/client/room-access"
    name = "api:couchmate:v2:client:room_access"
    requires_auth = False

    async def get(self, request):
        client_id = await _client_id(request)
        if client_id is None:
            return _error("unauthorized", 401)
        hass = request.app["hass"]
        if not _configuration(hass).manages_rooms(client_id):
            return _error("room_manager_required", 403)
        return _management_response(hass, client_id)

    async def put(self, request):
        client_id = await _client_id(request)
        if client_id is None:
            return _error("unauthorized", 401)
        hass = request.app["hass"]
        manager = _configuration(hass)
        if not manager.manages_rooms(client_id):
            return _error("room_manager_required", 403)
        try:
            body = await _json_body(request)
            if (manager is not _configuration(hass) or not manager.manages_rooms(client_id)
                    or not _pairing(hass).client_info(client_id)):
                return _error("room_manager_required", 403)
            revision = _expected_revision(manager, body)
            fields = set(body) - {"expected_revision"}
            document = manager.snapshot()
            if "profile_id" in fields:
                pid = body["profile_id"]
                if not isinstance(pid, str) or pid.strip() != pid:
                    return _error("invalid_room_access_update", 400)
                if pid not in document["profiles"]:
                    return _error("not_found", 404)
                if admin_managed(document["profiles"][pid]):
                    return _error("admin_required", 403)
            if fields == {"profile_id", "allowed_area_ids"}:
                await manager.async_update_profile(
                    body["profile_id"], allowed_area_ids=_checked_areas(hass, body),
                    expected_revision=revision,
                )
            elif fields == {"name", "allowed_area_ids"}:
                await manager.async_create_profile(
                    body["name"], allowed_area_ids=_checked_areas(hass, body),
                    expected_revision=revision,
                )
            elif fields == {"client_id", "profile_id"}:
                target = body["client_id"]
                if not isinstance(target, str) or not _pairing(hass).client_info(target):
                    return _error("not_found", 404)
                current = document["client_assignments"].get(target, "default")
                if admin_managed(document["profiles"][current]):
                    return _error("admin_required", 403)
                await manager.async_assign_profile(target, body["profile_id"], revision)
            else:
                return _error("invalid_room_access_update", 400)
            return _management_response(hass, client_id)
        except Exception as err:  # noqa: BLE001
            return _operation_error(err)


async def _admin_snapshot(hass) -> dict[str, Any]:
    from .room_entities import selectable_cameras

    try:
        accounts = await hass.auth.async_get_users()
        users_available = True
    except Exception:  # noqa: BLE001
        # A failed directory lookup must not hide the rest of the admin UI.
        _LOGGER.exception("Cannot list Home Assistant users for CouchMate")
        accounts = []
        users_available = False
    manager = _configuration(hass)
    background_manager = _backgrounds(hass)
    document = manager.snapshot()
    linked = {p["ha_user_id"]: pid for pid, p in document["profiles"].items() if "ha_user_id" in p}
    users = []
    for user in accounts:
        if user.system_generated:
            continue
        users.append({
            "id": user.id, "name": user.name or "Ohne Namen",
            "active": user.is_active, "profile_id": linked.pop(user.id, None),
        })
    for uid, pid in linked.items():
        users.append({
            "id": uid, "name": "Gelöschter Nutzer" if users_available else "Konto nicht verfügbar",
            "active": False, "profile_id": pid,
        })
    assignments = document.get("client_assignments", {})
    areas = []
    area_registry = ar.async_get(hass)
    for area in sorted(area_registry.areas.values(), key=lambda item: item.name.casefold()):
        metadata = background_manager.effective_background_for_area(area.id)
        background = _public_background(area.id, metadata, admin=True)
        source = background_manager.background_source_for_area(area.id)
        areas.append({
            "id": area.id,
            "name": area.name,
            "background": background,
            "background_source": (
                source if background is not None and source else "generated"
            ),
        })
    registered_area_ids = {area["id"] for area in areas}
    for area_id in manager.background_area_ids():
        if area_id not in registered_area_ids:
            metadata = background_manager.effective_background_for_area(area_id)
            background = _public_background(area_id, metadata, admin=True)
            source = background_manager.background_source_for_area(area_id)
            areas.append({
                "id": area_id,
                "name": f"Gelöschter Raum ({area_id})",
                "deleted": True,
                "background": background,
                "background_source": (
                    source if background is not None and source else "generated"
                ),
            })
    clients = []
    active_users = {u["id"] for u in users if u["active"]}
    for client in _pairing(hass).list_clients():
        item = deepcopy(client)
        item["profile_id"] = assignments.get(client["client_id"], "default")
        item["can_manage_room_access"] = manager.manages_rooms(client["client_id"])
        granted = manager.manages_configurator(client["client_id"])
        uid = manager.client_user_id(client["client_id"])
        suspended = granted and uid is not None and uid not in active_users
        item["can_manage_configurator"] = granted and not suspended
        if suspended:
            # Keep the revoke control available even if HA cannot list this account.
            item["configurator_suspended"] = True
        clients.append(item)
    return {
        "schema_version": document["schema_version"],
        "revision": document["revision"],
        "background_presets": _BACKGROUND_PRESETS,
        "home_background": _public_background(
            None, background_manager.home_background(), admin=True
        ),
        "home": _public_home(document["home"], None),
        "profiles": manager.list_profiles(),
        "users": sorted(users, key=lambda u: (not u["active"], u["name"].casefold(), u["id"])),
        "users_available": users_available,
        "cameras": selectable_cameras(hass),
        "clients": sorted(clients, key=lambda item: str(item.get("device_name", "")).casefold()),
        "areas": areas,
    }


class V2AdminPairingRequestsView(HomeAssistantView):
    """List pairing requests that are still awaiting an administrator."""

    url = "/api/couchmate/v2/admin/pairing-requests"
    name = "api:couchmate:v2:admin:pairing_requests"
    requires_auth = True

    async def get(self, request):
        denied = _require_admin(request)
        if denied is not None:
            return _no_store(denied)
        requests = [
            _admin_pairing_payload(session)
            for session in _pairing(request.app["hass"]).list_pending_sessions()
        ]
        return web.json_response(
            {"pairing_requests": requests, "count": len(requests)},
            headers={"Cache-Control": "no-store"},
        )


class V2AdminPairingApproveView(HomeAssistantView):
    """Approve exactly one still-pending pairing request."""

    url = "/api/couchmate/v2/admin/pairing-requests/{session_id}/approve"
    name = "api:couchmate:v2:admin:pairing_request:approve"
    requires_auth = True

    async def post(self, request, session_id: str):
        denied = _require_admin(request)
        if denied is not None:
            return _no_store(denied)
        session, error = _admin_pairing_for_action(request, session_id)
        if error is not None:
            return _no_store(error)
        if session is None:
            return _no_store(_error("pairing_not_found", 404))
        hass = request.app["hass"]
        grant = request.query.get("can_manage_configurator", "0")
        if grant not in ("0", "1"):
            return _no_store(_error("invalid_configurator_grant", 400))
        profile_id = request.query.get("profile_id")
        pairing = _pairing(hass)
        configuration = _configuration(hass)
        approved_revision = None
        if grant == "1":
            if not getattr(request.get("hass_user"), "is_active", False):
                return _no_store(_error("admin_required", 403))
            if "configuration:write" not in session.capabilities:
                return _no_store(_error("companion_required", 403))
            if profile_id is None:
                profile_id = DEFAULT_PROFILE_ID
            approved_revision = configuration.configurator_pairing_revision(profile_id)
        if profile_id is not None:
            try:
                await _check_profile_account(hass, profile_id)
            except Exception as err:  # noqa: BLE001
                return _no_store(_operation_error(err))
        # A concurrent approval or rejection may have completed during the HA lookup.
        runtime = hass.data.get(DOMAIN, {})
        if (runtime.get(PAIRING_MANAGER) is not pairing
                or runtime.get(CONFIGURATION_MANAGER) is not configuration
                or pairing.get_by_session_id(session_id) is not session
                or session.refresh_status() != PairingStatus.WAITING):
            return _no_store(_error("pairing_not_pending", 409))
        if grant == "1":
            if approved_revision is None:
                return _no_store(_error("unrestricted_profile_required", 403))
            if approved_revision != configuration.configurator_pairing_revision(profile_id):
                return _no_store(_error("profile_changed", 409))
        approved = pairing.approve(
            session.code, profile_id=profile_id, can_manage_configurator=grant == "1"
        )
        if approved is None or approved.status != PairingStatus.APPROVED:
            return _no_store(_error("pairing_not_pending", 409))
        persistent_notification.async_dismiss(
            request.app["hass"], f"{DOMAIN}_pairing_{approved.session_id}"
        )
        return web.json_response(
            {
                "success": True,
                "pairing_request": _admin_pairing_payload(approved),
            },
            headers={"Cache-Control": "no-store"},
        )


class V2AdminPairingRejectView(HomeAssistantView):
    """Reject exactly one still-pending pairing request."""

    url = "/api/couchmate/v2/admin/pairing-requests/{session_id}/reject"
    name = "api:couchmate:v2:admin:pairing_request:reject"
    requires_auth = True

    async def post(self, request, session_id: str):
        denied = _require_admin(request)
        if denied is not None:
            return _no_store(denied)
        session, error = _admin_pairing_for_action(request, session_id)
        if error is not None:
            return _no_store(error)
        if session is None:
            return _no_store(_error("pairing_not_found", 404))
        rejected = _pairing(request.app["hass"]).cancel(session.session_id)
        if rejected is None or rejected.status != PairingStatus.CANCELLED:
            return _no_store(_error("pairing_not_pending", 409))
        persistent_notification.async_dismiss(
            request.app["hass"], f"{DOMAIN}_pairing_{rejected.session_id}"
        )
        return web.json_response(
            {
                "success": True,
                "pairing_request": _admin_pairing_payload(rejected),
            },
            headers={"Cache-Control": "no-store"},
        )


def _admin_studio_scope(hass, document, pid):
    profile = document["profiles"].get(pid)
    if profile is None:
        raise NotFoundError("profile", pid)
    return profile, RoomLayout.for_studio_profile(hass, profile)


async def _studio_global_cards(hass, scope, selection):
    from .security_dashboard import normalize_security_dashboard

    data = {}
    eid = hass.data[DOMAIN].get("weather_entity") or next(
        (key for key in scope.entities if key.startswith("weather.")), None
    )
    weather = hass.states.get(eid) if eid else next(
        (s for s in getattr(hass.states, "async_all", lambda _: [])("weather")
         if s.state not in ("unknown", "unavailable")), None
    )
    if weather is not None:
        from .api import _weather_forecasts
        data["weather"] = {"state": weather.state, "attributes": {
            "temperature": weather.attributes.get("temperature"),
        }}
        data["weather"].update(await _weather_forecasts(
            hass, weather.entity_id, weather.attributes.get("supported_features")
        ))
    security = normalize_security_dashboard(selection.get("security_dashboard"), er.async_get(hass), hass.states)
    if security["enabled"]:
        def states(kind):
            return [{"state": state.state} for key in security[kind]
                    if (state := hass.states.get(key)) is not None]

        data["security_dashboard"] = {
            "enabled": True, "contacts": states("contact_entity_ids"),
            "alarms": states("alarm_entity_ids"), "camera_count": len(security["camera_entity_ids"]),
        }
    return data


class V2AdminStudioView(HomeAssistantView):
    """The browser edits the same per-profile board as the native apps."""

    url = "/api/couchmate/v2/admin/studio"
    name = "api:couchmate:v2:admin:studio"
    requires_auth = True

    async def get(self, request):
        if (error := _require_admin(request)) is not None:
            return error
        from .energy_dashboard import async_energy_dashboard_payload
        from .room_entities import area_icon_fields, room_attributes

        hass = request.app["hass"]
        manager = _configuration(hass)
        pid = request.query.get("profile_id", DEFAULT_PROFILE_ID)
        try:
            document = manager.snapshot()
            profile, scope = _admin_studio_scope(hass, document, pid)
            data = {}
            if not scope.restricted:
                selection = deepcopy(hass.data[DOMAIN].get("selection_model") or {})
                data = await _studio_global_cards(hass, scope, selection)
                energy = await async_energy_dashboard_payload(hass, selection)
                # Reports can yield during a change of permissions or selection.
                if (manager is not _configuration(hass) or _require_admin(request) is not None
                        or selection != (hass.data[DOMAIN].get("selection_model") or {})):
                    return _error("selection_changed", 409)
                _expected_revision(manager, {"expected_revision": document["revision"]})
                profile, scope = _admin_studio_scope(hass, document, pid)
                data["energy_dashboard"] = {key: energy[key] for key in
                    ("enabled", "totals", "unit", "hourly", "current_power_w") if key in energy}
            registry = ar.async_get(hass)
            background_areas = _allowed_area_ids(hass)
            rooms = {}
            for area in sorted(scope.studio_areas):
                if (entry := registry.async_get_area(area)) is not None:
                    rooms[area] = {"id": area, "name": entry.name, **area_icon_fields(entry), "entities": []}
                    if area in background_areas:
                        metadata = _backgrounds(hass).effective_background_for_area(area)
                        background = _public_background(area, metadata, admin=True)
                        if background and VARIANT_1080P in background["variants"]:
                            rooms[area]["has_background"] = True
            for eid, area in sorted(scope.entities.items()):
                if area not in rooms or (state := hass.states.get(eid)) is None:
                    continue
                attrs = state.attributes
                rooms[area]["entities"].append({
                    "entity_id": eid, "name": attrs.get("friendly_name") or eid,
                    "state": state.state, "attributes": room_attributes(eid, attrs),
                })
            settings = scope.settings(profile["settings"])
            companion = settings.get("companion")
            return _no_store(web.json_response({
                **data, "revision": document["revision"], "profile_id": pid,
                "profiles": [{"id": item["id"], "name": item["name"]} for item in manager.list_profiles()],
                "rooms": list(rooms.values()),
                "layouts": companion.get("studio_layouts", {}) if isinstance(companion, dict) else {},
            }))
        except Exception as err:
            return _operation_error(err)

    async def post(self, request):
        if (error := _require_admin(request)) is not None:
            return error
        try:
            body = await _json_body(request)
            if set(body) != {"expected_revision", "profile_id", "area_id", "layout"}:
                raise ValidationError("expected one room layout", path="layout")
            manager = _configuration(request.app["hass"])
            revision = await manager.async_update_studio_room(
                body["profile_id"], body["area_id"], body["layout"], _expected_revision(manager, body)
            )
            return _no_store(web.json_response({"success": True, "revision": revision}))
        except Exception as err:
            return _operation_error(err)


class V2AdminStudioCameraView(HomeAssistantView):
    """Never put a camera token or a private HA media URL into a layout."""

    url = "/api/couchmate/v2/admin/studio/camera"
    name = "api:couchmate:v2:admin:studio:camera"
    requires_auth = True

    async def get(self, request):
        if (error := _require_admin(request)) is not None:
            return error
        hass = request.app["hass"]
        pid = request.query.get("profile_id", DEFAULT_PROFILE_ID)
        area, eid = request.query.get("area_id"), request.query.get("entity_id", "")

        def allowed():
            profile = _configuration(hass).snapshot()["profiles"].get(pid)
            if profile is None or not area or not eid.startswith(("camera.", "image.")):
                return False
            scope = RoomLayout.for_studio_profile(hass, profile)
            return area in scope.studio_areas and scope.entities.get(eid) == area

        if not allowed():
            return _error("camera_unavailable", 403)
        try:
            if eid.startswith("camera."):
                from homeassistant.components.camera import async_get_image
                image = await async_get_image(hass, eid, timeout=10, width=960, height=540)
            else:
                from homeassistant.components.image import async_get_image
                image = await async_get_image(hass, eid, timeout=10)
        except Exception:
            return _error("snapshot_unavailable", 502)
        if not allowed() or _require_admin(request) is not None:
            return _error("camera_unavailable", 403)
        if image.content_type not in {"image/jpeg", "image/png", "image/webp"}:
            return _error("snapshot_unavailable", 502)
        return _no_store(web.Response(body=image.content, content_type=image.content_type,
                                      headers={"X-Content-Type-Options": "nosniff"}))


class V2AdminConfigurationView(HomeAssistantView):
    url = "/api/couchmate/v2/admin/configuration"
    name = "api:couchmate:v2:admin:configuration"
    requires_auth = True

    async def get(self, request):
        denied = _require_admin(request)
        if denied is not None:
            return denied
        return _no_store(web.json_response(await _admin_snapshot(request.app["hass"])))

    async def put(self, request):
        denied = _require_admin(request)
        if denied is not None:
            return denied
        try:
            body = await _json_body(request)
            await _configuration(request.app["hass"]).async_set_home(
                body.get("home"), body.get("expected_revision")
            )
            return _no_store(web.json_response(await _admin_snapshot(request.app["hass"])))
        except Exception as err:  # noqa: BLE001
            return _operation_error(err)


class V2AdminUserAccessView(HomeAssistantView):
    """Bind HA users to CouchMate device profiles, without changing HA permissions."""

    url = "/api/couchmate/v2/admin/user-access/{user_id}"
    name = "api:couchmate:v2:admin:user_access"
    requires_auth = True

    async def put(self, request, user_id: str):
        denied = _require_admin(request)
        if denied is not None:
            return _no_store(denied)
        try:
            body = await _json_body(request)
            if set(body) != {"expected_revision", "allowed_area_ids", "allowed_camera_ids", "assign_client_ids"}:
                return _no_store(_error("invalid_user_access_update", 400))
            hass = request.app["hass"]
            user = await hass.auth.async_get_user(user_id)
            if user is None or user.system_generated or not user.is_active:
                return _no_store(_error("user_unavailable", 404, "Dieses Nutzerkonto ist nicht verfügbar."))
            manager = _configuration(hass)
            revision = _expected_revision(manager, body)
            clients = body["assign_client_ids"]
            if not isinstance(clients, list) or not all(
                isinstance(cid, str) and _pairing(hass).client_info(cid) for cid in clients
            ):
                return _no_store(_error("invalid_clients", 400, "Prüfe die ausgewählten Geräte."))
            areas = _checked_areas(hass, body)
            pid = await manager.async_set_user_access(
                user.id, allowed_area_ids=areas, allowed_camera_ids=_checked_cameras(hass, body, areas),
                assign_client_ids=clients, expected_revision=revision,
            )
            return _no_store(web.json_response({"profile_id": pid}))
        except Exception as err:  # noqa: BLE001
            return _no_store(_operation_error(err))


class V2AdminProfilesView(HomeAssistantView):
    url = "/api/couchmate/v2/admin/profiles"
    name = "api:couchmate:v2:admin:profiles"
    requires_auth = True

    async def post(self, request):
        denied = _require_admin(request)
        if denied is not None:
            return denied
        try:
            body = await _json_body(request)
            hass = request.app["hass"]
            manager = _configuration(hass)
            kwargs = {}
            if "allowed_area_ids" in body:
                _expected_revision(manager, body)
                kwargs["allowed_area_ids"] = _checked_areas(hass, body)
            if "allowed_camera_ids" in body:
                _expected_revision(manager, body)
                source_id = body.get("copy_from_profile_id")
                source = (manager.snapshot()["profiles"].get(source_id.strip(), {})
                          if isinstance(source_id, str) else {})
                areas = kwargs.get("allowed_area_ids", source.get("allowed_area_ids"))
                kwargs["allowed_camera_ids"] = _checked_cameras(hass, body, areas)
            profile = await manager.async_create_profile(
                body.get("name"), body.get("copy_from_profile_id"), body.get("expected_revision"), **kwargs
            )
            return web.json_response({"profile": profile}, status=201)
        except Exception as err:  # noqa: BLE001
            return _operation_error(err)


class V2AdminProfileView(HomeAssistantView):
    url = "/api/couchmate/v2/admin/profiles/{profile_id}"
    name = "api:couchmate:v2:admin:profile"
    requires_auth = True

    async def patch(self, request, profile_id: str):
        denied = _require_admin(request)
        if denied is not None:
            return denied
        try:
            body = await _json_body(request)
            hass = request.app["hass"]
            manager = _configuration(hass)
            kwargs = {}
            if "allowed_area_ids" in body or "allowed_camera_ids" in body:
                _expected_revision(manager, body)
                if "allowed_area_ids" in body:
                    kwargs["allowed_area_ids"] = _checked_areas(hass, body)
                if "allowed_camera_ids" in body:
                    current = manager.snapshot()["profiles"].get(profile_id, {})
                    areas = kwargs.get("allowed_area_ids", current.get("allowed_area_ids"))
                    kwargs["allowed_camera_ids"] = _checked_cameras(hass, body, areas)
            profile = await manager.async_update_profile(
                profile_id, name=body.get("name"), settings=body.get("settings"),
                expected_revision=body.get("expected_revision"), **kwargs,
            )
            return web.json_response({"profile": profile})
        except Exception as err:  # noqa: BLE001
            return _operation_error(err)

    async def delete(self, request, profile_id: str):
        denied = _require_admin(request)
        if denied is not None:
            return denied
        try:
            body = await _json_body(request)
            await _configuration(request.app["hass"]).async_delete_profile(
                profile_id, body.get("expected_revision")
            )
            return web.json_response({"success": True})
        except Exception as err:  # noqa: BLE001
            return _operation_error(err)


class V2AdminClientProfileView(HomeAssistantView):
    url = "/api/couchmate/v2/admin/clients/{client_id}/profile"
    name = "api:couchmate:v2:admin:client:profile"
    requires_auth = True

    async def put(self, request, client_id: str):
        denied = _require_admin(request)
        if denied is not None:
            return denied
        hass = request.app["hass"]
        if _pairing(hass).client_info(client_id) is None:
            return _error("not_found", 404)
        try:
            body = await _json_body(request)
            await _check_profile_account(hass, body.get("profile_id"))
            await _configuration(hass).async_assign_profile(
                client_id, body.get("profile_id"), body.get("expected_revision")
            )
            return web.json_response({"success": True})
        except Exception as err:  # noqa: BLE001
            return _operation_error(err)


class V2AdminClientView(HomeAssistantView):
    """Rename or revoke one paired Apple TV or Companion App."""

    url = "/api/couchmate/v2/admin/clients/{client_id}"
    name = "api:couchmate:v2:admin:client"
    requires_auth = True

    async def patch(self, request, client_id: str):
        denied = _require_admin(request)
        if denied is not None:
            return denied
        try:
            body = await _json_body(request)
            if "can_manage_room_access" in body or "can_manage_configurator" in body:
                field = "can_manage_configurator" if "can_manage_configurator" in body else "can_manage_room_access"
                if set(body) != {field, "expected_revision"}:
                    return _error("invalid_grant_update", 400)
                if field == "can_manage_configurator" and not getattr(request.get("hass_user"), "is_active", False):
                    return _error("admin_required", 403)
                hass = request.app["hass"]
                client = _pairing(hass).client_info(client_id)
                if client is None:
                    return _error("not_found", 404)
                if "configuration:write" not in client.get("capabilities", ()):
                    return _error("companion_required", 403)
                manager = _configuration(hass)
                update = (manager.async_set_configurator_manager if field == "can_manage_configurator"
                          else manager.async_set_room_manager)
                await update(client_id, body[field], _expected_revision(manager, body))
                return _no_store(web.json_response({"success": True}))
            client = await _pairing(request.app["hass"]).async_rename_client(
                client_id,
                body.get("device_name", ""),
            )
            if client is None:
                return _error("not_found", 404)
            return web.json_response({"success": True, "client": client})
        except ValidationError as err:
            return _operation_error(err)
        except ValueError:
            return _error("device_name_required", 400)
        except Exception as err:  # noqa: BLE001
            return _operation_error(err)

    async def delete(self, request, client_id: str):
        denied = _require_admin(request)
        if denied is not None:
            return denied
        hass = request.app["hass"]
        client = _pairing(hass).client_info(client_id)
        if client is None:
            return _error("not_found", 404)
        try:
            if not await _pairing(hass).async_revoke_client(client_id):
                return _error("not_found", 404)
            await _configuration(hass).async_remove_client_assignment(client_id)
            return web.json_response({"success": True, "client": client})
        except Exception as err:  # noqa: BLE001
            return _operation_error(err)


class V2AdminBackgroundPresetView(HomeAssistantView):
    """Preview bundled thumbnails and apply a local original to one explicit target."""

    url = "/api/couchmate/v2/admin/background-presets/{preset_id}"
    name = "api:couchmate:v2:admin:background_preset"
    requires_auth = True

    async def get(self, request, preset_id: str):
        if (error := _require_admin(request)) is not None:
            return error
        if preset_id not in _BACKGROUND_PRESETS:
            return _error("not_found", 404)
        return web.FileResponse(_PRESET_DIR / f"cm-wallpaper-{preset_id}-thumb.jpg", headers={
            "Content-Type": "image/jpeg", "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-cache", "Vary": "Authorization",
        })

    async def put(self, request, preset_id: str):
        if (error := _require_admin(request)) is not None:
            return error
        if preset_id not in _BACKGROUND_PRESETS:
            return _error("not_found", 404)
        hass = request.app["hass"]
        try:
            body = await _json_body(request)
            if set(body) != {"area_id", "expected_revision"}:
                return _error("invalid_target", 400)
            area = body["area_id"]
            if area is not None and (not isinstance(area, str) or not area):
                return _error("invalid_target", 400)
            manager = _configuration(hass)
            revision = _expected_revision(manager, body)
            original = _PRESET_DIR / f"cm-wallpaper-{preset_id}.jpg"
            payload = await hass.async_add_executor_job(original.read_bytes)
            if manager is not _configuration(hass) or _require_admin(request) is not None:
                return _error("access_changed", 403)
            backgrounds = _backgrounds(hass)
            options = {"include_4k": True, "content_type": "image/jpeg", "expected_revision": revision}
            if area is None:
                await backgrounds.async_store_home_background(payload, **options)
            elif ar.async_get(hass).async_get_area(area) is not None:
                await backgrounds.async_store_background(area, payload, **options)
            else:
                return _error("not_found", 404)
            return _no_store(web.json_response({"success": True}))
        except FileNotFoundError:
            return _error("preset_unavailable", 404)
        except Exception as err:
            return _operation_error(err)


class V2AdminHomeBackgroundView(HomeAssistantView):
    """Manage the private background inherited by rooms without an override."""

    url = "/api/couchmate/v2/admin/home-background"
    name = "api:couchmate:v2:admin:home_background"
    requires_auth = True

    async def get(self, request):
        denied = _require_admin(request)
        if denied is not None:
            return denied
        variant = request.query.get("variant", VARIANT_THUMBNAIL)
        if variant not in _VARIANTS:
            return _error("not_found", 404)
        return _home_file_response(request, variant, immutable=False)

    async def put(self, request):
        denied = _require_admin(request)
        if denied is not None:
            return denied
        return await _store_home_background(request)

    async def delete(self, request):
        denied = _require_admin(request)
        if denied is not None:
            return denied
        try:
            await _backgrounds(
                request.app["hass"]
            ).async_remove_home_background()
            return web.json_response({"success": True, "home_background": None})
        except Exception as err:  # noqa: BLE001
            return _operation_error(err)


class V2AdminBackgroundView(HomeAssistantView):
    url = "/api/couchmate/v2/admin/backgrounds/{area_id}"
    name = "api:couchmate:v2:admin:background"
    requires_auth = True

    async def get(self, request, area_id: str):
        denied = _require_admin(request)
        if denied is not None:
            return denied
        hass = request.app["hass"]
        # Studio previews use the existing effective asset, but the selected
        # profile and global selection may have changed since the board loaded.
        if "profile_id" in request.query:
            profile = _configuration(hass).snapshot()["profiles"].get(request.query["profile_id"])
            if (profile is None or area_id not in _allowed_area_ids(hass)
                    or area_id not in RoomLayout.for_studio_profile(hass, profile).studio_areas):
                return _error("not_found", 404)
        if (
            ar.async_get(hass).async_get_area(area_id) is None
            and _backgrounds(hass).background_override_for_area(area_id) is None
        ):
            return _error("not_found", 404)
        variant = request.query.get("variant", VARIANT_THUMBNAIL)
        if variant not in _VARIANTS:
            return _error("not_found", 404)
        response = _effective_area_file_response(
            request, area_id, variant, immutable=False
        )
        return _no_store(response) if "profile_id" in request.query else response

    async def put(self, request, area_id: str):
        denied = _require_admin(request)
        if denied is not None:
            return denied
        return await _store_background(request, area_id)

    async def delete(self, request, area_id: str):
        denied = _require_admin(request)
        if denied is not None:
            return denied
        hass = request.app["hass"]
        if (
            ar.async_get(hass).async_get_area(area_id) is None
            and _backgrounds(hass).background_for_area(area_id) is None
        ):
            return _error("not_found", 404)
        await _backgrounds(hass).async_remove_background(area_id)
        return web.json_response({"success": True})


async def async_setup_configuration_api(hass) -> None:
    """Register endpoints without altering any existing CouchMate route."""
    for view in (
        V2ClientConfigurationView(),
        V2ClientRoomAccessView(),
        V2ClientProfilesView(),
        V2ClientProfileView(),
        V2ClientSettingsView(),
        V2ClientDashboardLayoutView(),
        V2ClientHeroGlowView(),
        V2ClientBackgroundView(),
        V2ClientBackgroundMutationView(),
        V2AdminPairingRequestsView(),
        V2AdminPairingApproveView(),
        V2AdminPairingRejectView(),
        V2AdminConfigurationView(),
        V2AdminStudioView(),
        V2AdminStudioCameraView(),
        V2AdminUserAccessView(),
        V2AdminProfilesView(),
        V2AdminProfileView(),
        V2AdminClientView(),
        V2AdminClientProfileView(),
        V2AdminBackgroundPresetView(),
        V2AdminHomeBackgroundView(),
        V2AdminBackgroundView(),
    ):
        hass.http.register_view(view)
    from .art_api import async_setup_art_api
    await async_setup_art_api(hass)
