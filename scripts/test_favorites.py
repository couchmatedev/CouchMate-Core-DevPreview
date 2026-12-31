#!/usr/bin/env python3
"""Exercise room recommendations without Home Assistant or user data."""
from __future__ import annotations

from copy import deepcopy
import importlib.util
from pathlib import Path
import unittest


SOURCE = Path(__file__).resolve().parents[1] / "custom_components" / "couchmate" / "favorites.py"
spec = importlib.util.spec_from_file_location("favorites", SOURCE)
favorites = importlib.util.module_from_spec(spec)
spec.loader.exec_module(favorites)


def item(key, name="", **attrs):
    return {"entity_id": key, "name": name, "attributes": attrs}


def ids(*entities):
    return [entry["entity_id"] for entry in favorites.recommend_lights(list(entities))]


class RoomFavoritesTests(unittest.TestCase):
    def test_prefers_main_and_table_then_color(self):
        lights = [
            item("light.a"),
            item("light.b", supported_color_modes=["brightness"]),
            item("light.c", supported_color_modes={"xy", "color_temp"}),
            item("light.d", "OG Esstisch"),
            item("light.e", "OG Deckenleuchte"),
        ]
        self.assertEqual(ids(*lights), ["light.e", "light.d", "light.c"])
        self.assertEqual(ids(*reversed(lights)), ids(*lights))
        self.assertEqual(ids(*lights[:3]), ["light.c", "light.b", "light.a"])

    def test_name_sources_and_languages(self):
        self.assertEqual(ids(
            item("light.a", "Stehleuchte"), item("light.b", friendly_name="Living room pendant"),
            dict(item("light.c"), device_name="Hauptlicht"), item("light.d", "Reading lamp"),
        ), ["light.c", "light.b", "light.a"])
        self.assertEqual(ids(item("light.dining_table"), item("light.ceiling")),
                         ["light.ceiling", "light.dining_table"])

    def test_switch_needs_a_lighting_hint(self):
        self.assertEqual(ids(
            item("switch.fridge"), item("switch.fan", "Deckenventilator"),
            item("switch.kitchen", "Küchensteckdose"), item("switch.table", "Esstisch"),
            item("switch.a", "Steckdose Leselampe"), item("switch.b", "Porch light"),
            dict(item("switch.c", "Steckdose"), device_name="Stehlampe"),
        ), ["switch.a", "switch.b", "switch.c"])

    def test_other_loads_on_lighting_devices(self):
        self.assertEqual(ids(
            dict(item("switch.fan", "Lüfter"), device_name="Badezimmerlicht"),
            dict(item("switch.outlet_2", "Heizung"), device_name="Licht"),
            item("switch.wohnzimmerlicht", "Lichtautomatik"),
            item("switch.pump", "Tischleuchte"),
            item("switch.kueche", "Küchenlicht"),
        ), ["switch.kueche"])

    def test_alternatives_retain_ranking_and_exclude_group_members(self):
        lights = [item(f"light.l{i}") for i in range(6)]
        lights.append(item("light.main", entity_id=["light.l1", "light.l4"]))
        ranked = favorites.ranked_lights(lights)
        self.assertEqual([entry["entity_id"] for entry in ranked], [
            "light.main", "light.l0", "light.l2", "light.l3", "light.l5",
        ])
        self.assertEqual(favorites.recommend_lights(lights), ranked[:3])

    def test_diagnostics_and_nonlighting_controls(self):
        self.assertEqual(ids(
            item("light.router_status_led"), item("light.a", "Router Kontrollleuchte"),
            item("light.lamp", "Statuslicht"), item("light.c", "Displaybeleuchtung"),
            item("light.indicator"), item("light.diagnose"), item("light.sensor_led"),
            item("switch.licht_automatik"), item("switch.light_timer"),
            item("switch.light_detector"), item("switch.a", "Stehlampe Kindersicherung"),
            item("switch.adaptive_lighting"), item("switch.b", "Deckenlicht Modus"),
            item("switch.c", "Deckenlampe Diagnose"), item("sensor.lamp"),
            item("scene.all_lights"), item("media_player.main_light"),
        ), [])

    def test_duplicate_entities_and_explicit_groups(self):
        a, b = item("light.a", "Deckenlicht"), item("light.b", "Lampe")
        group = item("light.g", entity_id=["light.a", "light.b", "light.a"])
        self.assertEqual(ids(a, a, b, group, group, item("light.table")),
                         ["light.g", "light.table"])
        self.assertEqual(ids(a, b, item("light.g", group_members=["light.a", "light.b"])), ["light.g"])
        self.assertEqual(ids(a, b, dict(item("light.g"), group_members=("light.a", "light.b"))), ["light.g"])

    def test_overlapping_groups_do_not_duplicate_members(self):
        self.assertEqual(ids(
            item("light.a"), item("light.b"), item("light.c"),
            item("light.ab", "Hauptlicht", entity_id=["light.a", "light.b"]),
            item("light.bc", entity_id=["light.b", "light.c"]),
        ), ["light.ab", "light.c"])

    def test_outer_group_precedes_nested_members(self):
        self.assertEqual(ids(
            item("light.a"), item("light.b"), item("light.c"),
            item("light.ab", "Deckenlicht", entity_id=["light.a", "light.b"]),
            item("light.abc", entity_id=["light.ab", "light.c"]),
        ), ["light.abc"])

    def test_foreign_excluded_or_unresolved_members_are_never_inferred(self):
        self.assertEqual(ids(
            item("light.a"), item("light.group", entity_id=["light.a", "light.other_room"]),
            item("light.parent", entity_id=["light.group"]),
            item("light.x", entity_id=["light.a", "sensor.unrelated"]),
            item("light.y", group_members=["light.a", "light.status_led"]),
            item("light.status_led"), dict(item("light.unknown"), platform="group"),
        ), ["light.a"])

    def test_cycles_and_self_loops_are_skipped(self):
        self.assertEqual(ids(
            item("light.a", entity_id=["light.b", "light.c"]), item("light.b", entity_id=["light.a"]),
            item("light.self", entity_id=["light.self"]), item("light.c"),
        ), ["light.c"])

    def test_deep_group_does_not_recurse(self):
        chain = [item("light.g0")] + [
            item(f"light.g{i}", entity_id=[f"light.g{i-1}"]) for i in range(1, 1501)
        ]
        self.assertEqual(ids(*chain), ["light.g1500"])

    def test_malformed_attributes_and_ids(self):
        self.assertEqual(ids(
            {}, {"entity_id": 1}, item("light."), item("switch."), item("light.x.extra"),
            item("light.invalid", group_members=[None]), item("light.empty", entity_id=[]),
            item("light.bad", entity_id=3), item("light.ok", supported_color_modes=[{}]),
        ), ["light.ok"])
        self.assertEqual(ids(), [])

    def test_pure_and_reason_contains_no_raw_fields(self):
        lights = [item("light.d", "Deckenlicht", secret="test"), item("light.b", "Esstisch")]
        original = deepcopy(lights)
        result = favorites.recommend_lights(lights)
        self.assertEqual(lights, original)
        self.assertEqual(len(result), 2)
        for suggestion in result:
            self.assertEqual(set(suggestion), {"entity_id", "reason"})
            self.assertTrue(suggestion["reason"].strip())
            self.assertNotIn("test", suggestion["reason"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
