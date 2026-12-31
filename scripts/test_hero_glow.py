#!/usr/bin/env python3
"""Regression tests for narrowly scoped, shared Hero Glow updates."""

from __future__ import annotations

import asyncio
import math
from copy import deepcopy
from types import SimpleNamespace
import unittest

import test_dashboard_layout as harness


class HeroGlowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hass = SimpleNamespace(persisted={}, fail_save=False, data={})
        self.manager = harness.CONFIG.ConfigurationManager(self.hass)
        await self.manager.async_initialize()
        self.hass.data[harness.CONST.DOMAIN] = {
            harness.CONST.CONFIGURATION_MANAGER: self.manager,
            harness.CONST.PAIRING_MANAGER: harness.PairedClients(),
        }
        self.view = harness.API.V2ClientHeroGlowView()

    def update(self, **fields):
        current = self.manager.client_hero_glow("writer")
        return {
            "expected_revision": current["revision"],
            "profile_id": current["profile_id"],
            **fields,
        }

    async def test_read_and_narrow_authorization(self):
        self.assertEqual((await self.view.get(harness.Request(self.hass, None))).status, 401)
        self.assertEqual((await self.view.put(harness.Request(self.hass, None, self.update(hero_glow_intensity=0.5)))).status, 401)
        response = await self.view.get(harness.Request(self.hass, "reader"))
        self.assertEqual(response.status, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.payload, {
            "revision": 0, "profile_id": "default",
            "hero_glow_intensity": None, "hero_glow_color": None,
        })
        for token in ("reader", "background-writer"):
            forbidden = await self.view.put(harness.Request(
                self.hass, token, self.update(hero_glow_color="ice")
            ))
            self.assertEqual(forbidden.status, 403)
            self.assertEqual(forbidden.payload["capability"], "dashboard:write")
            self.assertEqual(forbidden.headers["Cache-Control"], "no-store")
        for token in ("writer", "settings-writer"):
            allowed = await self.view.put(harness.Request(
                self.hass, token, self.update(hero_glow_color="blue")
            ))
            self.assertEqual(allowed.status, 200)
        # The narrow dashboard permission still cannot replace profile settings
        # or reassign a client to another profile.
        self.assertEqual((await harness.API.V2ClientSettingsView().put(harness.Request(
            self.hass, "writer", {"settings": {}}
        ))).status, 403)
        self.assertEqual((await harness.API.V2ClientProfileView().put(harness.Request(
            self.hass, "writer", {"profile_id": "default"}
        ))).status, 403)

    async def test_partial_merge_preserves_every_other_setting(self):
        settings = {
            "device_selection": ["light.desk"],
            "companion": {
                "hero_entity_order": {"office": ["light.desk"]},
                "hero_glow_color": "amber",
                "hero_glow_intensity": 0.3,
                "panel_transparency": 0.4,
            },
        }
        await self.manager.async_update_assigned_profile_settings(
            "settings-writer", settings, None
        )
        first = await self.view.put(harness.Request(
            self.hass, body=self.update(hero_glow_intensity=0.8)
        ))
        self.assertEqual(first.status, 200)
        self.assertEqual(first.payload["hero_glow_color"], "amber")
        second = await self.view.put(harness.Request(
            self.hass, body=self.update(hero_glow_color="violet")
        ))
        self.assertEqual(second.status, 200)
        self.assertEqual(second.payload["hero_glow_intensity"], 0.8)
        expected = deepcopy(settings)
        expected["companion"].update({
            "hero_glow_color": "violet", "hero_glow_intensity": 0.8
        })
        self.assertEqual(self.manager.client_snapshot("reader")["profile"]["settings"], expected)
        restored = harness.CONFIG.ConfigurationManager(self.hass)
        await restored.async_initialize()
        self.assertEqual(restored.client_hero_glow("reader"), second.payload)
        self.assertEqual(restored.client_snapshot("reader")["profile"]["settings"], expected)

    async def test_noop_revision_and_profile_copy_isolation(self):
        first = await self.manager.async_update_client_hero_glow(
            "writer", self.update(hero_glow_intensity=0.72, hero_glow_color="couchMate")
        )
        self.assertEqual(first["revision"], 1)
        identical = await self.manager.async_update_client_hero_glow(
            "writer", self.update(hero_glow_intensity=0.72)
        )
        self.assertEqual(identical, first)
        upstairs = await self.manager.async_create_profile("Upstairs", "default")
        await self.manager.async_assign_profile("writer", upstairs["id"])
        updated = await self.manager.async_update_client_hero_glow(
            "writer", self.update(hero_glow_color="white")
        )
        self.assertEqual(updated["hero_glow_color"], "white")
        self.assertEqual(self.manager.client_hero_glow("reader")["hero_glow_color"], "couchMate")

    async def test_conflicts_include_current_glow_and_prevent_cross_profile_edit(self):
        stale = self.update(hero_glow_intensity=0.5)
        await self.manager.async_update_client_hero_glow(
            "writer", self.update(hero_glow_color="ice")
        )
        conflict = await self.view.put(harness.Request(self.hass, body=stale))
        self.assertEqual(conflict.status, 409)
        self.assertEqual(conflict.payload["current_revision"], 1)
        self.assertEqual(conflict.payload["hero_glow"], self.manager.client_hero_glow("writer"))
        profile = await self.manager.async_create_profile("Bedroom")
        old_profile_update = self.update(hero_glow_color="amber")
        await self.manager.async_assign_profile("writer", profile["id"])
        old_profile_update["expected_revision"] = self.manager.snapshot()["revision"]
        response = await self.view.put(harness.Request(self.hass, body=old_profile_update))
        self.assertEqual(response.status, 409)
        self.assertEqual(response.payload["hero_glow"]["profile_id"], profile["id"])
        self.assertIsNone(self.manager.client_hero_glow("writer")["hero_glow_color"])

    async def test_concurrent_updates_require_rebase(self):
        intensity = self.update(hero_glow_intensity=0.2)
        color = self.update(hero_glow_color="amber")
        results = await asyncio.gather(
            self.manager.async_update_client_hero_glow("writer", intensity),
            self.manager.async_update_client_hero_glow("writer", color),
            return_exceptions=True,
        )
        self.assertEqual(sum(isinstance(value, harness.CONFIG.ConflictError) for value in results), 1)
        losing_update = color if isinstance(results[1], harness.CONFIG.ConflictError) else intensity
        losing_update["expected_revision"] = self.manager.snapshot()["revision"]
        await self.manager.async_update_client_hero_glow("writer", losing_update)
        self.assertEqual(self.manager.client_hero_glow("writer")["hero_glow_color"], "amber")
        self.assertEqual(self.manager.client_hero_glow("writer")["hero_glow_intensity"], 0.2)

    async def test_invalid_updates_and_failed_store_are_atomic(self):
        invalid = [
            self.update(), self.update(hero_glow_color="orange"),
            self.update(hero_glow_color=None),
            self.update(hero_glow_intensity=-0.1),
            self.update(hero_glow_intensity=1.1),
            self.update(hero_glow_intensity=True),
            self.update(hero_glow_intensity="0.7"),
            self.update(hero_glow_intensity=math.nan),
            self.update(hero_glow_intensity=math.inf),
            self.update(hero_glow_intensity=10 ** 1000),
            self.update(hero_glow_color="blue", settings={"admin": True}),
            self.update(hero_glow_color="blue", expected_revision=None),
            self.update(hero_glow_color="blue", profile_id=None),
        ]
        before = self.manager.snapshot()
        for body in invalid:
            with self.subTest(body=str(body)[:80]):
                response = await self.view.put(harness.Request(self.hass, body=body))
                self.assertEqual(response.status, 400)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(self.manager.snapshot(), before)
        self.hass.fail_save = True
        with self.assertRaises(OSError):
            await self.manager.async_update_client_hero_glow(
                "writer", self.update(hero_glow_color="blue")
            )
        self.assertEqual(self.manager.snapshot(), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
