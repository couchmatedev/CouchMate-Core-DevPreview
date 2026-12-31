#!/usr/bin/env python3
"""Exercise restricted profiles against the real room projection and REST handlers."""
from __future__ import annotations

from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import test_flow_configuration as flow
import test_favorite_rooms as favorites

API, CORE = flow.API, flow.CORE


class RoomAccessTests(unittest.IsolatedAsyncioTestCase):
    add_area = favorites.FavoriteRoomTests.add_area
    add_item = favorites.FavoriteRoomTests.add_item
    add_timer = flow.FlowConfigurationTests.add_timer
    add_washdata_device = flow.FlowConfigurationTests.add_washdata_device

    async def asyncSetUp(self):
        await flow.FlowConfigurationTests.asyncSetUp(self)
        self.runtime = self.hass.data[CORE.DOMAIN]
        self.manager = self.runtime[CORE.CONFIGURATION_MANAGER]
        self.add_area("private", "Private")
        self.add_timer()
        self.washer = self.add_washdata_device()
        for domain in ("media_player", "light", "climate", "sensor", "camera", "image",
                       "cover", "alarm_control_panel", "scene", "script"):
            for room in ("kitchen", "private"):
                eid = f"{domain}.{room}"
                if eid not in self.states:
                    self.add_item(eid, room, eid)
        self.add_item("camera.security_only", "kitchen", "Security dashboard")
        self.add_item("switch.unassigned", None, "Unassigned")
        self.add_item("light.not_selected", "kitchen", "Not selected")
        self.add_item("switch.disabled", "kitchen", "Disabled")
        self.hass.entity_registry.entities["switch.disabled"].disabled = True
        selected = [eid for eid in self.states if eid not in {"camera.security_only", "light.not_selected"}]
        self.runtime.update({
            "entities": selected, "explicit_entities": selected,
            "devices": ["lamp"], "weather_entity": "weather.private",
            "selection_model": {
                "areas": {
                    "kitchen": {
                        "hero_order": ["light.kitchen", "light.private"],
                        "flow_entities": ["media_player.kitchen", "light.private", "script.kitchen"],
                        "hero_right_entities": ["cover.kitchen", "cover.private", "scene.kitchen"],
                        "timer_entities": ["timer.cooking"], "washdata_devices": ["washer"],
                    },
                    "private": {
                        "thermostat_card_style": "full", "flow_mode": "custom",
                        "hero_order": ["light.private"], "flow_entities": ["light.private"],
                    },
                },
                "security_dashboard": {
                    "enabled": True, "alarm_entity_ids": ["alarm_control_panel.kitchen"],
                    "camera_entity_ids": ["camera.private", "camera.security_only"],
                },
                "energy_dashboard": {"enabled": True},
            },
            "room_temperatures": {"kitchen": "sensor.private", "private": "sensor.kitchen"},
            "room_humidities": {"kitchen": "sensor.kitchen", "private": "sensor.private"},
            "room_climates": {"kitchen": "climate.kitchen", "private": "climate.private"},
        })
        profile = await self.manager.async_create_profile("Guest", allowed_area_ids=["kitchen"])
        self.pid = profile["id"]
        await self.manager.async_update_profile(self.pid, settings={"companion": {
            "hero_layouts": {i: {"device_card_style": "tile"} for i in ("kitchen", "private")},
            "hero_entity_order": {"kitchen": ["light.kitchen", "light.private"], "private": ["light.private"]},
        }})
        await self.manager.async_assign_profile("guest", self.pid)
        self.hass.services.async_call = AsyncMock()
        self.runtime[CORE.PAIRING_MANAGER] = SimpleNamespace(
            async_validate_client_token=AsyncMock(side_effect=lambda token: token),
            client_has_capability=lambda client, cap: client in ("phone", "guest"),
            client_info=lambda client: {"client_id": client, "capabilities": []},
        )
        self.diagnostics = SimpleNamespace(pending_for_target=lambda client: None)
        self.runtime[CORE.DIAGNOSTICS_MANAGER] = self.diagnostics

    def request(self, data=None, client="guest"):
        return SimpleNamespace(
            app={"hass": self.hass}, headers={"Authorization": "Bearer " + client},
            json=AsyncMock(return_value=data), query={}, get=lambda key: SimpleNamespace(is_admin=False),
        )

    async def entities(self, client="guest"):
        return await API.CouchMateClientEntitiesView().get(self.request(client=client))

    async def service(self, domain, service, ids, data=None, client="guest"):
        return await API.CouchMateClientServiceView().post(self.request(
            {"domain": domain, "service": service, "entity_ids": ids, "data": data or {}}, client
        ))

    async def test_only_room_data_and_explicit_ids_including_helper_assignments(self):
        self.states["media_player.kitchen"].attributes.update({
            "volume_level": 0.3, "media_title": "Playing", "entity_picture": "/api/private",
            "media_content_id": "https://private/path", "secret": {"attributes": "private"},
            "media_artist": {"secret": "private"}, "source_list": ["private"],
            "media_album_name": "Kitchen - camera.private",
        })
        result = await self.entities()
        self.assertNotIn("private", repr(result))
        self.assertTrue(result["room_access_restricted"])
        self.assertEqual(result["room_access_profile_id"], self.pid)
        self.assertEqual(result["room_access_area_ids"], ["kitchen"])
        self.assertEqual(result["areas"], [{"id": "kitchen", "name": "Kitchen"}])
        by_id = {entity["entity_id"]: entity for entity in result["entities"]}
        self.assertIn("light.kitchen", by_id)
        self.assertEqual(by_id["timer.cooking"]["area_id"], "kitchen")
        self.assertEqual(result["washdata_appliances"][0]["device_id"], "washer")
        self.assertEqual(by_id["media_player.kitchen"]["attributes"], {"volume_level": 0.3, "media_title": "Playing"})
        self.assertEqual(result["full_device_ids"], [])
        self.assertEqual(set(result["explicit_entity_ids"]), set(by_id))
        self.assertEqual(result["count"], len(by_id))
        self.assertEqual(result["count"], (await API.CouchMateClientInfoView().get(self.request()))["entities_count"])
        self.assertEqual(result["hero_entity_order"], {"kitchen": ["light.kitchen"]})
        self.assertEqual(result["hero_right_entity_order"], {"kitchen": ["cover.kitchen"]})
        self.assertEqual(result["flow_entity_order"], {"kitchen": ["media_player.kitchen"]})
        self.assertEqual(result["room_temperature_entity_ids"], {})
        self.assertEqual(result["room_humidity_entity_ids"], {"kitchen": "sensor.kitchen"})
        self.assertEqual(result["room_climate_entity_ids"], {"kitchen": "climate.kitchen"})
        self.assertFalse(result["security_dashboard"]["enabled"])
        self.assertFalse(result["energy_dashboard"]["enabled"])
        self.assertIsNone(result["weather"])
        self.assertIsNone(result["diagnostic_screenshot_request"])
        for eid in ("scene.kitchen", "script.kitchen", "alarm_control_panel.kitchen",
                    "switch.unassigned", "switch.disabled", "light.not_selected", "camera.security_only"):
            self.assertNotIn(eid, by_id)
        self.hass.services.async_call.assert_not_called()

    async def test_empty_missing_and_deleted_room_fail_closed_without_affecting_other_clients(self):
        self.runtime["selection_model"].pop("energy_dashboard")
        owner = await self.entities("owner")
        self.assertFalse(owner["room_access_restricted"])
        self.assertNotIn("room_access_area_ids", owner)
        self.assertIn("light.private", repr(owner))
        self.hass.area_registry.areas.pop("kitchen")
        self.assertEqual((await self.entities())["entities"], [])
        self.add_area("kitchen", "Kitchen")
        await self.manager.async_update_profile(self.pid, allowed_area_ids=[])
        self.assertEqual((await self.entities())["room_access_area_ids"], [])
        self.assertEqual((await self.entities())["entities"], [])
        self.runtime.pop(CORE.CONFIGURATION_MANAGER)
        self.assertEqual((await self.entities("owner"))["entities"], [])
        self.assertIn("error", await self.service("light", "toggle", ["light.kitchen"]))

    async def test_room_scope_is_rechecked_against_registry_and_assignments_each_time(self):
        self.hass.entity_registry.entities["light.kitchen"].area_id = "private"
        self.washer.area_id = "private"
        self.assertNotIn("light.kitchen", (await self.entities())["explicit_entity_ids"])
        self.assertEqual((await self.entities())["washdata_appliances"], [])
        self.assertIn("error", await self.service("light", "toggle", ["light.kitchen"]))
        await self.manager.async_update_profile(self.pid, allowed_area_ids=["private"])
        self.assertTrue((await self.service("light", "toggle", ["light.kitchen"]))["success"])
        self.assertIn("error", await self.service("switch", "toggle", ["switch.kitchen"]))

    async def test_service_calls_reject_mixed_and_indirect_targets_atomically(self):
        for domain, action, ids, data in (
            ("light", "toggle", ["light.kitchen", "light.private"], {}),
            ("light", "toggle", ["light.kitchen"], {"entity_id": ["light.private"]}),
            ("light", "turn_on", ["light.kitchen"], {"area_id": "private"}),
            ("switch", "turn_on", ["switch.kitchen"], {"target": {"device_id": "hidden"}}),
            ("media_player", "volume_set", ["media_player.kitchen"], {"volume_level": {"entity_id": "private"}}),
            ("media_player", "media_play", ["media_player.private"], {}),
            ("timer", "start", ["timer.cooking"], {"area_id": "private"}),
            ("scene", "turn_on", ["scene.kitchen"], {}),
            ("script", "turn_on", ["script.kitchen"], {}),
            ("alarm_control_panel", "alarm_disarm", ["alarm_control_panel.kitchen"], {}),
        ):
            self.assertIn("error", await self.service(domain, action, ids, data))
        self.hass.services.async_call.assert_not_called()
        for domain, action, eid, data in (
            ("media_player", "volume_set", "media_player.kitchen", {"volume_level": "0.3"}),
            ("media_player", "volume_mute", "media_player.kitchen", {"is_volume_muted": "true"}),
            ("light", "toggle", "light.kitchen", {}),
            ("light", "turn_on", "light.kitchen", {"brightness_pct": "65"}),
            ("timer", "start", "timer.cooking", {"duration": 30}),
            ("climate", "set_hvac_mode", "climate.kitchen", {"hvac_mode": "heat"}),
            ("cover", "set_cover_position", "cover.kitchen", {"position": "20"}),
        ):
            self.assertTrue((await self.service(domain, action, [eid], data))["success"])
        self.assertEqual(self.hass.services.async_call.await_count, 7)

    async def test_unverifiable_helpers_and_disabled_devices_never_become_targets(self):
        for platform in ("template", "group", "switch_as_x"):
            self.hass.entity_registry.entities["switch.kitchen"].platform = platform
            self.assertIn("error", await self.service("switch", "toggle", ["switch.kitchen"]))
        self.hass.device_registry.devices["lamp"].disabled_by = "user"
        self.assertIn("error", await self.service("light", "toggle", ["light.kitchen"]))
        self.hass.services.async_call.assert_not_called()

    async def test_nested_light_group_and_mixed_media_zones(self):
        self.add_item("light.bundle", "kitchen", "Together", members=["light.not_selected"])
        self.add_item("light.group", "kitchen", "Group", members=["light.kitchen", "light.bundle"])
        self.runtime["explicit_entities"].append("light.group")
        self.assertTrue((await self.service("light", "toggle", ["light.group"]))["success"])
        self.assertIn("error", await self.service("light", "toggle", ["light.not_selected"]))
        for member in ("light.private", "light.missing", "light.group"):
            self.states["light.bundle"].attributes["entity_id"] = [member]
            self.assertIn("error", await self.service("light", "toggle", ["light.group"]))
        self.states["media_player.private"].attributes["group_members"] = ["media_player.private", "media_player.kitchen"]
        self.assertNotIn("media_player.kitchen", (await self.entities())["explicit_entity_ids"])
        self.assertIn("error", await self.service("media_player", "media_pause", ["media_player.kitchen"]))

    async def test_snapshot_stream_and_mid_request_reassignment(self):
        view = API.CouchMateClientSnapshotView()
        stream = API.CouchMateClientStreamView()
        image = AsyncMock(return_value=SimpleNamespace(content=b"test", content_type="image/jpeg"))
        hls = AsyncMock(return_value="/stream")
        with patch.object(API, "async_get_camera_image", image), patch.object(API, "async_request_stream", hls), \
                patch.object(API.web, "Response", lambda **kwargs: kwargs):
            for eid in ("image.private", "camera.private", "camera.security_only"):
                self.assertIn("error", await view.get(self.request(), eid))
            self.assertIn("error", await stream.post(self.request(), "camera.private"))
            image.assert_not_called()
            hls.assert_not_called()
            self.assertEqual((await view.get(self.request(), "camera.kitchen"))["body"], b"test")
            self.assertIn("error", await stream.post(self.request(), "camera.kitchen"))
            hls.assert_not_called()
            self.assertEqual((await stream.post(self.request(client="owner"), "camera.kitchen"))["url"], "/stream")

            async def change(*args, **kwargs):
                await self.manager.async_assign_profile("owner", self.pid)
                return "/stream"
            hls.side_effect = change
            self.assertIn("error", await stream.post(self.request(client="owner"), "camera.kitchen"))

            async def revoke(*args, **kwargs):
                await self.manager.async_update_profile(self.pid, allowed_area_ids=[])
                return SimpleNamespace(content=b"test", content_type="image/jpeg")
            image.side_effect = revoke
            self.assertIn("error", await view.get(self.request(), "camera.kitchen"))

    async def test_restricted_diagnostics_on_both_ends_and_after_reassignment(self):
        targets = API.CouchMateClientDiagnosticScreenshotsView()
        result = API.CouchMateClientDiagnosticScreenshotResultView()
        upload = API.CouchMateClientDiagnosticScreenshotUploadView()
        self.assertIn("error", await targets.get(self.request()))
        self.assertIn("error", await targets.post(self.request({"target_client_id": "guest"}, "phone")))
        self.assertIn("error", await upload.put(self.request(), "request"))
        self.diagnostics.request_for_requester = lambda *_: SimpleNamespace(target_client_id="guest")
        self.assertIn("error", await result.get(self.request(client="phone"), "request"))
        self.diagnostics.pending_for_target = lambda cid: SimpleNamespace(requester_client_id="guest")
        self.runtime["selection_model"].pop("energy_dashboard")
        self.assertIsNone((await self.entities("owner"))["diagnostic_screenshot_request"])

    async def test_removing_pairing_while_reading_request_cannot_grant_default_access(self):
        async def revoke():
            self.runtime[CORE.PAIRING_MANAGER].client_info = lambda cid: None
            await self.manager.async_remove_client_assignment("guest")
            return {"domain": "light", "service": "toggle", "entity_ids": ["light.private"]}
        request = self.request()
        request.json = revoke
        self.assertIn("error", await API.CouchMateClientServiceView().post(request))
        self.hass.services.async_call.assert_not_called()

    async def test_reloading_manager_during_camera_request_fails_closed(self):
        async def reload(*args, **kwargs):
            self.hass.data.pop(CORE.DOMAIN)
            return SimpleNamespace(content=b"test", content_type="image/jpeg")
        with patch.object(API, "async_get_camera_image", reload):
            result = await API.CouchMateClientSnapshotView().get(self.request(), "camera.kitchen")
            self.assertIn("error", result)

    async def test_ha_admin_required_for_legacy_and_pairing_views(self):
        for method in (API.CouchMateEntitiesView().get, API.CouchMateEntitiesView().post,
                       API.CouchMateInfoView().get, API.PairingApproveView().post):
            request = self.request()
            self.assertEqual((await method(request))["error"], "admin_required")
            request.json.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
