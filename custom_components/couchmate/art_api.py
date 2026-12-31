"""Authenticated, profile-scoped Art Mode photo endpoints."""
from __future__ import annotations

import logging

from aiohttp import web
from homeassistant.components.http import HomeAssistantView

from .art_gallery import ArtGalleryError, ArtGalleryManager, MAX_UPLOAD_BYTES, canonical_item_id, normalized_title
from .configuration_api import _client_id, _configuration, _error, _pairing
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
_MANAGER = "art_gallery_manager"
_PRIVATE_HEADERS = {"Cache-Control": "no-store", "Pragma": "no-cache", "Vary": "Authorization"}


def _private(response):
    response.headers.update(_PRIVATE_HEADERS)
    return response


def _failure(error: Exception):
    if isinstance(error, ArtGalleryError):
        return _private(_error(error.code, error.status, str(error)))
    _LOGGER.exception("CouchMate Art Mode storage operation failed")
    return _private(_error("storage_unavailable", 503, "Private photo storage is unavailable"))


def _gallery(hass) -> ArtGalleryManager:
    """The manager is initialized on first use, not during Core setup."""
    runtime = hass.data[DOMAIN]
    if _MANAGER not in runtime:
        runtime[_MANAGER] = ArtGalleryManager(hass)
    return runtime[_MANAGER]


async def _scope(request, *, write: bool = False):
    """Resolve the currently assigned profile; a client never chooses a profile."""
    client_id = await _client_id(request)
    if client_id is None:
        raise ArtGalleryError("unauthorized", 401, "Pair this device with CouchMate Core")
    hass = request.app["hass"]
    if write and not _pairing(hass).client_has_capability(client_id, "backgrounds:write"):
        raise ArtGalleryError("capability_required", 403, "Photo management requires backgrounds:write")
    snapshot = _configuration(hass).client_snapshot(client_id)
    profile = snapshot.get("profile")
    profile_id = profile.get("id") if isinstance(profile, dict) else None
    if not isinstance(profile_id, str) or not profile_id or len(profile_id) > 512:
        raise ArtGalleryError("not_found", 404, "Assigned profile not found")
    return hass, client_id, profile_id


async def _still_authorized(request, client_id: str, profile_id: str, *, write: bool = False):
    """Do not return private old-profile data if assignment changed during I/O."""
    _, current_client, current_profile = await _scope(request, write=write)
    if current_client != client_id or current_profile != profile_id:
        raise ArtGalleryError("not_found", 404, "Assigned profile changed; reload the gallery")


class V2ClientArtView(HomeAssistantView):
    url = "/api/couchmate/v2/client/art"
    name = "api:couchmate:v2:client:art"
    requires_auth = False

    async def get(self, request):
        try:
            hass, client_id, profile_id = await _scope(request)
            payload = await _gallery(hass).async_list(profile_id)
            await _still_authorized(request, client_id, profile_id)
            return _private(web.json_response(payload))
        except Exception as err:  # noqa: BLE001
            return _failure(err)


class V2ClientArtMutationView(HomeAssistantView):
    url = "/api/couchmate/v2/client/art/{item_id}"
    name = "api:couchmate:v2:client:art:mutation"
    requires_auth = False

    async def put(self, request, item_id: str):
        try:
            hass, client_id, profile_id = await _scope(request, write=True)
            canonical_item_id(item_id)
            title = normalized_title(request.query.get("title", "Photo"))
            declared_type = request.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if declared_type != "image/jpeg":
                raise ArtGalleryError("unsupported_image", 415, "Upload JPEG bytes with image/jpeg content type")
            if request.content_length is not None and request.content_length > MAX_UPLOAD_BYTES:
                raise ArtGalleryError("image_too_large", 413, "Upload a JPEG of at most 10 MiB")
            payload = bytearray()
            # Never use request.read(): Home Assistant's application limit can
            # differ, and chunked uploads still need an explicit bounded reader.
            async for chunk in request.content.iter_chunked(64 * 1024):
                if len(payload) + len(chunk) > MAX_UPLOAD_BYTES:
                    raise ArtGalleryError("image_too_large", 413, "Upload a JPEG of at most 10 MiB")
                payload.extend(chunk)
            if not payload:
                raise ArtGalleryError("unsupported_image", 415, "Upload a JPEG photo")
            await _still_authorized(request, client_id, profile_id, write=True)
            result = await _gallery(hass).async_store(profile_id, item_id, title, bytes(payload))
            await _still_authorized(request, client_id, profile_id, write=True)
            return _private(web.json_response(result))
        except Exception as err:  # noqa: BLE001
            return _failure(err)

    async def delete(self, request, item_id: str):
        try:
            hass, client_id, profile_id = await _scope(request, write=True)
            canonical_item_id(item_id)
            result = await _gallery(hass).async_remove(profile_id, item_id)
            await _still_authorized(request, client_id, profile_id, write=True)
            return _private(web.json_response(result))
        except Exception as err:  # noqa: BLE001
            return _failure(err)


class V2ClientArtImageView(HomeAssistantView):
    url = "/api/couchmate/v2/client/art/{item_id}/{revision}.jpg"
    name = "api:couchmate:v2:client:art:image"
    requires_auth = False

    async def get(self, request, item_id: str, revision: str):
        try:
            hass, client_id, profile_id = await _scope(request)
            data = await _gallery(hass).async_image(profile_id, item_id, revision)
            await _still_authorized(request, client_id, profile_id)
            return _private(web.Response(body=data, content_type="image/jpeg", headers={"X-Content-Type-Options": "nosniff"}))
        except Exception as err:  # noqa: BLE001
            return _failure(err)


async def async_setup_art_api(hass) -> None:
    """Add private photo routes without changing existing configuration APIs."""
    for view in (V2ClientArtView(), V2ClientArtMutationView(), V2ClientArtImageView()):
        hass.http.register_view(view)
