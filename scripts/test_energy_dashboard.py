#!/usr/bin/env python3
"""Check the optional HA Energy/Recorder dashboard contract without HA install."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import importlib
from types import SimpleNamespace
import unittest
from zoneinfo import ZoneInfo

import test_flow_configuration as flow

fixtures = flow.fixtures
energy = importlib.import_module(f"{fixtures.PACKAGE_NAME}.energy_dashboard")


class EnergyMathTests(unittest.TestCase):
    def test_current_and_legacy_energy_sources_and_devices(self):
        sources, devices = energy.configured_electricity_sources({
            "energy_sources": [
                {"type": "grid", "stat_energy_from": "sensor.import_a", "stat_energy_to": "sensor.export"},
                {"type": "grid", "flow_from": [{"stat_energy_from": "sensor.import_b"}],
                 "flow_to": [{"stat_energy_to": "sensor.legacy_export"}]},
                {"type": "solar", "stat_energy_from": "solar:external"},
                {"type": "battery", "stat_energy_from": "sensor.discharge", "stat_energy_to": "sensor.charge"},
                {"type": "gas", "stat_energy_from": "sensor.gas"},
            ],
            "device_consumption": [
                {"stat_consumption": "sensor.oven", "name": "Herd"},
                {"stat_consumption": "sensor.oven", "name": "Duplicate"},
            ],
        })
        self.assertEqual(sources["grid_import"], {"sensor.import_a", "sensor.import_b"})
        self.assertEqual(sources["grid_export"], {"sensor.export", "sensor.legacy_export"})
        self.assertEqual(sources["solar_production"], {"solar:external"})
        self.assertEqual(sources["battery_discharge"], {"sensor.discharge"})
        self.assertEqual(sources["battery_charge"], {"sensor.charge"})
        self.assertEqual(devices, [{"statistic_id": "sensor.oven", "name": "Herd"}])

    def test_hourly_changes_and_totals_are_not_cumulative_meter_states(self):
        zone = ZoneInfo("Europe/Berlin")
        first = datetime(2026, 9, 26, 8, tzinfo=timezone.utc).timestamp()
        second = datetime(2026, 9, 26, 9, tzinfo=timezone.utc).timestamp()
        totals, hours, devices, _, coverage = energy.aggregate_energy_statistics(
            {"grid_import": {"sensor.a", "sensor.b"}, "solar_production": {"solar:x"}},
            [{"statistic_id": "sensor.oven", "name": "Herd"}],
            {
                "sensor.a": [{"start": first, "change": 1.25, "sum": 9000}, {"start": second, "change": 0.75}],
                "sensor.b": [{"start": first, "change": 0.5}, {"start": second, "change": 0.0}],
                "solar:x": [{"start": first, "change": 2.0}, {"start": second, "change": 1.0}],
                "sensor.oven": [{"start": first, "change": 0.4}],
            }, zone,
        )
        self.assertEqual(totals["grid_import"], 2.5)
        self.assertEqual(totals["solar_production"], 3.0)
        self.assertEqual(totals["home_consumption"], 5.5)
        self.assertEqual([hour["grid_import"] for hour in hours], [1.75, 0.75])
        self.assertEqual(devices[0]["total"], 0.4)
        self.assertEqual(coverage["grid_import"], {"configured_sources": 2, "reporting_sources": 2})

    def test_missing_statistics_remain_missing_and_invalid_values_are_ignored(self):
        now = datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp()
        totals, hours, devices, _, coverage = energy.aggregate_energy_statistics(
            {"grid_import": {"sensor.import"}, "solar_production": {"sensor.solar"}},
            [{"statistic_id": "sensor.no_stats", "name": "No data"}],
            {"sensor.import": [{"start": now, "change": 2.0}, {"start": now + 300, "change": float("nan")}]},
            timezone.utc,
        )
        self.assertEqual(totals, {"grid_import": 2.0})
        self.assertNotIn("home_consumption", hours[0])
        self.assertNotIn("total", devices[0])
        self.assertEqual(coverage["solar_production"], {"configured_sources": 1, "reporting_sources": 0})

    def test_multi_meter_partial_total_matches_ha_and_reports_coverage(self):
        now = datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp()
        totals, hours, _, _, coverage = energy.aggregate_energy_statistics(
            {"grid_export": {"sensor.meter_a", "sensor.meter_b"}}, [],
            {"sensor.meter_a": [{"start": now, "change": 1.4}]}, timezone.utc,
        )
        self.assertEqual(totals["grid_export"], 1.4)
        self.assertEqual(coverage["grid_export"], {"configured_sources": 2, "reporting_sources": 1})
        self.assertEqual(hours[0]["grid_export"], 1.4)
        self.assertEqual(hours[0]["coverage"]["grid_export"], coverage["grid_export"])
        self.assertNotIn("home_consumption", totals)

    def test_zero_grid_export_is_a_valid_measured_value(self):
        now = datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp()
        totals, hours, _, _, coverage = energy.aggregate_energy_statistics(
            {"grid_export": {"sensor.enbw_export"}}, [],
            {"sensor.enbw_export": [{"start": now, "change": 0.0}]}, timezone.utc,
        )
        self.assertEqual(totals["grid_export"], 0.0)
        self.assertEqual(hours[0]["grid_export"], 0.0)
        self.assertEqual(coverage["grid_export"], {
            "configured_sources": 1, "reporting_sources": 1,
        })

    def test_impossible_negative_home_balance_is_not_shown(self):
        now = datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp()
        totals, _, _, _, _ = energy.aggregate_energy_statistics(
            {"grid_import": {"sensor.import"}, "grid_export": {"sensor.export"}}, [],
            {
                "sensor.import": [{"start": now, "change": 0.2}],
                "sensor.export": [{"start": now, "change": 0.6}],
            }, timezone.utc,
        )
        self.assertNotIn("home_consumption", totals)

    def test_repeated_dst_hour_is_chronological_and_not_merged(self):
        zone = ZoneInfo("Europe/Berlin")
        rows = [
            {"start": datetime(2026, 10, 25, 0, 5, tzinfo=timezone.utc).timestamp(), "change": 1.0},
            {"start": datetime(2026, 10, 25, 1, 5, tzinfo=timezone.utc).timestamp(), "change": 2.0},
        ]
        _, hours, _, _, _ = energy.aggregate_energy_statistics(
            {"grid_import": {"sensor.grid"}}, [], {"sensor.grid": rows}, zone,
        )
        self.assertEqual([hour["start"] for hour in hours], [
            "2026-10-25T02:00:00+02:00", "2026-10-25T02:00:00+01:00",
        ])


class EnergyApiTests(unittest.IsolatedAsyncioTestCase):
    save = fixtures.ConfiguratorSaveTests.save

    async def asyncSetUp(self):
        await flow.FlowConfigurationTests.asyncSetUp(self)
        self.hass.config.time_zone = "Europe/Berlin"
        self.hass.data[fixtures.CORE.DOMAIN]["selection_model"] = {
            "version": 2, "areas": {}, "energy_dashboard": {"enabled": True},
        }

    def stub_energy(self, preferences, stats=None, *, error=False):
        async def manager(_hass):
            return SimpleNamespace(data=preferences)

        calls = []

        class Recorder:
            async def async_add_executor_job(self, fn, *args):
                calls.append(args)
                if error:
                    raise RuntimeError("recorder not running")
                return (stats or {}).get(args[4], {})

        recorder = Recorder()
        fixtures.module("homeassistant.components.energy", __path__=[])
        fixtures.module("homeassistant.components.energy.data", async_get_manager=manager)
        fixtures.module("homeassistant.components.recorder", get_instance=lambda hass: recorder)
        fixtures.module("homeassistant.components.recorder.statistics", statistics_during_period=lambda *args: None)
        return calls

    async def test_opt_in_is_off_by_default_in_paired_client(self):
        self.hass.data[fixtures.CORE.DOMAIN]["selection_model"] = {"version": 2, "areas": {}}
        response = await flow.FlowConfigurationTests.client_response(self)
        self.assertEqual(response["energy_dashboard"], {"enabled": False})

    async def test_admin_opt_in_persists_without_adding_room_entities(self):
        self.payload["selection_model"]["areas"] = {}
        self.payload["selection_model"]["energy_dashboard"] = {"enabled": True}
        await self.save()
        self.assertEqual(self.hass.data[fixtures.CORE.DOMAIN]["entities"], [])
        self.assertEqual(self.entry.data[fixtures.CORE.CONF_SELECTION_MODEL]["energy_dashboard"], {"enabled": True})
        data = await fixtures.CONFIGURATOR.CouchMateConfiguratorDataView().get(fixtures.Request(self.hass, {}))
        self.assertEqual(data["energy_dashboard"], {"enabled": True})
        await fixtures.CORE.async_unload_entry(self.hass, self.entry)
        await fixtures.CORE.async_setup_entry(self.hass, self.entry)
        self.assertTrue(energy.energy_enabled(self.hass.data[fixtures.CORE.DOMAIN]["selection_model"]))

    async def test_invalid_admin_opt_in_does_not_enable_dashboard(self):
        self.payload["selection_model"]["energy_dashboard"] = {"enabled": "true"}
        await self.save()
        self.assertEqual(self.entry.data[fixtures.CORE.CONF_SELECTION_MODEL]["energy_dashboard"], {"enabled": False})

    async def test_selection_save_invalidates_cached_statistics(self):
        runtime = self.hass.data[fixtures.CORE.DOMAIN]
        runtime["energy_dashboard_cache"] = {"day": "2026-09-26", "value": {"status": "ok"}}
        prior = runtime.get("energy_dashboard_generation", 0)
        await self.save()
        self.assertNotIn("energy_dashboard_cache", runtime)
        self.assertEqual(runtime["energy_dashboard_generation"], prior + 1)

    async def test_recorder_runs_in_background_and_is_cached(self):
        now = datetime(2026, 9, 26, 15, 30, tzinfo=timezone.utc)
        sample = datetime(2026, 9, 26, 10, tzinfo=timezone.utc).timestamp()
        calls = self.stub_energy(
            {"energy_sources": [{"type": "grid", "stat_energy_from": "sensor.grid"}]},
            {"hour": {"sensor.grid": [{"start": sample, "change": 1.5}]}, "5minute": {}},
        )
        selection = self.hass.data[fixtures.CORE.DOMAIN]["selection_model"]
        pending = await energy.async_energy_dashboard_payload(self.hass, selection, now=now)
        self.assertEqual(pending["status"], "loading")
        self.assertEqual(calls, [])
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        result = await energy.async_energy_dashboard_payload(self.hass, selection, now=now)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["totals"]["grid_import"], 1.5)
        self.assertEqual(len(calls), 2)
        again = await energy.async_energy_dashboard_payload(self.hass, selection, now=now)
        self.assertEqual(again, result)
        self.assertEqual(len(calls), 2)

    async def test_current_hour_export_uses_hourly_fallback_without_short_term_rows(self):
        now = datetime(2026, 9, 26, 15, 30, tzinfo=timezone.utc)
        current_hour = datetime(2026, 9, 26, 15, tzinfo=timezone.utc).timestamp()
        prior_hour = datetime(2026, 9, 26, 14, tzinfo=timezone.utc).timestamp()
        calls = self.stub_energy(
            {"energy_sources": [{"type": "grid", "stat_energy_from": "sensor.grid_import",
                                 "stat_energy_to": "sensor.grid_export"}]},
            {
                "hour": {
                    "sensor.grid_import": [{"start": prior_hour, "change": 1.0}],
                    "sensor.grid_export": [{"start": current_hour, "change": 0.75}],
                },
                "5minute": {
                    "sensor.grid_import": [{"start": current_hour, "change": 0.2}],
                },
            },
        )
        selection = self.hass.data[fixtures.CORE.DOMAIN]["selection_model"]
        value = await energy._async_compute_energy_dashboard_payload(
            self.hass, selection, now=now,
        )
        self.assertEqual(value["status"], "ok")
        self.assertAlmostEqual(value["totals"]["grid_import"], 1.2)
        self.assertAlmostEqual(value["totals"]["grid_export"], 0.75)
        self.assertEqual(value["hourly"][-1]["grid_export"], 0.75)
        self.assertEqual(calls[0][2], now)  # hourly query reaches the current hour

    async def test_current_hour_five_minute_rows_replace_hourly_overlap(self):
        now = datetime(2026, 9, 26, 15, 30, tzinfo=timezone.utc)
        current_hour = datetime(2026, 9, 26, 15, tzinfo=timezone.utc).timestamp()
        self.stub_energy(
            {"energy_sources": [{"type": "grid", "stat_energy_to": "sensor.grid_export"}]},
            {
                "hour": {"sensor.grid_export": [{"start": current_hour, "change": 0.75}]},
                "5minute": {"sensor.grid_export": [
                    {"start": current_hour, "change": 0.25},
                    {"start": current_hour + 300, "change": 0.35},
                ]},
            },
        )
        selection = self.hass.data[fixtures.CORE.DOMAIN]["selection_model"]
        value = await energy._async_compute_energy_dashboard_payload(
            self.hass, selection, now=now,
        )
        self.assertAlmostEqual(value["totals"]["grid_export"], 0.6)
        self.assertAlmostEqual(value["hourly"][-1]["grid_export"], 0.6)

    async def test_paired_client_exposes_partial_grid_export_with_coverage(self):
        current_hour = datetime.now(timezone.utc).replace(
            minute=0, second=0, microsecond=0,
        ).timestamp()
        self.stub_energy(
            {"energy_sources": [
                {"type": "grid", "stat_energy_to": "sensor.enbw_export"},
                {"type": "grid", "stat_energy_to": "sensor.other_export"},
            ]},
            {"hour": {"sensor.enbw_export": [{"start": current_hour, "change": 0.84}]},
             "5minute": {}},
        )
        first = await flow.FlowConfigurationTests.client_response(self)
        self.assertEqual(first["energy_dashboard"]["status"], "loading")
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        response = await flow.FlowConfigurationTests.client_response(self)
        report = response["energy_dashboard"]
        self.assertEqual(report["totals"]["grid_export"], 0.84)
        self.assertEqual(report["coverage"]["grid_export"], {
            "configured_sources": 2, "reporting_sources": 1,
        })
        self.assertNotIn("home_consumption", report["totals"])

    async def test_unconfigured_and_recorder_failure_have_explicit_status(self):
        selection = self.hass.data[fixtures.CORE.DOMAIN]["selection_model"]
        self.stub_energy(None)
        value = await energy._async_compute_energy_dashboard_payload(self.hass, selection)
        self.assertEqual(value["status"], "unconfigured")
        self.stub_energy({"energy_sources": [{"type": "solar", "stat_energy_from": "sensor.pv"}]}, error=True)
        with self.assertLogs(level="ERROR"):
            value = await energy._async_compute_energy_dashboard_payload(self.hass, selection)
        self.assertEqual(value["status"], "recorder_unavailable")

    async def test_paired_client_receives_energy_data_without_room_entity_exposure(self):
        sample = datetime.now(timezone.utc).timestamp() - 3600
        self.stub_energy(
            {"energy_sources": [{"type": "solar", "stat_energy_from": "solar:external"}]},
            {"hour": {"solar:external": [{"start": sample, "change": 2.25}]}, "5minute": {}},
        )
        first = await flow.FlowConfigurationTests.client_response(self)
        self.assertEqual(first["energy_dashboard"]["status"], "loading")
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        second = await flow.FlowConfigurationTests.client_response(self)
        self.assertEqual(second["energy_dashboard"]["totals"].get("solar_production"), 2.25)
        self.assertNotIn("solar:external", [item["entity_id"] for item in second["entities"]])


if __name__ == "__main__":
    unittest.main()
