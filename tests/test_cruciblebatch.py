"""Smoke suite for CrucibleBatch.

Runs the CLI as a real subprocess with HOME pointed at a throwaway temp
directory, so the developer's own ~/.cruciblebatch.json is never touched.

    python -m unittest discover -s tests

Standard library only; no network, no fixtures on disk.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "cruciblebatch.py")

sys.path.insert(0, ROOT)

import cruciblebatch  # noqa: E402  (path set up above)


class CliTestCase(unittest.TestCase):
    """Base class: isolated HOME, subprocess runner, store readers."""

    def setUp(self):
        self._home_dir = tempfile.TemporaryDirectory()
        self.home = self._home_dir.name
        self.data_file = os.path.join(self.home, ".cruciblebatch.json")

    def tearDown(self):
        self._home_dir.cleanup()

    def run_cli(self, *args):
        env = dict(os.environ)
        env["HOME"] = self.home
        env["TERM"] = "dumb"
        env.pop("NO_COLOR", None)
        return subprocess.run(
            [sys.executable, SCRIPT] + list(args),
            capture_output=True,
            text=True,
            env=env,
            cwd=ROOT,
            timeout=60,
        )

    def read_store(self):
        with open(self.data_file, "r", encoding="utf-8") as handle:
            return json.load(handle)

    def read_bytes(self):
        with open(self.data_file, "rb") as handle:
            return handle.read()

    def assert_ok(self, result):
        self.assertEqual(
            result.returncode, 0, msg="stdout={!r} stderr={!r}".format(result.stdout, result.stderr)
        )

    def assert_failed(self, result, exit_code=2):
        self.assertEqual(
            result.returncode,
            exit_code,
            msg="stdout={!r} stderr={!r}".format(result.stdout, result.stderr),
        )
        self.assertTrue(result.stderr.strip(), "an error must be reported on stderr")


class EmptyStateTests(CliTestCase):
    def test_log_list_empty_state_names_the_first_command(self):
        result = self.run_cli("log", "list")
        self.assert_ok(result)
        self.assertIn("No charges are logged yet", result.stdout)
        self.assertIn("cruciblebatch charge --alloy ADC12 --target 100", result.stdout)
        self.assertFalse(os.path.exists(self.data_file), "reads must never create the store")

    def test_two_empty_runs_write_nothing(self):
        first = self.run_cli("log", "list")
        second = self.run_cli("log", "list")
        self.assert_ok(first)
        self.assert_ok(second)
        self.assertEqual(first.stdout, second.stdout)
        self.assertFalse(os.path.exists(self.data_file))

    def test_store_path_resolves_through_home(self):
        with mock.patch.dict(os.environ, {"HOME": self.home}):
            self.assertEqual(cruciblebatch.store_path(), self.data_file)


class MalformedStoreTests(CliTestCase):
    def test_malformed_file_is_reported_and_left_untouched(self):
        with open(self.data_file, "w", encoding="utf-8") as handle:
            handle.write("{not json")
        before = self.read_bytes()

        result = self.run_cli("log", "list")

        self.assert_failed(result, exit_code=3)
        self.assertIn(self.data_file, result.stderr)
        self.assertEqual(self.read_bytes(), before)

    def test_malformed_file_blocks_a_write(self):
        with open(self.data_file, "w", encoding="utf-8") as handle:
            handle.write("{not json")
        before = self.read_bytes()

        result = self.run_cli("charge", "--alloy", "ADC12", "--target", "100")

        self.assert_failed(result, exit_code=3)
        self.assertEqual(self.read_bytes(), before)


class ChargeTests(CliTestCase):
    def test_adc12_split_is_sixty_forty(self):
        result = self.run_cli("charge", "--alloy", "ADC12", "--target", "100")
        self.assert_ok(result)
        for fragment in ("ADC12", "100.0 kg", "60.0 kg", "40.0 kg", "L1", "1.50"):
            self.assertIn(fragment, result.stdout)

    def test_charge_persists_linked_records(self):
        self.assert_ok(self.run_cli("charge", "--alloy", "ADC12", "--target", "100"))

        self.assertTrue(os.path.exists(self.data_file))
        with open(self.data_file, "r", encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("\n  ", text, "the store must be indented, human-readable JSON")

        store = self.read_store()
        self.assertEqual(len(store["charges"]), 1)
        self.assertEqual(len(store["log"]), 1)
        charge = store["charges"][0]
        record = store["log"][0]
        self.assertEqual(charge["charge_id"], "C1")
        self.assertEqual(record["log_id"], "L1")
        self.assertEqual(record["charge_id"], charge["charge_id"])
        self.assertEqual(record["alloy"], "ADC12")
        self.assertEqual(record["target_kg"], 100.0)
        self.assertEqual(record["scrap_kg"], 60.0)
        self.assertEqual(record["ingot_kg"], 40.0)
        self.assertEqual(record["ratio"], 1.5)

        listing = self.run_cli("log", "list")
        self.assert_ok(listing)
        self.assertIn("L1", listing.stdout)
        self.assertIn("1.50", listing.stdout)

    def test_no_temp_files_are_left_behind(self):
        self.assert_ok(self.run_cli("charge", "--alloy", "A356", "--target", "42"))
        self.assertEqual(sorted(os.listdir(self.home)), [".cruciblebatch.json"])

    def test_non_positive_and_non_numeric_targets_are_rejected(self):
        for raw in ("-5", "0", "abc", ""):
            with self.subTest(target=raw):
                result = self.run_cli("charge", "--alloy", "ADC12", "--target", raw)
                self.assert_failed(result)
                self.assertIn("positive number", result.stderr)
                self.assertFalse(os.path.exists(self.data_file))

    def test_unknown_alloy_lists_the_three_alloys_and_writes_nothing(self):
        self.assert_ok(self.run_cli("charge", "--alloy", "ADC12", "--target", "100"))
        before = self.read_bytes()

        result = self.run_cli("charge", "--alloy", "UNKNOWN", "--target", "100")

        self.assert_failed(result)
        for name in ("ADC12", "A356", "ZAMAK3"):
            self.assertIn(name, result.stderr)
        self.assertEqual(self.read_bytes(), before)

    def test_lowercase_alloy_name_is_accepted_and_normalised(self):
        result = self.run_cli("charge", "--alloy", "adc12", "--target", "100")
        self.assert_ok(result)
        self.assertEqual(self.read_store()["charges"][0]["alloy"], "ADC12")

    def test_target_too_small_for_the_scrap_fraction_is_rejected(self):
        result = self.run_cli("charge", "--alloy", "ADC12", "--target", "0.1")
        self.assert_failed(result)
        self.assertIn("too small", result.stderr)
        self.assertFalse(os.path.exists(self.data_file))

    def test_zamak3_split_is_thirty_seventy(self):
        result = self.run_cli("charge", "--alloy", "ZAMAK3", "--target", "100")
        self.assert_ok(result)
        self.assertIn("30.0 kg", result.stdout)
        self.assertIn("70.0 kg", result.stdout)


class LogTests(CliTestCase):
    def test_running_average_is_the_mean_of_record_ratios(self):
        self.assert_ok(self.run_cli("charge", "--alloy", "ADC12", "--target", "100"))
        self.assert_ok(self.run_cli("charge", "--alloy", "A356", "--target", "100"))

        result = self.run_cli("log", "list")

        self.assert_ok(result)
        self.assertIn("L1", result.stdout)
        self.assertIn("L2", result.stdout)
        self.assertIn("1.50", result.stdout)
        self.assertIn("1.00", result.stdout)
        self.assertIn("running average ratio 1.25 based on 2 records", result.stdout)

    def test_log_listing_shows_every_column(self):
        self.assert_ok(self.run_cli("charge", "--alloy", "A356", "--target", "80"))
        result = self.run_cli("log", "list")
        self.assert_ok(result)
        for header in ("ID", "ALLOY", "TARGET", "SCRAP", "INGOT", "RATIO"):
            self.assertIn(header, result.stdout)
        self.assertIn("80.0 kg", result.stdout)
        self.assertIn("40.0 kg", result.stdout)
        self.assertIn("1.00", result.stdout)

    def test_thousand_record_log_is_listed_quickly(self):
        store = cruciblebatch.empty_store()
        store["charges"] = []
        for index in range(1, 1001):
            ratio = 1.5 if index % 2 else 1.0
            scrap = 60.0 if index % 2 else 50.0
            ingot = 40.0 if index % 2 else 50.0
            store["log"].append(
                {
                    "log_id": "L{}".format(index),
                    "charge_id": "C{}".format(index),
                    "alloy": "ADC12" if index % 2 else "A356",
                    "target_kg": 100.0,
                    "scrap_kg": scrap,
                    "ingot_kg": ingot,
                    "ratio": ratio,
                    "created_at": "2026-01-01T08:00:00",
                }
            )
        store["next_log_seq"] = 1001
        store["next_charge_seq"] = 1001
        with open(self.data_file, "w", encoding="utf-8") as handle:
            json.dump(store, handle, indent=2)

        started = time.perf_counter()
        result = self.run_cli("log", "list")
        elapsed = time.perf_counter() - started

        self.assert_ok(result)
        self.assertIn("based on 1000 records", result.stdout)
        self.assertIn("1.25", result.stdout)
        self.assertLess(elapsed, 2.0, "log list must stay fast with 1,000 records")


class PourTests(CliTestCase):
    def start_heat(self, heat_id="H-1", alloy="ADC12"):
        result = self.run_cli("pour", "start", heat_id, "--alloy", alloy)
        self.assert_ok(result)
        return result

    def test_pour_start_seeds_three_pending_gates(self):
        result = self.start_heat()
        self.assertIn("H-1", result.stdout)
        self.assertIn("ADC12", result.stdout)
        for fragment in ("tap", "700 \u00b0C", "ladle", "690 \u00b0C", "mold", "670 \u00b0C", "pending"):
            self.assertIn(fragment, result.stdout)

        heat = self.read_store()["heats"]["H-1"]
        self.assertEqual(heat["alloy"], "ADC12")
        self.assertEqual(sorted(heat["gates"]), ["ladle", "mold", "tap"])
        self.assertEqual(heat["gates"]["tap"]["target_c"], 700)
        self.assertEqual(heat["gates"]["ladle"]["target_c"], 690)
        self.assertEqual(heat["gates"]["mold"]["target_c"], 670)
        for gate in heat["gates"].values():
            self.assertIsNone(gate["measured_c"])
            self.assertEqual(gate["status"], "pending")

    def test_duplicate_heat_is_rejected_and_the_checklist_is_untouched(self):
        self.start_heat()
        self.assert_ok(self.run_cli("pour", "record", "H-1", "--gate", "tap", "--measured", "705"))
        before = self.read_bytes()

        result = self.run_cli("pour", "start", "H-1", "--alloy", "ADC12")

        self.assert_failed(result)
        self.assertIn("already exists", result.stderr)
        self.assertEqual(self.read_bytes(), before)
        self.assertEqual(self.read_store()["heats"]["H-1"]["gates"]["tap"]["status"], "pass")

    def test_recording_a_passing_gate(self):
        self.start_heat()
        result = self.run_cli("pour", "record", "H-1", "--gate", "tap", "--measured", "705")

        self.assert_ok(result)
        self.assertIn("PASS", result.stdout)
        self.assertNotIn("WARNING", result.stdout)
        self.assertIn("705 \u00b0C", result.stdout)

        gate = self.read_store()["heats"]["H-1"]["gates"]["tap"]
        self.assertEqual(gate["measured_c"], 705)
        self.assertEqual(gate["status"], "pass")
        self.assertIsNotNone(gate["measured_c"])

    def test_recording_a_failing_gate_warns_below_minimum(self):
        self.start_heat()
        self.assert_ok(self.run_cli("pour", "record", "H-1", "--gate", "tap", "--measured", "705"))

        result = self.run_cli("pour", "record", "H-1", "--gate", "mold", "--measured", "640")

        self.assert_ok(result)
        self.assertIn("FAIL", result.stdout)
        self.assertIn("640 \u00b0C", result.stdout)
        self.assertIn("670 \u00b0C", result.stdout)
        self.assertIn("below", result.stdout)
        self.assertIn("mold", result.stdout)

        gates = self.read_store()["heats"]["H-1"]["gates"]
        self.assertEqual(gates["mold"]["measured_c"], 640)
        self.assertEqual(gates["mold"]["status"], "fail")
        self.assertEqual(gates["tap"]["status"], "pass")

    def test_gate_exactly_on_target_passes(self):
        self.start_heat()
        result = self.run_cli("pour", "record", "H-1", "--gate", "ladle", "--measured", "690")
        self.assert_ok(result)
        self.assertIn("PASS", result.stdout)
        self.assertEqual(self.read_store()["heats"]["H-1"]["gates"]["ladle"]["status"], "pass")

    def test_bad_pour_attempts_write_nothing(self):
        self.start_heat()
        before = self.read_bytes()

        cases = [
            ("pour", "record", "H-9", "--gate", "tap", "--measured", "700"),
            ("pour", "record", "H-1", "--gate", "sprue", "--measured", "700"),
            ("pour", "record", "H-1", "--gate", "tap", "--measured", "hot"),
        ]
        for args in cases:
            with self.subTest(args=args):
                result = self.run_cli(*args)
                self.assert_failed(result)
                self.assertEqual(self.read_bytes(), before)

    def test_unknown_gate_error_lists_the_valid_gates(self):
        self.start_heat()
        result = self.run_cli("pour", "record", "H-1", "--gate", "sprue", "--measured", "700")
        self.assert_failed(result)
        for gate in ("tap", "ladle", "mold"):
            self.assertIn(gate, result.stderr)

    def test_unknown_alloy_on_pour_start_writes_nothing(self):
        result = self.run_cli("pour", "start", "H-2", "--alloy", "BRASS")
        self.assert_failed(result)
        self.assertFalse(os.path.exists(self.data_file))

    def test_a356_targets_come_from_the_alloy_table(self):
        self.start_heat("H-7", alloy="A356")
        gates = self.read_store()["heats"]["H-7"]["gates"]
        self.assertEqual(gates["tap"]["target_c"], 730)
        self.assertEqual(gates["ladle"]["target_c"], 720)
        self.assertEqual(gates["mold"]["target_c"], 700)


class HandEditedStoreTests(CliTestCase):
    """A valid-JSON store with hand-edited values must render, never crash."""

    def test_log_listing_degrades_to_dashes_on_junk_numbers(self):
        store = cruciblebatch.empty_store()
        store["log"] = [
            {
                "log_id": "L1",
                "charge_id": "C1",
                "alloy": "ADC12",
                "target_kg": "heavy",
                "scrap_kg": "n/a",
                "ingot_kg": None,
                "ratio": None,
                "created_at": "not-a-date",
            },
            {
                "log_id": "L2",
                "charge_id": "C2",
                "alloy": "A356",
                "target_kg": 100,
                "scrap_kg": 50,
                "ingot_kg": 50,
                "ratio": 1.0,
                "created_at": "2026-01-02T08:00:00",
            },
        ]
        store["next_charge_seq"] = 3
        store["next_log_seq"] = 3
        with open(self.data_file, "w", encoding="utf-8") as handle:
            json.dump(store, handle, indent=2)

        result = self.run_cli("log", "list")

        self.assert_ok(result)
        self.assertIn("L1", result.stdout)
        self.assertIn("not-a-date", result.stdout)
        self.assertIn("-", result.stdout)
        # only the second record carries a usable ratio, and the label says so
        self.assertIn("running average ratio 1.00 based on 1 record of 2 logged", result.stdout)

    def test_heat_with_unusable_gate_target_is_a_data_file_error(self):
        store = cruciblebatch.empty_store()
        store["heats"] = {
            "H-1": {
                "heat_id": "H-1",
                "alloy": "ADC12",
                "gates": {
                    "tap": {"name": "tap", "target_c": "hot", "measured_c": None, "status": "pending"},
                },
                "created_at": "2026-01-01T08:00:00",
                "updated_at": "2026-01-01T08:00:00",
            }
        }
        with open(self.data_file, "w", encoding="utf-8") as handle:
            json.dump(store, handle, indent=2)
        before = self.read_bytes()

        result = self.run_cli("pour", "record", "H-1", "--gate", "tap", "--measured", "700")

        self.assert_failed(result, exit_code=3)
        self.assertIn("H-1", result.stderr)
        self.assertEqual(self.read_bytes(), before)


class HelpTests(CliTestCase):
    def test_help_lists_all_four_verbs_and_the_data_file(self):
        result = self.run_cli("--help")
        self.assert_ok(result)
        self.assertIn("charge", result.stdout)
        self.assertIn("log", result.stdout)
        self.assertIn("pour", result.stdout)
        self.assertIn("~/.cruciblebatch.json", result.stdout)
        for phrase in ("pour start", "pour record", "log list"):
            self.assertIn(phrase, result.stdout)

    def test_subcommand_help_works(self):
        for args in (("charge", "--help"), ("log", "list", "--help"), ("pour", "start", "--help"),
                     ("pour", "record", "--help")):
            with self.subTest(args=args):
                result = self.run_cli(*args)
                self.assert_ok(result)
                self.assertIn("usage:", result.stdout)

    def test_version(self):
        result = self.run_cli("--version")
        self.assert_ok(result)
        self.assertIn("cruciblebatch", result.stdout)

    def test_bare_invocation_prints_help_and_exits_zero(self):
        result = self.run_cli()
        self.assert_ok(result)
        self.assertIn("usage:", result.stdout)


class SplitMathTests(unittest.TestCase):
    """Unit-level checks on the pure computation behind `charge`."""

    def test_adc12_split(self):
        self.assertEqual(cruciblebatch.compute_split("ADC12", 100), (60.0, 40.0, 1.5))

    def test_a356_split(self):
        self.assertEqual(cruciblebatch.compute_split("A356", 100), (50.0, 50.0, 1.0))

    def test_zamak3_split(self):
        self.assertEqual(cruciblebatch.compute_split("ZAMAK3", 100), (30.0, 70.0, 0.43))

    def test_split_rounds_to_one_decimal(self):
        scrap, ingot, ratio = cruciblebatch.compute_split("ADC12", 33.3)
        self.assertEqual(scrap, 20.0)
        self.assertEqual(ingot, 13.3)
        self.assertEqual(round(scrap + ingot, 1), 33.3)
        self.assertEqual(ratio, 1.5)

    def test_ratio_is_recomputed_from_scrap_and_ingot(self):
        self.assertEqual(cruciblebatch.record_ratio({"scrap_kg": 60.0, "ingot_kg": 40.0}), 1.5)
        self.assertEqual(cruciblebatch.record_ratio({"ratio": 1.25}), 1.25)
        self.assertIsNone(cruciblebatch.record_ratio({"ratio": "n/a", "ingot_kg": 0}))


if __name__ == "__main__":
    unittest.main()
