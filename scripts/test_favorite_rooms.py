#!/usr/bin/env python3
"""Exercise the administrator preview, paired client snapshot and restart."""
from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime, timezone
from types import SimpleNamespace
import unittest

import test_flow_configuration as flow
from test_configurator_save import CONFIGURATOR, CORE, Request


class FavoriteRoomTests(unittest.IsolatedAsyncioTestCase):
    client_response = flow.FlowConfigurationTests.client_response

    async def asyncSetUp(self):
        await flow.FlowConfigurationTests.asyncSetUp(self)
        self.runtime = self.hass.data[CORE.DOMAIN]
        self.manager = self.runtime[CORE.CONFIGURATION_MANAGER]
        self.add_area("dining", "Essbereich")
        self.add_area("loft", "Dachstudio")
        self.add_area("garage", "Garage")
        self.add_item("light.table", "dining", "Esstisch")
        self.add_item("light.hanging", "dining", "Pendelleuchte")
        self.add_item("light.dining", "dining", "Tischgruppe", members=["light.table", "light.hanging"])
        self.add_item("light.ambient", "dining", "Leselicht", device_id="dimmer")
        self.add_item("switch.plug", "dining", "Steckdose", device_id="dimmer")
        self.add_item("media_player.tv", "dining", "TV")
        self.add_item("switch.attic", "loft", "Stehlampe")
        self.add_item("light.main", "loft", "Deckenlicht")
        self.add_item("light.status", "garage", "Status-LED")

    def add_area(self, room, name):
        self.hass.area_registry.areas[room] = SimpleNamespace(id=room, name=name)

    def add_item(self, eid, room, title, *, device_id=None, members=None):
        now = datetime.now(timezone.utc)
        if device_id:
            self.hass.device_registry.devices[device_id] = SimpleNamespace(
                id=device_id, area_id=room, name="Dimmer", name_by_user=None,
                manufacturer="Test", model="", disabled_by=None,
            )
        self.hass.entity_registry.entities[eid] = SimpleNamespace(
            entity_id=eid, area_id=None if device_id else room, device_id=device_id,
            name=title, original_name=title, disabled=False, device_class=None,
            icon=None, original_icon=None, unit_of_measurement=None,
            platform="group" if members else "test",
        )
        self.states[eid] = SimpleNamespace(
            entity_id=eid, name=title, state="off", attributes={"entity_id": members} if members else {},
            last_changed=now, last_updated=now,
        )

    async def get_data(self):
        return await CONFIGURATOR.CouchMateConfiguratorDataView().get(Request(self.hass, {}))

    async def preview(self):
        return {room["id"]: room["light_suggestions"] for room in (await self.get_data())["areas"]}

    async def save(self, payload):
        result = await CONFIGURATOR.CouchMateConfiguratorSaveView().post(Request(self.hass, payload))
        await self.hass.config_entries.drain()
        return result

    async def apply(self, choices):
        return await self.save({"favorites": choices})

    async def restart(self):
        await CORE.async_unload_entry(self.hass, self.entry)
        self.assertTrue(await CORE.async_setup_entry(self.hass, self.entry))
        self.runtime = self.hass.data[CORE.DOMAIN]
        self.manager = self.runtime[CORE.CONFIGURATION_MANAGER]

    async def test_preview_has_no_side_effects_and_is_admin_only(self):
        before = deepcopy(self.hass.persisted)
        data = await self.preview()
        self.assertEqual([x["entity_id"] for x in data["dining"]], ["light.dining", "light.ambient"])
        self.assertEqual(data["garage"], [])
        self.assertEqual(before, self.hass.persisted)
        request = Request(self.hass, {"favorites": {"loft": ["light.main"]}})
        request.get = lambda key: SimpleNamespace(is_admin=False)
        for method in (CONFIGURATOR.CouchMateConfiguratorDataView().get, CONFIGURATOR.CouchMateConfiguratorSaveView().post):
            self.assertEqual((await method(request))["error"], "admin_required")
        self.assertEqual(before, self.hass.persisted)

    async def test_only_confirmed_lights_reach_clients_and_survive_restart(self):
        result = await self.apply({"dining": ["light.ambient", "light.dining"]})
        self.assertEqual(result, {"success": True, "area_count": 1})
        self.assertFalse(self.hass.removed_panels)
        for restart in (False, True):
            if restart:
                await self.restart()
            response = await self.client_response()
            self.assertEqual(response["hero_entity_order"], {"dining": ["light.ambient", "light.dining"]})
            self.assertEqual({e["entity_id"] for e in response["entities"]}, {"light.ambient", "light.dining"})
            self.assertEqual(self.runtime["devices"], [])
            room = next(a for a in (await self.get_data())["areas"] if a["id"] == "dining")
            self.assertIsNone(room["light_suggestions"])
            self.assertEqual(room["hero_order"], ["light.ambient", "light.dining"])
            self.assertTrue(any(d.get("room_light") for d in room["devices"]))
            self.assertEqual(self.runtime["selection_model"], self.entry.data[CORE.CONF_SELECTION_MODEL])
            self.assertEqual(self.hass.persisted[CORE.STORAGE_KEY], self.entry.data)

    async def test_another_profile_or_empty_customization_protects_the_room(self):
        await self.save(self.payload)
        manual = deepcopy(self.runtime["selection_model"]["areas"]["kitchen"])
        other = await self.manager.async_create_profile("Gäste")
        await self.manager.async_update_profile(other["id"], settings={
            "companion": {"hero_center_order": {"loft": []}, "hero_hidden_entity_ids": {"loft": ["light.main"]}},
        })
        settings = {"companion": {"hero_entity_order": {"kitchen": []}, "hero_layouts": {"kitchen": {"device_card_style": "icon"}}},
                    "art_gallery": {"session_minutes": 480}}
        await self.manager.async_update_profile("default", settings=settings)
        before = self.manager.snapshot()
        preview = await self.preview()
        self.assertIsNone(preview["kitchen"])
        self.assertIsNone(preview["loft"])
        self.assertEqual((await self.apply({"loft": ["light.main"]}))["error"], "favorites_changed")
        self.assertTrue((await self.apply({"dining": ["light.ambient"]}))["success"])
        self.assertEqual(self.runtime["selection_model"]["areas"]["kitchen"], manual)
        self.assertEqual(self.manager.snapshot(), before)
        self.assertEqual((await self.client_response())["hero_entity_order"], {"kitchen": [], "dining": ["light.ambient"]})
        await self.restart()
        self.assertEqual(self.manager.snapshot(), before)
        self.assertEqual(self.runtime["selection_model"]["areas"]["kitchen"], manual)

    async def test_next_normal_save_keeps_empty_profile_order(self):
        await self.save(self.payload)
        await self.manager.async_update_profile("default", settings={"companion": {"hero_entity_order": {"kitchen": []}}})
        await self.apply({"loft": ["light.main"]})
        data = await self.get_data()
        kitchen = next(a for a in data["areas"] if a["id"] == "kitchen")
        self.assertTrue(kitchen["has_profile_order"])
        self.assertEqual(kitchen["hero_order"], [])
        draft = deepcopy(self.runtime["selection_model"])
        draft["areas"]["kitchen"].update(hero_order=["light.kitchen", "switch.kitchen"], preserve_profile_order=True)
        await self.save({"selection_model": draft})
        result = await self.client_response()
        self.assertEqual(result["hero_entity_order"], {"kitchen": [], "loft": ["light.main"]})

    async def test_device_entity_with_override_belongs_to_one_room_only(self):
        self.hass.device_registry.devices["dimmer"].area_id = "garage"
        self.hass.entity_registry.entities["light.ambient"].area_id = "dining"
        await self.apply({"dining": ["light.ambient"]})
        data = await self.get_data()
        rooms = [a["id"] for a in data["areas"] for device in a["devices"]
                 for e in device["entities"] if e["entity_id"] == "light.ambient" and e["selected"]]
        self.assertEqual(rooms, ["dining"])

    async def test_layout_and_hidden_areas_stay_untouched(self):
        await self.manager.async_update_profile("default", settings={"companion": {
            "known_room_ids": ["garage", "kitchen"], "enabled_room_ids": ["kitchen"],
            "hero_slot_selections": {"dining": {"climate": "climate.dining"}},
        }})
        await self.manager.async_update_client_dashboard_layout(
            "apple-tv", {"scope": "widgets", "room_id": "hero|loft", "order": ["light.main"],
                         "base_revision": self.manager.snapshot()["revision"], "profile_id": "default"})
        self.assertEqual(set((await self.preview()).values()), {None})

    async def test_stale_batch_is_atomic(self):
        await self.preview()
        await self.manager.async_update_profile("default", settings={"companion": {"hero_card_sizes": {"dining": {"light.table": "large"}}}})
        before = deepcopy(self.hass.persisted)
        result = await self.apply({"loft": ["light.main"], "dining": ["light.ambient"]})
        self.assertEqual(result["error"], "favorites_changed")
        self.assertEqual(before, self.hass.persisted)
        self.assertEqual(self.runtime["explicit_entities"], [])

    async def test_two_confirmations_cannot_overwrite_one_another(self):
        results = await asyncio.gather(self.apply({"loft": ["light.main"]}), self.apply({"loft": ["switch.attic"]}))
        self.assertEqual(sum(r.get("success", False) for r in results), 1)
        self.assertEqual(len(self.runtime["explicit_entities"]), 1)

    async def test_cross_room_invalid_and_forged_ids_rejected_together(self):
        for choices in (None, {}, [], {"loft": []}, {"loft": "light.main"}, {"loft": [{}]},
                        {"loft": ["light.main"]*2}, {"loft": ["light.main"]*4}, {"missing": ["light.main"]},
                        {"dining": ["light.main"]}, {"dining": ["media_player.tv"]},
                        {"dining": ["switch.plug"]}, {"dining": ["light.dining", "light.table"]}):
            self.assertIn("error", await self.apply(choices))
        self.assertIn("error", await self.save({"favorites": {"loft": ["light.main"]}, "selection_model": {}}))
        self.assertEqual(self.runtime["explicit_entities"], [])

    async def test_legacy_and_exclusions_survive_restart(self):
        self.runtime.update(areas=["kitchen"], excluded_entities=["switch.kitchen"], explicit_entities=["light.ambient"])
        self.assertIsNone((await self.preview())["dining"])
        self.assertIsNone((await self.preview())["kitchen"])
        await self.apply({"loft": ["light.main"]})
        await self.restart()
        self.assertEqual(self.runtime["areas"], ["kitchen"])
        self.assertEqual(self.runtime["excluded_entities"], ["switch.kitchen"])
        self.assertEqual(set(self.runtime["entities"]), {"light.kitchen", "light.ambient", "light.main"})

    async def test_ineligible_entity_or_group_is_rechecked(self):
        entity = self.hass.entity_registry.entities["light.table"]
        for key, value in (("hidden_by", "user"), ("disabled", True), ("entity_category", "diagnostic"), ("area_id", "garage")):
            old = getattr(entity, key, None)
            setattr(entity, key, value)
            self.assertIn("error", await self.apply({"dining": ["light.dining"]}))
            setattr(entity, key, old)
        self.states["light.table"].state = "unavailable"
        self.assertIn("error", await self.apply({"dining": ["light.dining"]}))
        self.states["light.table"].state = "off"
        self.runtime["excluded_entities"] = ["light.table"]
        self.assertIsNone((await self.preview())["dining"])

    async def test_group_can_be_modified_and_removed_in_normal_editor(self):
        await self.apply({"dining": ["light.dining", "light.ambient"]})
        await self.save({"selection_model": {"areas": {"dining": {
            "room_lights": ["light.dining", "light.main"], "hero_order": ["light.dining"]
        }}}})
        await self.restart()
        self.assertEqual({e["entity_id"] for e in (await self.client_response())["entities"]}, {"light.dining"})
        await self.save({"selection_model": {"areas": {}}})
        self.assertEqual((await self.client_response())["entities"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
