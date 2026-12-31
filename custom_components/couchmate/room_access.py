"""Profile-level authorization for paired clients, independent of presentation."""
from __future__ import annotations

from homeassistant.helpers import area_registry as ar

from .const import CONFIGURATION_MANAGER, DOMAIN


def _access(hass, client_id: str) -> tuple[str, frozenset[str] | None]:
    manager = hass.data.get(DOMAIN, {}).get(CONFIGURATION_MANAGER)
    if manager is None:
        return "", frozenset()
    profile_id, allowed = manager.room_access(client_id)
    if allowed is not None:
        allowed = allowed.intersection(ar.async_get(hass).areas)
    elif manager.camera_access(client_id) is not None:
        # All rooms with a camera allowlist still need the restricted
        # projection. Include future rooms without enabling global feeds.
        allowed = frozenset(ar.async_get(hass).areas)
    return profile_id, allowed


def client_areas(hass, client_id: str) -> frozenset[str] | None:
    """Only None means unrestricted. An empty set grants no room access."""
    return _access(hass, client_id)[1]


def client_cameras(hass, client_id: str) -> frozenset[str] | None:
    """Further narrow a client's room selection to permitted image sources."""
    manager = hass.data.get(DOMAIN, {}).get(CONFIGURATION_MANAGER)
    return manager.camera_access(client_id) if manager is not None else frozenset()


def access_fields(hass, client_id: str) -> dict:
    """Match independently polled snapshots, including an explicit empty list."""
    profile_id, areas = _access(hass, client_id)
    result = {
        "room_access_profile_id": profile_id,
        "room_access_restricted": areas is not None,
    }
    if areas is not None:
        result["room_access_area_ids"] = sorted(areas)
    return result
