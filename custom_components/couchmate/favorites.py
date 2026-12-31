"""Suggest up to three lighting controls from one room's eligible entities."""
from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Mapping
import re


_COLOR = {"hs", "xy", "rgb", "rgbw", "rgbww"}
_DIMMABLE = _COLOR | {"brightness", "white", "color_temp"}
# Check the object ID as well as local names. An entity named "LED" on a
# router, for example, can still have an object ID like "router_status_led".
_AUXILIARY = re.compile(
    r"\b(?:auto|automati\w*|\w*automatik|adaptive|diagnos\w*|indicator\w*|indikator\w*|"
    r"status\w*|\w*status|signal\w*|feedback|identify|identifi\w*|notification\w*|"
    r"kontroll\w*|backlight|display\w*|child lock|kindersicherung|"
    r"sensor\w*|\w*sensor|motion|bewegungsmelder|detector|detektion|"
    r"firmware|update|restart|neustart|test|debug|timer|modus|mode|"
    r"power on|einschaltverhalten|do not disturb|dnd|warnlicht|warnleuchte|"
    r"\w*lichtschranke|schwellenwert|threshold|inver\w*|pairing|blink\w*)\b"
)
_OTHER_LOAD = re.compile(
    r"\b(?:fan|heater|kettle|oven|pump|coffee|\w*ventilator|\w*lüfter|\w*luefter|"
    r"\w*heizung|\w*pumpe|wasserkocher|kaffeemaschine|\w*ofen|steckdosenleiste)\b"
)
_SWITCH_LIGHT = re.compile(
    r"\b(?:\w*(?:licht|lampe|lampen|leuchte|leuchten|beleuchtung|lichterkette)|"
    r"lights?|lighting|lamps?|bulbs?|spotlights?|downlights?|led strip|led band)\b"
)
_MAIN = re.compile(r"\b(?:haupt\w*|main|zentral\w*|decken\w*|decke|ceiling|overhead)\b")
_TABLE = re.compile(r"\b(?:esstisch\w*|tisch\w*|pendel\w*|table|pendant|dining table)\b")


def _rank(candidate: dict) -> tuple[int, str] | None:
    entity_id = candidate["entity_id"]
    domain, _, object_id = entity_id.partition(".")
    attrs = candidate.get("attributes") or {}
    names = (candidate.get("name"), candidate.get("device_name"), attrs.get("friendly_name"), object_id)
    text = " ".join(name for name in names if isinstance(name, str))
    text = re.sub(r"(?<=[a-zäöü])(?=[A-ZÄÖÜ])", " ", text)
    text = re.sub(r"[_\W\d]+", " ", text.casefold())
    if _AUXILIARY.search(text):
        return None

    if domain == "switch":
        if _OTHER_LOAD.search(text) or not _SWITCH_LIGHT.search(text):
            return None
        score, reason = 0, "Schalter für Beleuchtung"
    else:
        modes = attrs.get("supported_color_modes")
        modes = modes if isinstance(modes, (list, tuple, set, frozenset)) else ()
        modes = {mode for mode in modes if isinstance(mode, str)}
        if modes & _COLOR:
            score, reason = 16, "Farbe und Helligkeit einstellbar"
        elif modes & _DIMMABLE or (not modes and isinstance(attrs.get("brightness"), int)):
            score, reason = 14, "Dimmbares Licht"
        else:
            score, reason = 10, "Licht im Raum"

    if _MAIN.search(text):
        return score + 40, "Haupt- oder Deckenlicht"
    if _TABLE.search(text):
        return score + 25, "Tisch- oder Pendelleuchte"
    return score, reason


def _members(candidate: dict) -> set[str] | None:
    """Only trust explicit membership lists. Unknown members cannot be inferred."""
    attrs = candidate.get("attributes") or {}
    members = set()
    for source, key in ((attrs, "entity_id"), (attrs, "group_members"), (candidate, "group_members")):
        if key not in source:
            continue
        values = source[key]
        if isinstance(values, str):
            values = [values]
        if not isinstance(values, (list, tuple, set, frozenset)) or not values:
            return None
        for member in values:
            if not isinstance(member, str):
                return None
            members.add(member)
    if candidate.get("platform") == "group" and not members:
        return None
    return members


def ranked_lights(candidates: list[dict]) -> list[dict]:
    """Rank eligible room controls without changing the selection or sharing devices.

    A group only qualifies after all its members have qualified in this room.
    An unresolved member, including a cycle, leaves that group out of the list.
    """
    ranks: dict[str, tuple[int, str]] = {}
    groups: dict[str, set[str]] = {}
    parents: dict[str, list[str]] = defaultdict(list)
    ready: deque[str] = deque()
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            continue
        entity_id = candidate.get("entity_id")
        if not isinstance(entity_id, str) or not re.fullmatch(r"(light|switch)\.[a-z0-9_]+", entity_id):
            continue
        if entity_id in ranks or not isinstance(candidate.get("attributes") or {}, Mapping):
            continue
        rank = _rank(candidate)
        members = _members(candidate)
        if rank is None or members is None:
            continue
        ranks[entity_id] = rank
        if members:
            groups[entity_id] = members
            for member in members:
                parents[member].append(entity_id)
        else:
            ready.append(entity_id)

    # Work from individual lights up to their containing groups, without
    # recursion. An enclosing group always precedes its own members.
    pending = {key: len(members) for key, members in groups.items()}
    leaves: dict[str, set[str]] = {}
    depth: dict[str, int] = {}
    while ready:
        key = ready.popleft()
        if key in groups:
            leaves[key] = set().union(*(leaves[member] for member in groups[key]))
            depth[key] = 1 + max(depth[member] for member in groups[key])
        else:
            leaves[key] = {key}
            depth[key] = 0
        for parent in parents[key]:
            pending[parent] -= 1
            if not pending[parent]:
                ready.append(parent)

    suggestions = []
    used = set()
    for key in sorted(leaves, key=lambda k: (-depth[k], -ranks[k][0], -len(leaves[k]), k)):
        if not used.isdisjoint(leaves[key]):
            continue
        used.update(leaves[key])
        reason = "Lichtgruppe" if key in groups else ranks[key][1]
        suggestions.append({"entity_id": key, "reason": reason})
    return suggestions


def recommend_lights(candidates: list[dict]) -> list[dict]:
    """Preselect the first three controls in the room's ranked list."""
    return ranked_lights(candidates)[:3]
