#!/usr/bin/env python3
"""Exercise security source selection, paired snapshots and alarm commands."""
from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
import unittest

from test_flow_configuration import API, CORE, fixtures, FlowConfigurationTests


class SecurityDashboardTests(unittest.IsolatedAsyncioTestCase):
    save = FlowConfigurationTests.save
    client_response = FlowConfigurationTests.client_response

    async def asyncSetUp(self):
        await FlowConfigurationTests.asyncSetUp(self)
        self.payload["selection_model"]["areas"] = {}
        now = datetime.now(timezone.utc)
        sources = (
            ("alarm_control_panel.house", "House Alarm", None, "disarmed", {
                "supported_features": 3,
                "code_format": "number",
                "code_arm_required": False,
                "changed_by": "private person",
                "code": "never-send-a-stored-secret",
            }),
            ("alarm_control_panel.guest", "Guest Alarm", None, "armed_away", {
                "supported_features": 2,
            }),
            ("camera.front_door", "Front Door Camera", None, "idle", {
                "access_token": "secret-camera-token",
                "entity_picture": "/api/camera_proxy/secret",
            }),
            ("image.doorbell_still", "Doorbell Still", None, "2026-09-26T10:00:00+00:00", {
                "entity_picture": "/api/image/secret",
            }),
            ("binary_sensor.front_door", "Front Door", "door", "off", {"device_class": "door"}),
            ("binary_sensor.back_window", "Back Window", "window", "on", {"device_class": "window"}),
            ("binary_sensor.motion", "Motion", "motion", "off", {"device_class": "motion"}),
        )
        for entity_id, name, device_class, state, attributes in sources:
            self.hass.entity_registry.entities[entity_id] = SimpleNamespace(
                entity_id=entity_id, area_id=None, device_id=None,
                disabled=False, name=name, original_name=None,
                icon=None, original_icon=None, device_class=device_class,
                unit_of_measurement=None,
            )
            self.states[entity_id] = SimpleNamespace(
                entity_id=entity_id, name=name, state=state,
                attributes=attributes, last_changed=now, last_updated=now,
            )

    def security_selection(self, *, enabled=True, alarms=None, cameras=None, contacts=None):
        return {
            "enabled": enabled,
            "alarm_entity_ids": alarms if alarms is not None else ["alarm_control_panel.house"],
            "camera_entity_ids": cameras if cameras is not None else ["camera.front_door"],
            "contact_entity_ids": contacts if contacts is not None else ["binary_sensor.front_door"],
        }

    async def invoke_alarm(self, service, data=None, entity_ids=None):
        async def body():
            return {
                "domain": "alarm_control_panel", "service": service,
                "entity_ids": entity_ids if entity_ids is not None else ["alarm_control_panel.house"],
                "data": data if data is not None else {},
            }
        request = SimpleNamespace(
            app={"hass": self.hass},
            headers={"Authorization": "Bearer paired-token"},
            json=body,
        )
        return await API.CouchMateClientServiceView().post(request)

    async def test_configurator_lists_separate_security_sources(self):
        data = await fixtures.CONFIGURATOR.CouchMateConfiguratorDataView().get(
            fixtures.Request(self.hass, {})
        )
        self.assertFalse(data["security_dashboard"]["enabled"])
        candidates = data["security_candidates"]
        self.assertEqual(
            {item["entity_id"] for item in candidates["alarm"]},
            {"alarm_control_panel.house", "alarm_control_panel.guest"},
        )
        self.assertEqual(
            {item["entity_id"] for item in candidates["camera"]},
            {"camera.front_door", "image.doorbell_still"},
        )
        self.assertEqual(
            {item["entity_id"] for item in candidates["contact"]},
            {"binary_sensor.front_door", "binary_sensor.back_window"},
        )
        self.assertNotIn("binary_sensor.motion", {item["entity_id"] for item in candidates["contact"]})

    async def test_selection_is_opt_in_and_validated(self):
        self.payload["selection_model"]["security_dashboard"] = self.security_selection(
            enabled=False,
            alarms=["alarm_control_panel.house", "alarm_control_panel.house", "camera.front_door"],
            cameras=["camera.front_door", "alarm_control_panel.house"],
            contacts=["binary_sensor.front_door", "binary_sensor.motion", "binary_sensor.missing"],
        )
        await self.save()
        saved = self.entry.data[CORE.CONF_SELECTION_MODEL]["security_dashboard"]
        self.assertEqual(saved, self.security_selection(enabled=False))
        response = await self.client_response()
        self.assertEqual(response["security_dashboard"], {
            "enabled": False, "alarms": [], "camera_entity_ids": [], "contacts": [],
        })
        self.assertEqual(response["security_only_entity_ids"], [])
        self.assertEqual(response["entities"], [])
        self.assertEqual((await self.invoke_alarm("alarm_disarm", {"code": "1234"}))["error"], "alarm_not_selected")

    async def test_selected_sources_survive_restart_and_have_minimal_payload(self):
        for entity_id in ("alarm_control_panel.house", "camera.front_door", "binary_sensor.front_door"):
            self.hass.entity_registry.entities[entity_id].area_id = "kitchen"
        self.payload["selection_model"]["security_dashboard"] = self.security_selection(
            contacts=["binary_sensor.front_door", "binary_sensor.back_window"]
        )
        await self.save()
        await CORE.async_unload_entry(self.hass, self.entry)
        await CORE.async_setup_entry(self.hass, self.entry)
        response = await self.client_response()
        dashboard = response["security_dashboard"]
        self.assertTrue(dashboard["enabled"])
        self.assertEqual(dashboard["camera_entity_ids"], ["camera.front_door"])
        self.assertEqual(dashboard["alarms"][0]["available_arm_modes"], ["alarm_arm_home", "alarm_arm_away"])
        self.assertEqual(dashboard["alarms"][0]["code_format"], "number")
        self.assertFalse(dashboard["alarms"][0]["code_arm_required"])
        self.assertTrue(dashboard["alarms"][0]["code_required"])
        self.assertEqual({item["state"] for item in dashboard["contacts"]}, {"on", "off"})
        security_only_ids = {"alarm_control_panel.house", "camera.front_door", "binary_sensor.front_door"}
        self.assertTrue(security_only_ids.issubset({item["entity_id"] for item in response["entities"]}))
        self.assertTrue(security_only_ids.isdisjoint(response["explicit_entity_ids"]))
        self.assertTrue(security_only_ids.issubset(response["security_only_entity_ids"]))
        security_entities = {item["entity_id"]: item for item in response["entities"]}
        self.assertEqual(security_entities["camera.front_door"]["area_id"], "kitchen")
        self.assertEqual(security_entities["binary_sensor.front_door"]["area_id"], "kitchen")
        self.assertEqual(response["areas"], [])
        self.assertNotIn("never-send-a-stored-secret", repr(response))
        self.assertNotIn("secret-camera-token", repr(response))
        self.assertNotIn("private person", repr(response))

    async def test_selected_camera_uses_existing_snapshot_proxy(self):
        self.payload["selection_model"]["security_dashboard"] = self.security_selection()
        await self.save()
        await self.client_response()
        async def image(*args, **kwargs):
            return SimpleNamespace(content=b"image", content_type="image/jpeg")
        previous_image = API.async_get_camera_image
        previous_response = API.web.Response
        API.async_get_camera_image = image
        API.web.Response = lambda **kwargs: kwargs
        try:
            request = SimpleNamespace(app={"hass": self.hass}, headers={"Authorization": "Bearer paired-token"})
            result = await API.CouchMateClientSnapshotView().get(request, "camera.front_door")
            self.assertEqual(result["body"], b"image")
            self.hass.entity_registry.entities["camera.front_door"].disabled = True
            self.assertEqual(
                (await API.CouchMateClientSnapshotView().get(request, "camera.front_door"))["error"],
                "entity_not_selected",
            )
        finally:
            API.async_get_camera_image = previous_image
            API.web.Response = previous_response

    async def test_selected_image_uses_existing_snapshot_proxy(self):
        self.payload["selection_model"]["security_dashboard"] = self.security_selection(
            cameras=["image.doorbell_still"]
        )
        await self.save()
        await self.client_response()
        async def image(*args, **kwargs):
            return SimpleNamespace(content=b"still", content_type="image/png")
        previous_image = API.async_get_image_entity
        previous_response = API.web.Response
        API.async_get_image_entity = image
        API.web.Response = lambda **kwargs: kwargs
        try:
            request = SimpleNamespace(app={"hass": self.hass}, headers={"Authorization": "Bearer paired-token"})
            result = await API.CouchMateClientSnapshotView().get(request, "image.doorbell_still")
            self.assertEqual(result["body"], b"still")
            self.assertEqual(result["content_type"], "image/png")
        finally:
            API.async_get_image_entity = previous_image
            API.web.Response = previous_response

    async def test_selected_camera_uses_existing_stream_proxy(self):
        self.payload["selection_model"]["security_dashboard"] = self.security_selection()
        await self.save()
        await self.client_response()
        async def stream(*args, **kwargs):
            return "https://example.invalid/stream.m3u8"
        previous_stream = API.async_request_stream
        API.async_request_stream = stream
        try:
            request = SimpleNamespace(app={"hass": self.hass}, headers={"Authorization": "Bearer paired-token"})
            result = await API.CouchMateClientStreamView().post(request, "camera.front_door")
            self.assertEqual(result["entity_id"], "camera.front_door")
            self.assertEqual(result["url"], "https://example.invalid/stream.m3u8")
            self.assertEqual(
                (await API.CouchMateClientStreamView().post(request, "camera.unselected"))["error"],
                "entity_not_selected",
            )
        finally:
            API.async_request_stream = previous_stream

    async def test_regular_room_selection_remains_visible_alongside_security(self):
        self.hass.entity_registry.entities["camera.front_door"].area_id = "kitchen"
        self.payload["selection_model"]["security_dashboard"] = self.security_selection(
            alarms=[], contacts=[]
        )
        await self.save()
        self.hass.data[CORE.DOMAIN]["explicit_entities"].append("camera.front_door")
        response = await self.client_response()
        self.assertIn("camera.front_door", response["explicit_entity_ids"])
        self.assertNotIn("camera.front_door", response["security_only_entity_ids"])
        self.assertEqual(response["areas"], [{"id": "kitchen", "name": "Kitchen"}])

    async def test_turning_dashboard_off_revokes_sources_and_actions(self):
        self.payload["selection_model"]["security_dashboard"] = self.security_selection()
        await self.save()
        self.assertIn("camera.front_door", API._effective_client_entity_ids(self.hass))
        self.payload["selection_model"]["security_dashboard"]["enabled"] = False
        await self.save()
        await self.client_response()
        self.assertNotIn("camera.front_door", API._effective_client_entity_ids(self.hass))
        self.assertEqual((await self.invoke_alarm("alarm_disarm", {"code": "1234"}))["error"], "alarm_not_selected")

    async def test_alarm_actions_require_selection_supported_mode_and_transient_code(self):
        self.payload["selection_model"]["security_dashboard"] = self.security_selection()
        await self.save()
        await self.client_response()
        calls = []
        async def call(*args, **kwargs):
            calls.append((args, kwargs))
        self.hass.services.async_call = call

        self.assertTrue((await self.invoke_alarm("alarm_arm_home"))["success"])
        self.assertEqual(calls[-1][0], ("alarm_control_panel", "alarm_arm_home", {}))
        self.assertTrue((await self.invoke_alarm("alarm_disarm", {"code": "1234"}))["success"])
        self.assertEqual(calls[-1][0], ("alarm_control_panel", "alarm_disarm", {"code": "1234"}))
        before = len(calls)
        for service, data, entity_ids in (
            ("alarm_disarm", {}, None),
            ("alarm_disarm", {"code": 1234}, None),
            ("alarm_disarm", {"code": "12ab"}, None),
            ("alarm_disarm", {"code": "1234", "other": 1}, None),
            ("alarm_arm_night", {"code": "1234"}, None),
            ("alarm_trigger", {"code": "1234"}, None),
            ("alarm_disarm", {"code": "1234"}, ["alarm_control_panel.guest"]),
            ("alarm_disarm", {"code": "1234"}, ["alarm_control_panel.house", "alarm_control_panel.guest"]),
        ):
            self.assertIn("error", await self.invoke_alarm(service, data, entity_ids))
        # An alarm selected for an ordinary room still cannot gain security
        # actions without an explicit security-dashboard selection.
        self.hass.data[CORE.DOMAIN]["explicit_entities"].append("alarm_control_panel.guest")
        self.assertIn("alarm_control_panel.guest", API._effective_client_entity_ids(self.hass))
        self.assertEqual(
            (await self.invoke_alarm("alarm_disarm", {"code": "1234"}, ["alarm_control_panel.guest"]))["error"],
            "alarm_not_selected",
        )
        self.assertEqual(len(calls), before)

        async def fail(*args, **kwargs):
            raise ValueError("wrong code 1234")
        self.hass.services.async_call = fail
        error = await self.invoke_alarm("alarm_disarm", {"code": "1234"})
        self.assertEqual(error["error"], "alarm_action_failed")
        self.assertNotIn("1234", repr(error))


if __name__ == "__main__":
    unittest.main(verbosity=2)
