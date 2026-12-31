#!/usr/bin/env python3
"""Profile permissions, delegation, migration and the iPhone wire contract."""
from __future__ import annotations

import asyncio
from copy import deepcopy
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

import test_dashboard_layout as fixture

CONFIG, API, CONST = fixture.CONFIG, fixture.API, fixture.CONST
PAIR = fixture.load("live_pairing", "pairing.py")


class Request(fixture.Request):
    def __init__(self, hass, token, body=None, admin=False):
        super().__init__(hass, token, body)
        self.admin = admin
        self.query = {}

    def get(self, key):
        return SimpleNamespace(is_admin=self.admin) if key == "hass_user" else None


class RoomAccessTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hass = SimpleNamespace(persisted={}, fail_save=False, data={})
        self.manager = CONFIG.ConfigurationManager(self.hass)
        await self.manager.async_initialize()
        self.pairing = PAIR.PairingManager(self.hass)
        await self.pairing.async_initialize()
        self.backgrounds = SimpleNamespace(
            effective_background_for_area=lambda area_id: None, background_source_for_area=lambda area_id: None,
            async_remove_background=AsyncMock(), async_store_background=AsyncMock(), home_background=lambda: None,
        )
        self.runtime = self.hass.data[CONST.DOMAIN] = {
            CONST.CONFIGURATION_MANAGER: self.manager, CONST.PAIRING_MANAGER: self.pairing,
            CONST.BACKGROUND_MANAGER: self.backgrounds,
            "selection_model": {"areas": {"office": {}, "hall": {}}},
            "explicit_entities": ["light.hall", "camera.office", "switch.hall"],
        }
        self.areas = {key: SimpleNamespace(id=key, name=key.title()) for key in ["office", "hall"]}
        self.entries = {key: SimpleNamespace(entity_id=key, area_id=key.split(".")[1],
                                             device_id=None, disabled=False, platform="test")
                        for key in self.runtime["explicit_entities"]}
        self.hass.states = SimpleNamespace(get=lambda key: SimpleNamespace(attributes={}))
        API.ar.async_get = lambda hass: SimpleNamespace(areas=self.areas, async_get_area=self.areas.get)
        API.dr.async_get = lambda hass: SimpleNamespace(async_get=lambda key: None)
        API.er.async_get = lambda hass: SimpleNamespace(entities=self.entries, async_get=self.entries.get)
        sys.modules[CONFIG.__package__]._resolve_filter = lambda hass, **kw: set(kw["entities"])
        self.view = API.V2ClientRoomAccessView()
        self.phone = await self.pair("Phone")
        self.tv = await self.pair("TV", capabilities=("dashboard:write",))
        self.guest = await self.pair("Guest")

    async def pair(self, name, capabilities=("configuration:write", "backgrounds:write", "room-access:manage"), profile_id=None):
        session = self.pairing.create_session(name, capabilities=capabilities)
        self.assertNotIn("room-access:manage", session.capabilities)
        self.pairing.approve(session.code, profile_id=profile_id)
        return await self.pairing.async_exchange(session.session_id, session.exchange_token)

    @property
    def revision(self):
        return self.manager.snapshot()["revision"]

    def req(self, client, body=None, admin=False):
        return Request(self.hass, client["access_token"] if client else None, body, admin)

    async def grant(self, client, enabled=True, admin=True):
        return await API.V2AdminClientView().patch(self.req(None, {
            "can_manage_room_access": enabled, "expected_revision": self.revision,
        }, admin), client["client_id"])

    def update(self, **kw):
        return self.view.put(self.req(self.phone, {"expected_revision": self.revision, **kw}))

    async def restrict(self, areas=("hall",)):
        self.assertEqual((await self.grant(self.phone)).status, 200)
        result = await self.update(name="Guest", allowed_area_ids=list(areas))
        self.assertEqual(result.status, 200)
        assigned = await self.update(client_id=self.guest["client_id"], profile_id="guest")
        self.assertEqual(assigned.status, 200)
        return assigned.payload

    async def test_old_profile_documents_remain_identical_after_loading_and_granting(self):
        other = await self.manager.async_create_profile("Gäste")
        await self.manager.async_assign_profile(self.tv["client_id"], other["id"])
        await self.manager.async_update_profile(other["id"], settings={
            "companion": {"known_room_ids": ["office"]}, "custom": {"legacy": "untouched"}})
        before = self.manager.snapshot()
        self.assertNotIn("allowed_area_ids", before["profiles"][other["id"]])
        restored = CONFIG.ConfigurationManager(self.hass)
        await restored.async_initialize()
        self.assertEqual(restored.snapshot(), before)
        self.assertEqual(restored.room_access(self.tv["client_id"]), (other["id"], None))
        await self.grant(self.phone)
        self.assertEqual(before["profiles"], self.manager.snapshot()["profiles"])
        self.assertEqual(before["client_assignments"], self.manager.snapshot()["client_assignments"])

    async def test_delegation_cannot_be_requested_through_pairing_or_layout_writes(self):
        self.assertEqual((await self.view.get(self.req(None))).status, 401)
        self.assertEqual((await self.grant(self.phone, admin=False)).status, 403)
        self.assertEqual((await self.grant(self.tv)).status, 403)
        for client in (self.phone, self.guest, self.tv):
            self.assertEqual((await self.view.get(self.req(client))).status, 403)
            self.assertEqual((await self.view.put(self.req(client, {}))).status, 403)
        result = await self.grant(self.phone)
        self.assertEqual(result.status, 200)
        snapshot = await self.view.get(self.req(self.phone))
        self.assertEqual(snapshot.headers["Cache-Control"], "no-store")
        self.assertEqual(snapshot.payload["profiles"][0]["allowed_area_ids"], None)
        self.assertNotIn("token", str(snapshot.payload))
        self.assertNotIn("settings", str(snapshot.payload))
        self.assertIn("room-access:manage", API._client_response(
            self.req(self.phone), self.phone["client_id"]).payload["client"]["capabilities"])
        self.assertEqual((await self.update(client_id=self.tv["client_id"], can_manage_room_access=True)).status, 400)
        self.assertEqual((await self.grant(self.phone, False)).status, 200)
        self.assertEqual((await self.view.get(self.req(self.phone))).status, 403)

    async def test_iphone_create_assign_empty_allowlist_restart_and_reopen(self):
        snapshot = await self.restrict(())
        self.assertEqual(snapshot["profiles"][1]["allowed_area_ids"], [])
        self.areas["new"] = SimpleNamespace(id="new", name="New")
        cid = self.guest["client_id"]
        restored = CONFIG.ConfigurationManager(self.hass)
        await restored.async_initialize()
        self.assertEqual(restored.room_access(cid), ("guest", frozenset()))
        self.assertTrue(restored.manages_rooms(self.phone["client_id"]))
        self.assertEqual((await self.grant(self.guest)).status, 400)
        self.assertEqual((await self.update(profile_id="guest", allowed_area_ids=["hall"])).status, 200)
        self.assertEqual(self.manager.room_access(cid), ("guest", {"hall"}))
        self.assertEqual((await self.update(profile_id="guest", allowed_area_ids=None)).status, 200)
        self.assertEqual(self.manager.room_access(cid), ("guest", None))
        self.assertFalse(self.manager.manages_rooms(cid))

    async def test_layout_writer_cannot_escape_or_learn_other_profile_names(self):
        await self.restrict()
        switch = await API.V2ClientProfileView().put(self.req(self.guest, {"profile_id": "default"}))
        self.assertEqual(switch.status, 403)
        profiles = await API.V2ClientProfilesView().get(self.req(self.guest))
        self.assertEqual([p["id"] for p in profiles.payload["profiles"]], ["guest"])
        settings = await API.V2ClientSettingsView().put(self.req(self.guest, {
            "expected_revision": self.revision, "settings": {"allowed_area_ids": None}}))
        self.assertEqual(settings.status, 403)
        self.assertEqual(self.manager.room_access(self.guest["client_id"]), ("guest", {"hall"}))

    async def test_hidden_data_not_returned_or_erased_by_restricted_layout_save(self):
        await self.restrict()
        original = {"companion": {
            "enabled_room_ids": ["office", "hall"], "known_room_ids": ["office", "hall"],
            "hero_entity_order": {"office": ["camera.office"], "hall": ["light.hall", "camera.office"]},
            "hero_hidden_entity_ids": {"office": ["camera.office"]}, "hero_room_id": "office",
            "hero_slot_selections": {"hall": {"camera": "camera.office"}},
            "hero_card_sizes": {"hall": {"camera.office": "large", "switch.hall": "compact"}},
        }, "legacy": "camera.office", "art_gallery": {"session_minutes": 480}}
        await self.manager.async_update_profile("guest", settings=original)
        await self.manager.async_set_home({"rooms": {"office": {"test": "office"}}, "custom": "office"}, None)
        view = API.V2ClientConfigurationView()
        initial = await view.get(self.req(self.guest))
        self.assertEqual(initial.status, 200)
        self.assertNotIn("office", str(initial.payload))
        self.assertEqual(initial.payload["room_access_area_ids"], ["hall"])
        self.assertEqual(set(initial.payload["backgrounds"]["rooms"]), {"hall"})
        self.assertEqual(initial.payload["profile"]["settings"]["art_gallery"]["session_minutes"], 480)
        fields = initial.payload["profile"]["settings"]
        fields["companion"]["hero_entity_order"]["hall"] = ["switch.hall"]
        fields["companion"]["enabled_room_ids"] = []
        response = await API.V2ClientSettingsView().put(self.req(self.guest, {
            "settings": fields, "expected_revision": self.revision}))
        self.assertEqual(response.status, 200)
        self.assertNotIn("office", str(response.payload))
        original["companion"]["hero_entity_order"]["hall"][0] = "switch.hall"
        original["companion"]["enabled_room_ids"] = ["office"]
        self.assertEqual(self.manager.snapshot()["profiles"]["guest"]["settings"], original)
        await self.update(profile_id="guest", allowed_area_ids=None)
        self.assertEqual((await view.get(self.req(self.guest))).payload["profile"]["settings"], original)

    async def test_dashboard_scoped_read_write_and_conflict_do_not_expose_hidden_orders(self):
        await self.restrict()
        cid = self.guest["client_id"]
        for room, values in [("office", ["camera.office"]), ("hall", ["camera.office", "light.hall"])]:
            await self.manager.async_update_client_dashboard_layout(cid, {
                "scope": "widgets", "room_id": "hero|" + room, "order": values,
                "base_revision": self.revision})
        view = API.V2ClientDashboardLayoutView()
        self.assertNotIn("office", str((await view.get(self.req(self.guest))).payload))
        body = {"scope": "widgets", "base_revision": self.revision, "order": ["switch.hall"], "room_id": "hero|hall"}
        for bad in ({"order": ["camera.office"]}, {"room_id": "hero|office", "order": []}):
            self.assertEqual((await view.put(self.req(self.guest, {**body, **bad}))).status, 403)
        for expected in [200, 409]:
            response = await view.put(self.req(self.guest, body))
            self.assertEqual(response.status, expected)
            self.assertNotIn("office", str(response.payload))
        self.assertEqual(self.manager.client_dashboard_layout(cid)["widget_orders"]["hero|hall"],
                         ["camera.office", "switch.hall"])

    async def test_denied_background_read_write_and_delete(self):
        await self.restrict()
        req = self.req(self.guest)
        read = await API.V2ClientBackgroundView().get(req, "office", "a" * 64, "1080p")
        self.assertEqual(read.status, 404)
        mutation = API.V2ClientBackgroundMutationView()
        for method in (mutation.put, mutation.delete):
            self.assertEqual((await method(req, "office")).status, 404)
        self.backgrounds.async_store_background.assert_not_called()
        self.backgrounds.async_remove_background.assert_not_called()
        self.assertEqual((await mutation.delete(req, "hall")).status, 200)

    async def test_stale_malformed_or_unknown_grants_do_not_change_store(self):
        await self.restrict()
        before = self.manager.snapshot()
        for invalid in [True, "hall", ["hall", "hall"], ["missing"], [1], {}]:
            self.assertEqual((await self.update(profile_id="guest", allowed_area_ids=invalid)).status, 400)
        self.assertEqual((await self.update(profile_id="guest", allowed_area_ids=None, expected_revision=0)).status, 409)
        self.assertEqual((await self.update(profile_id="guest", allowed_area_ids=None, expected_revision=None)).status, 400)
        self.assertEqual(before, self.manager.snapshot())
        self.hass.fail_save = True
        with self.assertRaises(OSError):
            await self.manager.async_update_profile("guest", allowed_area_ids=None)
        self.assertEqual(before, self.manager.snapshot())

    async def test_simultaneous_updates_conflict_and_deleted_profiles_do_not_open_access(self):
        await self.restrict()
        results = await asyncio.gather(*(self.update(profile_id="guest", allowed_area_ids=ids)
                                         for ids in ([], ["office"])))
        self.assertEqual(sorted(r.status for r in results), [200, 409])
        with self.assertRaises(CONFIG.ValidationError):
            await self.manager.async_delete_profile("guest", self.revision)
        copy = await self.manager.async_create_profile("Copy", "guest")
        self.assertEqual(copy["allowed_area_ids"], self.manager.snapshot()["profiles"]["guest"]["allowed_area_ids"])

    async def test_initial_pairing_uses_selected_profile_before_first_read(self):
        await self.restrict()
        new = await self.pair("Kitchen", profile_id="guest")
        data = (await API.V2ClientConfigurationView().get(self.req(new))).payload
        self.assertEqual(data["room_access_area_ids"], ["hall"])
        self.assertIsNone(await self.pair("Other", profile_id="deleted"))

    async def test_manager_loses_delegation_on_assignment_or_default_restriction(self):
        await self.restrict()
        cid = self.phone["client_id"]
        self.assertEqual((await self.update(client_id=cid, profile_id="guest")).payload, {"access_revoked": True})
        await self.manager.async_assign_profile(cid, "default")
        self.assertEqual((await self.view.get(self.req(self.phone))).status, 403)
        await self.grant(self.phone)
        self.assertEqual((await self.update(profile_id="default", allowed_area_ids=[])).payload, {"access_revoked": True})
        self.assertFalse(self.manager.manages_rooms(cid))

    async def test_corrupt_storage_is_not_replaced_by_an_unrestricted_profile(self):
        await self.restrict()
        stored = self.hass.persisted[CONST.CONFIGURATION_STORAGE_KEY]
        stored["profiles"]["guest"]["allowed_area_ids"] = "bad"
        before = deepcopy(stored)
        restored = CONFIG.ConfigurationManager(self.hass)
        with self.assertRaises(CONFIG.ValidationError):
            await restored.async_initialize()
        self.assertEqual(restored.room_access(self.guest["client_id"])[1], frozenset())
        self.assertEqual(stored, before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
