"""Recommend one dashboard function without changing device selection."""
from __future__ import annotations

import re


# Prefer the appliance to its secondary controls, e.g. a camera to its lamp.
# A measurement, maintenance button or setting is never a substitute.
_DASHBOARD_DOMAINS = (
    "climate", "cover", "camera", "media_player", "light", "switch", "image",
    "timer", "scene", "script",
)
_AUXILIARY = re.compile(
    r"\b(?:status(?:licht|led|leuchte)?|indicator|indikator|kontrollleuchte|"
    r"backlight|display|child lock|kindersicherung|identify|identifizieren|"
    r"restart|neustart|reboot|firmware|update|diagnos\w*|debug|test|"
    r"power on behavior|einschaltverhalten|do not disturb|dnd)\b"
)


def suggested_entity_id(device, candidates: list[tuple], excluded: set[str]) -> str | None:
    """Rank the visible functions of one device. Leave ambiguous channels to the user."""
    if len(candidates) < 2 or getattr(device, "disabled_by", None) or getattr(device, "disabled", False):
        return None

    ranked = {}
    for entry, state in candidates:
        eid = entry.entity_id
        domain, _, object_id = eid.partition(".")
        if (domain not in _DASHBOARD_DOMAINS or eid in excluded or entry.disabled
                or getattr(entry, "hidden_by", None) or getattr(entry, "hidden", False)
                or getattr(entry, "entity_category", None)
                or entry.area_id and entry.area_id != device.area_id
                or state is None or state.state in (None, "", "unavailable", "unknown")):
            continue
        names = (object_id, entry.name, entry.original_name, state.name)
        if any(_AUXILIARY.search(re.sub(r"[\W_]+", " ", name.casefold())) for name in names if name):
            continue
        # HA integrations using entity names leave the main feature unnamed.
        primary = getattr(entry, "has_entity_name", False) and entry.original_name is None
        ranked[eid] = (not primary, _DASHBOARD_DOMAINS.index(domain))

    if not ranked:
        return None
    best = min(ranked.values())
    matches = [eid for eid, rank in ranked.items() if rank == best]
    return matches[0] if len(matches) == 1 else None
