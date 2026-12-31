"""Lossless editing of a restricted profile's visible settings and tile orders."""
from __future__ import annotations

from copy import deepcopy
from typing import Any
from uuid import UUID

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .configuration import ValidationError, _dashboard_order
from .room_access import client_areas
from .washdata import washdata_entry_id

_ROOM_LISTS = {"enabled_room_ids", "known_room_ids"}
_CARD_LISTS = {"hero_entity_order", "hero_center_order", "hero_hidden_entity_ids"}
_STYLES = {
    "thermostat_card_style": ("ring", "full", "full_vertical", "compact", "hidden"),
    "device_card_style": ("bubble", "tile", "toggle", "icon"),
    "media_card_style": ("transport", "compact"),
    "camera_card_style": ("large", "compact"),
}
_APPEARANCE = {
    "panel_preset": ("black", "graphite", "ocean", "midnight", "plum", "cocoa"),
    "hero_glow_color": ("couchMate", "ice", "blue", "violet", "amber", "white"),
    "text_color": ("white", "black", "couchMate", "ice", "amber", "violet"),
}
_ART = {"frame": ("black", "walnut", "oak", "none"), "mat": ("charcoal", "warm", "black", "none")}


def _photo_id(value) -> bool:
    try:
        return isinstance(value, str) and str(UUID(value)) == value.lower()
    except ValueError:
        return False


def _visible_order(order, allowed):
    return [v for v in order if isinstance(v, str) and allowed(v)]


def _merge_order(saved, values, visible):
    """Keep excluded IDs in their slots, even when reordering accessible ones."""
    remaining = iter(values)
    result = []
    for item in saved:
        value = next(remaining, None) if visible(item) else item
        if value is not None:
            result.append(value)
    return result + list(remaining)


def _merge_changes(saved, before, after):
    """Modify only fields that participated in the public projection."""
    if before == after:
        return saved
    if isinstance(saved, dict) and isinstance(before, dict) and isinstance(after, dict):
        result = deepcopy(saved)
        for key in before.keys() | after.keys():
            if key in before and key not in after:
                old = before[key]
                if isinstance(old, (dict, list)):
                    kept = _merge_changes(saved.get(key), old, type(old)())
                    if kept:
                        result[key] = kept
                        continue
                result.pop(key, None)
            elif key in before:
                result[key] = _merge_changes(saved.get(key), before[key], after[key])
            elif key in after:
                result[key] = after[key]
        return result
    if isinstance(saved, list) and isinstance(before, list) and isinstance(after, list):
        return _merge_order(saved, after, lambda key: key in before)
    return after


class RoomLayout:
    """One immutable view of the current HA area and entity assignments."""

    @classmethod
    def for_client(cls, hass, client_id):
        areas = client_areas(hass, client_id)
        if areas is None:
            return None
        from .room_entities import allowed_entities
        entities = allowed_entities(hass, areas, client_id) if areas else {}
        # The designer also stores a synthetic card ID for a WashData appliance.
        for eid, area in list(entities.items()):
            entry = er.async_get(hass).async_get(eid)
            device = dr.async_get(hass).async_get(entry.device_id) if entry and entry.device_id else None
            if device and washdata_entry_id(device) is not None:
                entities["washdata:" + device.id] = area
        return cls(areas, entities)

    def __init__(self, areas, entities):
        self.areas = areas
        self.entities = entities

    def _room(self, key: Any) -> bool:
        return isinstance(key, str) and key.removeprefix("core:area:") in self.areas

    def _card(self, area, item):
        return isinstance(item, str) and self.entities.get(item) == area

    def _room_map(self, key, values):
        result = {}
        for area, value in values.items():
            if area not in self.areas:
                continue
            if key in _CARD_LISTS and isinstance(value, list):
                result[area] = _visible_order(value, lambda item: self._card(area, item))
            elif isinstance(value, dict):
                if key == "hero_layouts":
                    result[area] = {k: v for k, v in value.items() if v in _STYLES.get(k, ())}
                elif key == "hero_slot_selections":
                    result[area] = {k: v for k, v in value.items()
                                    if k in ("camera", "climate") and self._card(area, v)}
                elif key == "hero_card_sizes":
                    result[area] = {k: v for k, v in value.items()
                                    if self._card(area, k) and v in ("compact", "standard", "large", "xl", "xxl")}
        return result

    def settings(self, settings: dict) -> dict:
        # Project only the typed settings used by the apps. Unknown fields
        # can contain private entity IDs and remain untouched in storage.
        result = {}
        if isinstance(values := settings.get("companion"), dict):
            companion = {}
            for key, value in values.items():
                if key in _ROOM_LISTS and isinstance(value, list):
                    companion[key] = _visible_order(value, self._room)
                elif key == "hero_room_id" and (value == "" or self._room(value)):
                    companion[key] = value
                elif isinstance(value, dict) and key in _CARD_LISTS | {
                    "hero_layouts", "hero_card_sizes", "hero_slot_selections"
                }:
                    companion[key] = self._room_map(key, value)
                elif key in ("panel_transparency", "hero_panel_transparency", "hero_glow_intensity",
                             "hero_layout_version") and type(value) in (float, int):
                    companion[key] = value
                elif value in _APPEARANCE.get(key, ()):
                    companion[key] = value
            result["companion"] = companion
        if isinstance(values := settings.get("art_gallery"), dict):
            art = {}
            for key, value in values.items():
                if key == "photo_order" and isinstance(value, list):
                    art[key] = _visible_order(value, _photo_id)
                elif key in ("brightness_percent", "interval_seconds", "session_minutes") and type(value) in (float, int):
                    art[key] = value
                elif value in _ART.get(key, ()):
                    art[key] = value
            result["art_gallery"] = art
        return result

    def merge_settings(self, stored: dict, proposed: Any) -> dict:
        if not isinstance(proposed, dict) or self.settings(proposed) != proposed:
            raise PermissionError("outside profile scope")
        return _merge_changes(stored, self.settings(stored), proposed)

    def layout(self, layout: dict) -> dict:
        result = {k: layout[k] for k in ("revision", "profile_id") if k in layout}
        result["room_order"] = _visible_order(layout["room_order"], self._room)
        result["widget_orders"] = {}
        for key, items in layout["widget_orders"].items():
            area = key.removeprefix("hero|").removeprefix("core:area:")
            if area in self.areas:
                result["widget_orders"][key] = _visible_order(items, lambda item: self._card(area, item))
        return result

    def merge_order(self, stored: dict, update: dict) -> dict:
        order = _dashboard_order(update.get("order"), path="order")
        if update.get("scope") == "rooms":
            visible = self._room
            saved = stored["room_order"]
        elif update.get("scope") == "widgets" and isinstance(key := update.get("room_id"), str):
            area = key.removeprefix("hero|").removeprefix("core:area:")
            if area not in self.areas:
                raise PermissionError("outside profile scope")
            saved = stored["widget_orders"].get(key, [])
            def visible(item):
                return self._card(area, item)
        else:
            raise ValidationError("invalid scope", path="scope")
        if not all(map(visible, order)):
            raise PermissionError("outside profile scope")
        return {**update, "order": _merge_order(saved, order, visible)}
