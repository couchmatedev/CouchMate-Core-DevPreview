"""Lossless editing of a restricted profile's visible settings and tile orders."""
from __future__ import annotations

from copy import deepcopy
import re
from typing import Any
from uuid import UUID

from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .configuration import ValidationError, _dashboard_order
from .const import DOMAIN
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
_STUDIO = "studio_layouts"
_DASHBOARDS = {"@weather", "@energy", "@security"}


def has_studio(settings: dict) -> bool:
    companion = settings.get("companion")
    return isinstance(companion, dict) and _STUDIO in companion


def _rectangle(tile):
    return tile["x"], tile["y"], tile["w"], tile["h"]


def _studio_shape(layout, *, placeholders=False) -> bool:
    if not isinstance(layout, dict) or set(layout) != {"tiles"}:
        return False
    tiles = layout["tiles"]
    if not isinstance(tiles, list) or len(tiles) > 24:
        return False
    sources, occupied = set(), set()
    for tile in tiles:
        if not isinstance(tile, dict) or set(tile) != {"id", "x", "y", "w", "h"}:
            return False
        item = tile["id"]
        if not isinstance(item, str) or item in sources or (not item and not placeholders):
            return False
        if item:
            sources.add(item)
        x, y, w, h = _rectangle(tile)
        if (not all(type(n) is int for n in (x, y, w, h))
                or x < 0 or y < 0 or w < 2 or h < 2 or x + w > 12 or y + h > 8):
            return False
        cells = {(i, j) for i in range(x, x + w) for j in range(y, y + h)}
        if not occupied.isdisjoint(cells):
            return False
        occupied.update(cells)
    return True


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
        return cls(areas, entities, runtime=hass.data[DOMAIN])

    @classmethod
    def for_studio_profile(cls, hass, profile):
        """Use the same room and camera projection as an assigned device."""
        from .room_entities import _room_entities
        allowed = profile.get("allowed_area_ids")
        cameras = profile.get("allowed_camera_ids")
        if allowed is None and cameras is None:
            return cls.unrestricted_studio(hass)
        areas = frozenset(ar.async_get(hass).areas)
        if allowed is not None:
            areas = areas.intersection(allowed)
        entities = _room_entities(hass, areas, None if cameras is None else frozenset(cameras))
        return cls(areas, entities, runtime=hass.data[DOMAIN])

    @classmethod
    def unrestricted_studio(cls, hass):
        """Only regular room selections may be placed, never security-only cameras."""
        from .room_entities import _effective_client_entity_ids, entity_area
        registry, devices = er.async_get(hass), dr.async_get(hass)
        runtime = hass.data[DOMAIN]
        excluded = set(runtime.get("excluded_entities", ()))
        entities = {}
        for eid in _effective_client_entity_ids(hass, include_security=False):
            entry = registry.async_get(eid)
            if eid in excluded or not entry or entry.disabled or hass.states.get(eid) is None:
                continue
            device = devices.async_get(entry.device_id) if entry.device_id else None
            if area := entity_area(hass, eid, entry, device):
                entities[eid] = area
        return cls(frozenset(ar.async_get(hass).areas), entities, runtime=runtime, restricted=False)

    def __init__(self, areas, entities, *, runtime=None, restricted=True):
        self.areas = areas
        self.entities = entities
        self.restricted = restricted
        self.studio_areas = areas
        if runtime is None:
            return
        selected = set(runtime.get("selection_model", {}).get("areas", {}))
        selected.update(runtime.get("areas", []))
        selected.update(entities.values())
        self.studio_areas = areas.intersection(selected)

    def _studio_visible(self, area, item):
        return ((not self.restricted and item in _DASHBOARDS)
                or (self._card(area, item) and re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", item) is not None))

    def _studio_layouts(self, layouts):
        """Reserve hidden rectangles without exposing their sources."""
        return {
            area: {"tiles": [
                {**tile, "id": tile["id"] if self._studio_visible(area, tile["id"]) else ""}
                for tile in layout["tiles"]
            ]}
            for area, layout in layouts.items()
            if area in self.studio_areas and _studio_shape(layout)
        }

    def change_studio_room(self, settings, area, layout):
        """Edit just this area, including reserved cells, in a private copy."""
        if area not in self.studio_areas:
            raise PermissionError("outside profile scope")
        companion = settings.setdefault("companion", {})
        if not isinstance(companion, dict) or not isinstance(companion.setdefault(_STUDIO, {}), dict):
            raise ValidationError("invalid studio settings", path="settings.companion")
        layouts = companion[_STUDIO]
        if layout is None:
            layouts.pop(area, None)
        else:
            self._merge_studio(area, layout, layouts.get(area))
            layouts[area] = layout

    def _merge_studio(self, area, layout, previous):
        if not _studio_shape(layout, placeholders=True):
            raise ValidationError("invalid studio layout", path="settings.companion.studio_layouts")
        if area not in self.studio_areas:
            raise PermissionError("outside profile scope")
        hidden = {
            _rectangle(tile): tile
            for tile in previous["tiles"]
            if not self._studio_visible(area, tile["id"])
        } if _studio_shape(previous) else {}
        for tile in layout["tiles"]:
            if tile["id"] == "":
                # The client may echo an anonymized tile, never move or invent one.
                original = hidden.pop(_rectangle(tile), None)
                if original is None:
                    raise PermissionError("outside profile scope")
                tile["id"] = original["id"]
            elif not self._studio_visible(area, tile["id"]):
                raise PermissionError("outside profile scope")
        # Also support a client omitting placeholders. Reject edits which
        # would cover any reserved rectangle after restoring hidden tiles.
        layout["tiles"].extend(hidden.values())
        if not _studio_shape(layout):
            raise PermissionError("outside profile scope")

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
        if not self.restricted:
            result = deepcopy(settings)
            if has_studio(result):
                companion = result["companion"]
                layouts = companion.pop(_STUDIO)
                if isinstance(layouts, dict):
                    companion[_STUDIO] = self._studio_layouts(layouts)
            return result
        # Project only the typed settings used by the apps. Unknown fields
        # can contain private entity IDs and remain untouched in storage.
        result = {}
        if isinstance(values := settings.get("companion"), dict):
            companion = {}
            for key, value in values.items():
                if key == _STUDIO and isinstance(value, dict):
                    companion[key] = self._studio_layouts(value)
                elif key in _ROOM_LISTS and isinstance(value, list):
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
        if not isinstance(proposed, dict):
            raise PermissionError("outside profile scope")
        # Studio tiles have explicit coordinates, unlike reorderable lists. Keep
        # them out of _merge_changes, including on writes from older apps.
        original = deepcopy(stored)
        updated = deepcopy(proposed)
        saved = original["companion"].pop(_STUDIO) if has_studio(original) else None
        supplied = has_studio(updated)
        layouts = updated["companion"].pop(_STUDIO) if supplied else None
        if self.restricted:
            if self.settings(updated) != updated:
                raise PermissionError("outside profile scope")
            updated = _merge_changes(original, self.settings(original), updated)
        if not supplied and not isinstance(saved, dict):
            return updated
        if not isinstance(updated.setdefault("companion", {}), dict):
            raise ValidationError("must be an object", path="settings.companion")
        if not supplied:
            updated["companion"][_STUDIO] = saved
            return updated
        if not isinstance(layouts, dict):
            raise ValidationError("invalid studio layout", path="settings.companion.studio_layouts")
        saved = saved if isinstance(saved, dict) else {}
        for area, layout in layouts.items():
            self._merge_studio(area, layout, saved.get(area))
        # An explicit {} disables Studio in visible rooms only.
        layouts.update({area: value for area, value in saved.items() if area not in self.studio_areas})
        updated["companion"][_STUDIO] = layouts
        return updated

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
