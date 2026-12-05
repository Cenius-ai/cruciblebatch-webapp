#!/usr/bin/env python3
"""CrucibleBatch - foundry melt charge calculator and pour temperature checklist.

Single-file, standard-library-only CLI for a small non-ferrous foundry:

  charge        split a target charge weight into scrap and virgin ingot
  log list      print the scrap-to-ingot ratio log with a running average
  pour start    build a per-heat pour temperature checklist
  pour record   record a measured gate temperature against a heat

State lives in one human-readable JSON document at ~/.cruciblebatch.json and is
written atomically (temp file in the same directory + os.replace), so an
interrupted run can never truncate the log.

Exit codes: 0 success, 2 usage/validation error, 3 data-file error.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import re
import sys
import tempfile
from datetime import datetime

__version__ = "1.0.0"

PROGRAM = "cruciblebatch"
DATA_FILE_NAME = ".cruciblebatch.json"
STORE_VERSION = 1

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_DATA = 3

GATES = ("tap", "ladle", "mold")
STATUS_PENDING = "pending"
STATUS_PASS = "pass"
STATUS_FAIL = "fail"

# Built-in alloy table: scrap fraction of the charge plus the three pour gate
# targets. One table feeds both the charge split and the pour checklist so the
# two can never disagree.
ALLOY_TABLE = {
    "ADC12": {"scrap_fraction": 0.60, "tap_c": 700, "ladle_c": 690, "mold_c": 670},
    "A356": {"scrap_fraction": 0.50, "tap_c": 730, "ladle_c": 720, "mold_c": 700},
    "ZAMAK3": {"scrap_fraction": 0.30, "tap_c": 420, "ladle_c": 410, "mold_c": 400},
}
ALLOY_NAMES = tuple(ALLOY_TABLE)

# Committed design direction (see DESIGN.md): calm-precise terminal surface, one
# accent used only for primary status, monospace aligned columns, ASCII rules.
THEME = {
    "accent_oklch": "oklch(0.58 0.12 162)",
    "accent_hex": "#1a9064",
    "accent_rgb": (26, 144, 100),
    "fail_rgb": (206, 92, 80),
    "warn_rgb": (214, 158, 62),
    "muted_rgb": (124, 134, 130),
}

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


class CrucibleError(Exception):
    """Base error carrying the process exit code the CLI must return."""

    exit_code = EXIT_USAGE

    def __init__(self, message, hint=None):
        super().__init__(message)
        self.message = message
        self.hint = hint


class ValidationError(CrucibleError):
    """Bad alloy, weight, heat id, gate or temperature: nothing is written."""

    exit_code = EXIT_USAGE


class DataFileError(CrucibleError):
    """The state document could not be read or written."""

    exit_code = EXIT_DATA


# --------------------------------------------------------------------------
# Terminal styling
# --------------------------------------------------------------------------


class Style:
    """ANSI styling that is a no-op unless stdout is an interactive terminal."""

    def __init__(self, enabled):
        self.enabled = bool(enabled)

    def _paint(self, text, rgb):
        if not self.enabled:
            return text
        red, green, blue = rgb
        return "\x1b[38;2;{};{};{}m{}\x1b[0m".format(red, green, blue, text)

    def accent(self, text):
        return self._paint(text, THEME["accent_rgb"])

    def fail(self, text):
        return self._paint(text, THEME["fail_rgb"])

    def warn(self, text):
        return self._paint(text, THEME["warn_rgb"])

    def muted(self, text):
        return self._paint(text, THEME["muted_rgb"])

    def status(self, status):
        if status == STATUS_PASS:
            return self.accent(status)
        if status == STATUS_FAIL:
            return self.fail(status)
        return self.muted(status)


def use_color(args):
    """Colour only on a TTY, and never when NO_COLOR / TERM=dumb says so."""
    if getattr(args, "no_color", False):
        return False
    if os.environ.get("NO_COLOR") is not None:
        return False
    if os.environ.get("TERM") == "dumb":
        return False
    try:
        return sys.stdout.isatty()
    except (AttributeError, ValueError):
        return False


# --------------------------------------------------------------------------
# Formatting helpers
# --------------------------------------------------------------------------


def visible_len(text):
    return len(_ANSI_RE.sub("", text))


def as_number(value):
    """Finite float for a stored value, or None when it is not a usable number.

    A hand-edited data file can legally hold a JSON string or object where the
    tool expects a number; rendering must degrade to "-" instead of raising.
    """
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def format_kg(value):
    number = as_number(value)
    if number is None:
        return "-"
    return "{:.1f} kg".format(number)


def format_temp(value):
    number = as_number(value)
    if number is None:
        return "-"
    if number.is_integer():
        return "{} \u00b0C".format(int(number))
    return "{:.1f} \u00b0C".format(number)


def format_ratio(value):
    number = as_number(value)
    if number is None:
        return "-"
    return "{:.2f}".format(number)


def format_created_at(stamp):
    """Humanised timestamp for the log tables; falls back to the raw value."""
    try:
        return datetime.fromisoformat(str(stamp)).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return str(stamp)


def now_iso():
    return datetime.now().replace(microsecond=0).isoformat()


def record_ratio(record):
    """Per-record scrap/ingot ratio, recomputed when the stored value is bad."""
    ratio = as_number(record.get("ratio"))
    if ratio is not None:
        return ratio
    scrap = as_number(record.get("scrap_kg"))
    ingot = as_number(record.get("ingot_kg"))
    if scrap is not None and ingot is not None and ingot > 0:
        return round(scrap / ingot, 2)
    return None


def usable_ratios(records):
    """Per-record ratios that can be averaged (a record may carry no usable ratio)."""
    ratios = []
    for record in records:
        ratio = record_ratio(record)
        if ratio is not None:
            ratios.append(ratio)
    return ratios


def running_average(records):
    """Plain mean of the per-record ratios, rounded to 2 dp; None when unavailable."""
    ratios = usable_ratios(records)
    if not ratios:
        return None
    return round(sum(ratios) / len(ratios), 2)


def emit_json(payload):
    """--json: one stable JSON document on stdout, for scripts and pipelines."""
    print(json.dumps(payload, indent=2))


def render_table(headers, rows, aligns=None, indent=" "):
    """Aligned monospace columns; trailing padding on the last column is cut."""
    aligns = aligns or ["left"] * len(headers)
    widths = [visible_len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], visible_len(cell))

    def format_row(cells):
        padded = []
        last = len(cells) - 1
        for index, cell in enumerate(cells):
            if index == last:
                padded.append(cell)
                continue
            fill = widths[index] - visible_len(cell)
            if aligns[index] == "right":
                padded.append(" " * fill + cell)
            else:
                padded.append(cell + " " * fill)
        return (indent + "  ".join(padded)).rstrip()

    lines = [format_row(list(headers))]
    lines.append(indent + "  ".join("-" * width for width in widths))
    for row in rows:
        lines.append(format_row(list(row)))
    return "\n".join(lines)


def display_store_path(path):
    """Shorten ~/.cruciblebatch.json back to the form the operator typed."""
    home = os.path.expanduser("~")
    if path == os.path.join(home, DATA_FILE_NAME):
        return "~/" + DATA_FILE_NAME
    return path


# --------------------------------------------------------------------------
# Store: one JSON document, atomic replace
# --------------------------------------------------------------------------


def store_path():
    return os.path.expanduser(os.path.join("~", DATA_FILE_NAME))


def empty_store():
    return {
        "version": STORE_VERSION,
        "next_charge_seq": 1,
        "next_log_seq": 1,
        "charges": [],
        "log": [],
        "heats": {},
    }


def _int_or(value, default):
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return default


def _next_seq(records, field, prefix):
    highest = 0
    for record in records:
        if not isinstance(record, dict):
            continue
        value = str(record.get(field, ""))
        if value.startswith(prefix) and value[len(prefix):].isdigit():
            highest = max(highest, int(value[len(prefix):]))
    return highest + 1


def normalize_store(raw, path):
    if not isinstance(raw, dict):
        raise DataFileError(
            "data file {} is malformed: the top-level JSON value must be an object".format(path)
        )
    store = empty_store()
    for key in ("charges", "log"):
        value = raw.get(key, [])
        if not isinstance(value, list):
            raise DataFileError(
                "data file {} is malformed: '{}' must be a JSON array".format(path, key)
            )
        store[key] = [item for item in value if isinstance(item, dict)]
    heats = raw.get("heats", {})
    if not isinstance(heats, dict):
        raise DataFileError(
            "data file {} is malformed: 'heats' must be a JSON object".format(path)
        )
    store["heats"] = {str(heat_id): heat for heat_id, heat in heats.items() if isinstance(heat, dict)}
    store["next_charge_seq"] = max(
        _int_or(raw.get("next_charge_seq"), 1), _next_seq(store["charges"], "charge_id", "C")
    )
    store["next_log_seq"] = max(
        _int_or(raw.get("next_log_seq"), 1), _next_seq(store["log"], "log_id", "L")
    )
    return store


def load_store(path):
    """Return (store, existed). A missing file is an empty store, not an error."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except FileNotFoundError:
        return empty_store(), False
    except json.JSONDecodeError as error:
        raise DataFileError(
            "cannot read data file {}: malformed JSON ({} at line {})".format(
                path, error.msg, error.lineno
            ),
            hint="fix or move the file aside; nothing was written",
        )
    except OSError as error:
        raise DataFileError(
            "cannot read data file {}: {}".format(path, error.strerror or error),
            hint="check the file permissions on the data file",
        )
    return normalize_store(raw, path), True


def save_store(path, store):
    """Write via temp file + os.replace so a crash cannot truncate the log."""
    directory = os.path.dirname(path) or "."
    temp_path = None
    try:
        os.makedirs(directory, exist_ok=True)
        handle_fd, temp_path = tempfile.mkstemp(
            dir=directory, prefix=".cruciblebatch-", suffix=".tmp"
        )
        with os.fdopen(handle_fd, "w", encoding="utf-8") as handle:
            json.dump(store, handle, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
        temp_path = None
    except OSError as error:
        raise DataFileError(
            "cannot write data file {}: {}".format(path, error.strerror or error),
            hint="check the directory permissions; nothing was written",
        )
    finally:
        if temp_path is not None:
            with contextlib.suppress(OSError):
                os.unlink(temp_path)


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------


def resolve_alloy(raw_name):
    name = str(raw_name or "").strip().upper()
    if name not in ALLOY_TABLE:
        raise ValidationError(
            "unknown alloy '{}'".format(raw_name),
            hint="valid alloys: {}. Example: {} charge --alloy ADC12 --target 100".format(
                ", ".join(ALLOY_NAMES), PROGRAM
            ),
        )
    return name


def parse_target_kg(raw):
    try:
        value = float(str(raw).strip())
    except (TypeError, ValueError):
        raise ValidationError(
            "target weight must be a positive number in kg (got '{}')".format(raw)
        )
    if not math.isfinite(value) or value <= 0:
        raise ValidationError(
            "target weight must be a positive number in kg (got '{}')".format(raw)
        )
    return value


def parse_measured_c(raw):
    try:
        value = float(str(raw).strip())
    except (TypeError, ValueError):
        raise ValidationError(
            "measured temperature must be a number in \u00b0C (got '{}')".format(raw)
        )
    if not math.isfinite(value):
        raise ValidationError(
            "measured temperature must be a number in \u00b0C (got '{}')".format(raw)
        )
    return round(value, 1)


def resolve_gate(raw_gate):
    gate = str(raw_gate or "").strip().lower()
    if gate not in GATES:
        raise ValidationError(
            "unknown gate '{}'".format(raw_gate),
            hint="valid gates: {}".format(", ".join(GATES)),
        )
    return gate


def require_heat_id(raw_heat_id):
    heat_id = str(raw_heat_id or "").strip()
    if not heat_id:
        raise ValidationError(
            "heat id must not be empty",
            hint="example: {} pour start H-1 --alloy ADC12".format(PROGRAM),
        )
    return heat_id


def minimum_target_kg(alloy_name):
    """Smallest 0.1 kg target that still leaves a virgin-ingot portion."""
    fraction = ALLOY_TABLE[alloy_name]["scrap_fraction"]
    for step in range(1, 101):
        candidate = step / 10.0
        scrap = round(candidate * fraction, 1)
        if round(candidate - scrap, 1) > 0:
            return candidate
    return 10.0


def compute_split(alloy_name, target_kg):
    """Return (scrap_kg, virgin_ingot_kg, ratio) for an alloy and target weight."""
    fraction = ALLOY_TABLE[alloy_name]["scrap_fraction"]
    scrap_kg = round(target_kg * fraction, 1)
    ingot_kg = round(target_kg - scrap_kg, 1)
    if ingot_kg <= 0:
        raise ValidationError(
            "target weight {} is too small for {}: {:.0%} scrap leaves no virgin ingot".format(
                format_kg(target_kg), alloy_name, fraction
            ),
            hint="use at least {} for {}".format(
                format_kg(minimum_target_kg(alloy_name)), alloy_name
            ),
        )
    return scrap_kg, ingot_kg, round(scrap_kg / ingot_kg, 2)


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------


def print_banner(title, path):
    print("CrucibleBatch  {}".format(title))
    print("data file       {}".format(display_store_path(path)))
    print()


def print_charge_summary(path, charge, log_record, style):
    fraction = ALLOY_TABLE[charge["alloy"]]["scrap_fraction"]
    rows = [
        ("alloy", charge["alloy"]),
        ("target", format_kg(charge["target_kg"])),
        ("scrap", "{}   ({:.0%} scrap fraction)".format(format_kg(charge["scrap_kg"]), fraction)),
        ("virgin ingot", format_kg(charge["virgin_kg"])),
        ("ratio", format_ratio(log_record["ratio"])),
        ("charge id", charge["charge_id"]),
        ("log record", "{}  ({})".format(log_record["log_id"], format_created_at(charge["created_at"]))),
    ]
    print_banner("melt charge", path)
    width = max(len(label) for label, _ in rows)
    for label, value in rows:
        print("  {:<{width}}  {}".format(label, value, width=width))
    print()
    print(
        style.accent(
            "saved. review the ratio log with:  {} log list".format(PROGRAM)
        )
    )


def print_log_table(path, records, style):
    print_banner("scrap-to-ingot ratio log", path)
    rows = []
    for record in records:
        ratio = record_ratio(record)
        rows.append(
            [
                str(record.get("log_id", "-")),
                str(record.get("alloy", "-")),
                format_kg(record.get("target_kg", 0.0)),
                format_kg(record.get("scrap_kg", 0.0)),
                format_kg(record.get("ingot_kg", 0.0)),
                format_ratio(ratio) if ratio is not None else "-",
                format_created_at(record.get("created_at", "-")),
            ]
        )
    print(
        render_table(
            ["ID", "ALLOY", "TARGET", "SCRAP", "INGOT", "RATIO", "LOGGED"],
            rows,
            aligns=["left", "left", "right", "right", "right", "right", "left"],
        )
    )
    print()
    count = len(records)
    usable = len(usable_ratios(records))
    average = running_average(records)
    if average is not None:
        noun = "record" if usable == 1 else "records"
        label = "based on {} {}".format(usable, noun)
        if usable != count:
            label += " of {} logged".format(count)
        print(
            "running average ratio {} {}".format(
                style.accent(format_ratio(average)), label
            )
        )
    else:
        noun = "record" if count == 1 else "records"
        verb = "carries" if count == 1 else "carry"
        print(
            "running average ratio unavailable: {} {} no usable ratio".format(noun, verb)
        )


def gate_rows(heat, style):
    rows = []
    for gate_name in GATES:
        gate = (heat.get("gates") or {}).get(gate_name) or {}
        measured = gate.get("measured_c")
        status = str(gate.get("status", STATUS_PENDING))
        rows.append(
            [
                gate_name,
                format_temp(gate.get("target_c", 0)),
                format_temp(measured) if isinstance(measured, (int, float)) else "-",
                style.status(status),
            ]
        )
    return rows


def print_checklist(path, heat, style, heading):
    print_banner(heading, path)
    print("alloy           {}".format(heat.get("alloy", "-")))
    print()
    print(
        render_table(
            ["GATE", "TARGET", "MEASURED", "STATUS"],
            gate_rows(heat, style),
            aligns=["left", "right", "right", "left"],
        )
    )
    print()
    pending = []
    failures = 0
    for gate_name in GATES:
        gate = (heat.get("gates") or {}).get(gate_name) or {}
        status = str(gate.get("status", STATUS_PENDING))
        if status == STATUS_PENDING:
            pending.append(gate_name)
        elif status == STATUS_FAIL:
            failures += 1
    heat_id = heat.get("heat_id", "-")
    if pending:
        print(
            "next: {} pour record {} --gate {} --measured <C>".format(
                PROGRAM, heat_id, pending[0]
            )
        )
    elif failures:
        print(
            style.fail(
                "all three gates recorded - {} gate(s) below minimum".format(failures)
            )
        )
    else:
        print(style.accent("all three gates recorded - all gates on temperature"))


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------


def command_charge(args, style):
    path = store_path()
    alloy_name = resolve_alloy(args.alloy)
    target_kg = parse_target_kg(args.target)
    scrap_kg, ingot_kg, ratio = compute_split(alloy_name, target_kg)

    store, _ = load_store(path)
    created_at = now_iso()
    charge_id = "C{}".format(store["next_charge_seq"])
    log_id = "L{}".format(store["next_log_seq"])
    charge = {
        "charge_id": charge_id,
        "alloy": alloy_name,
        "target_kg": target_kg,
        "scrap_kg": scrap_kg,
        "virgin_kg": ingot_kg,
        "created_at": created_at,
    }
    log_record = {
        "log_id": log_id,
        "charge_id": charge_id,
        "alloy": alloy_name,
        "target_kg": target_kg,
        "scrap_kg": scrap_kg,
        "ingot_kg": ingot_kg,
        "ratio": ratio,
        "created_at": created_at,
    }
    store["charges"].append(charge)
    store["log"].append(log_record)
    store["next_charge_seq"] += 1
    store["next_log_seq"] += 1
    save_store(path, store)
    if getattr(args, "json", False):
        emit_json(
            {
                "command": "charge",
                "data_file": path,
                "charge": charge,
                "log_record": log_record,
            }
        )
        return
    print_charge_summary(path, charge, log_record, style)


def command_log_list(args, style):
    path = store_path()
    store, _ = load_store(path)
    if getattr(args, "json", False):
        emit_json(
            {
                "command": "log list",
                "data_file": path,
                "count": len(store["log"]),
                "running_average_ratio": running_average(store["log"]),
                "records": store["log"],
            }
        )
        return
    if not store["log"]:
        print_banner("scrap-to-ingot ratio log", path)
        print("No charges are logged yet.")
        print()
        print("Log the first charge with:")
        print("  {} charge --alloy ADC12 --target 100".format(PROGRAM))
        print()
        print("(nothing was written to the data file)")
        return
    print_log_table(path, store["log"], style)


def command_pour_start(args, style):
    path = store_path()
    heat_id = require_heat_id(args.heat_id)
    alloy_name = resolve_alloy(args.alloy)
    alloy = ALLOY_TABLE[alloy_name]

    store, _ = load_store(path)
    if heat_id in store["heats"]:
        raise ValidationError(
            "heat {} already exists".format(heat_id),
            hint="record a gate against it: {} pour record {} --gate tap --measured 705".format(
                PROGRAM, heat_id
            ),
        )
    created_at = now_iso()
    gates = {
        gate_name: {
            "name": gate_name,
            "target_c": alloy["{}_c".format(gate_name)],
            "measured_c": None,
            "status": STATUS_PENDING,
        }
        for gate_name in GATES
    }
    heat = {
        "heat_id": heat_id,
        "alloy": alloy_name,
        "gates": gates,
        "created_at": created_at,
        "updated_at": created_at,
    }
    store["heats"][heat_id] = heat
    save_store(path, store)
    if getattr(args, "json", False):
        emit_json({"command": "pour start", "data_file": path, "heat": heat})
        return
    print_checklist(path, heat, style, "pour checklist - heat {}".format(heat_id))
    print()
    print(style.muted("started. the checklist is saved; record each gate as it is poured."))


def command_pour_record(args, style):
    path = store_path()
    heat_id = require_heat_id(args.heat_id)
    gate_name = resolve_gate(args.gate)
    measured_c = parse_measured_c(args.measured)

    store, _ = load_store(path)
    heat = store["heats"].get(heat_id)
    if not isinstance(heat, dict):
        raise ValidationError(
            "unknown heat '{}'".format(heat_id),
            hint="start it first: {} pour start {} --alloy ADC12".format(PROGRAM, heat_id),
        )
    gates = heat.get("gates")
    gate = gates.get(gate_name) if isinstance(gates, dict) else None
    if not isinstance(gate, dict):
        raise DataFileError(
            "heat {} in {} has no '{}' gate".format(heat_id, path, gate_name),
            hint="re-create the checklist with {} pour start".format(PROGRAM),
        )
    target_c = as_number(gate.get("target_c"))
    if target_c is None:
        raise DataFileError(
            "heat {} in {} has a non-numeric target for gate '{}'".format(
                heat_id, path, gate_name
            ),
            hint="re-create the checklist with {} pour start".format(PROGRAM),
        )

    status = STATUS_PASS if measured_c >= target_c else STATUS_FAIL
    gate["measured_c"] = measured_c
    gate["status"] = status
    heat["updated_at"] = now_iso()
    save_store(path, store)

    if getattr(args, "json", False):
        emit_json(
            {
                "command": "pour record",
                "data_file": path,
                "heat_id": heat_id,
                "gate": gate_name,
                "measured_c": measured_c,
                "target_c": target_c,
                "status": status,
                "below_minimum": status == STATUS_FAIL,
                "heat": heat,
            }
        )
        return

    print_banner("pour record - heat {}".format(heat_id), path)
    verdict = style.accent("PASS") if status == STATUS_PASS else style.fail("FAIL")
    print(
        "{}  {}  measured {}  (target {})".format(
            gate_name, verdict, format_temp(measured_c), format_temp(target_c)
        )
    )
    if status == STATUS_FAIL:
        print(
            style.warn(
                "WARNING: {} measured {} is below the {} minimum for alloy {}. "
                "Do not pour this gate until it is back on temperature.".format(
                    gate_name,
                    format_temp(measured_c),
                    format_temp(target_c),
                    heat.get("alloy", "-"),
                )
            )
        )
    print()
    print_checklist(path, heat, style, "pour checklist - heat {}".format(heat_id))


# --------------------------------------------------------------------------
# Argument parsing
# --------------------------------------------------------------------------


def build_epilog():
    return """commands:
  charge        compute the scrap / virgin-ingot split for an alloy and log it
  log list      print the scrap-to-ingot ratio log with a running average
  pour start    create a pour temperature checklist for a heat
  pour record   record a measured gate temperature against a heat

alloys:
  ADC12   60% scrap / 40% ingot    tap 700 \u00b0C  ladle 690 \u00b0C  mold 670 \u00b0C
  A356    50% scrap / 50% ingot    tap 730 \u00b0C  ladle 720 \u00b0C  mold 700 \u00b0C
  ZAMAK3  30% scrap / 70% ingot    tap 420 \u00b0C  ladle 410 \u00b0C  mold 400 \u00b0C

state file:
  ~/.cruciblebatch.json (resolved: {path})
  one indented JSON document, written atomically via temp file + os.replace

exit codes:
  0 success   2 usage or validation error   3 data-file error

scripting:
  every command accepts --json for one stable JSON document on stdout

examples:
  {program} charge --alloy ADC12 --target 100
  {program} log list
  {program} pour start H-1 --alloy ADC12
  {program} pour record H-1 --gate tap --measured 705
  {program} pour record H-1 --gate mold --measured 640
""".format(path=store_path(), program=PROGRAM)


def _add_color_flag(parser, help_text=None):
    parser.add_argument(
        "--no-color",
        action="store_true",
        default=argparse.SUPPRESS,
        help=help_text if help_text else argparse.SUPPRESS,
    )


def _add_json_flag(parser, help_text=None):
    parser.add_argument(
        "--json",
        action="store_true",
        default=argparse.SUPPRESS,
        help=help_text if help_text else argparse.SUPPRESS,
    )


def build_parser():
    parser = argparse.ArgumentParser(
        prog=PROGRAM,
        description=(
            "Foundry melt charge calculator by alloy, scrap-to-ingot ratio log "
            "and per-heat pour temperature checklist."
        ),
        epilog=build_epilog(),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version", action="version", version="{} {}".format(PROGRAM, __version__)
    )
    _add_color_flag(parser, "disable ANSI colour (also honours NO_COLOR)")
    _add_json_flag(parser, "print machine-readable JSON on stdout (for scripting)")

    subparsers = parser.add_subparsers(dest="command", metavar="command")

    charge = subparsers.add_parser(
        "charge",
        help="compute the scrap / virgin-ingot split for an alloy and save it",
        description=(
            "Compute the required scrap and virgin-ingot weights for an alloy and "
            "target charge weight, then append the charge to the ratio log."
        ),
    )
    charge.add_argument("--alloy", required=True, metavar="ALLOY", help="ADC12, A356 or ZAMAK3")
    charge.add_argument("--target", required=True, metavar="KG", help="target charge weight in kg (> 0)")
    _add_color_flag(charge)
    _add_json_flag(charge)
    charge.set_defaults(handler=command_charge)

    log = subparsers.add_parser(
        "log",
        help="inspect the scrap-to-ingot ratio log",
        description="Inspect the persistent scrap-to-ingot ratio log.",
    )
    log_sub = log.add_subparsers(dest="log_command", metavar="command")
    log_list = log_sub.add_parser(
        "list",
        help="print every logged charge with ratios and the running average",
        description=(
            "Print every logged charge with its scrap-to-ingot ratio and the running "
            "average ratio across all records."
        ),
    )
    _add_color_flag(log_list)
    _add_json_flag(log_list)
    log_list.set_defaults(handler=command_log_list)

    pour = subparsers.add_parser(
        "pour",
        help="build and record a per-heat pour temperature checklist",
        description="Build and record a per-heat pour temperature checklist.",
    )
    pour_sub = pour.add_subparsers(dest="pour_command", metavar="command")

    pour_start = pour_sub.add_parser(
        "start",
        help="create a pour checklist for a heat with tap/ladle/mold targets",
        description=(
            "Create and persist a pour checklist for a heat. Target temperatures come "
            "from the built-in alloy table; all three gates start pending."
        ),
    )
    pour_start.add_argument("heat_id", metavar="HEAT_ID", help="operator heat id, e.g. H-1")
    pour_start.add_argument("--alloy", required=True, metavar="ALLOY", help="ADC12, A356 or ZAMAK3")
    _add_color_flag(pour_start)
    _add_json_flag(pour_start)
    pour_start.set_defaults(handler=command_pour_start)

    pour_record = pour_sub.add_parser(
        "record",
        help="record a measured gate temperature and flag pass/fail",
        description=(
            "Record the measured temperature for one gate of a heat, set its status to "
            "pass or fail, and reprint the full checklist."
        ),
    )
    pour_record.add_argument("heat_id", metavar="HEAT_ID", help="heat id from pour start")
    pour_record.add_argument("--gate", required=True, metavar="GATE", help="tap, ladle or mold")
    pour_record.add_argument("--measured", required=True, metavar="C", help="measured temperature in \u00b0C")
    _add_color_flag(pour_record)
    _add_json_flag(pour_record)
    pour_record.set_defaults(handler=command_pour_record)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    style = Style(use_color(args))

    if not args.command:
        parser.print_help()
        return EXIT_OK
    if args.command == "log" and not getattr(args, "log_command", None):
        print("error: log needs a subcommand (log list)", file=sys.stderr)
        print("hint: {} log list".format(PROGRAM), file=sys.stderr)
        return EXIT_USAGE
    if args.command == "pour" and not getattr(args, "pour_command", None):
        print("error: pour needs a subcommand (pour start or pour record)", file=sys.stderr)
        print(
            "hint: {} pour start H-1 --alloy ADC12".format(PROGRAM),
            file=sys.stderr,
        )
        return EXIT_USAGE

    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help()
        return EXIT_OK

    try:
        handler(args, style)
    except CrucibleError as error:
        print("error: {}".format(error.message), file=sys.stderr)
        if error.hint:
            print("hint: {}".format(error.hint), file=sys.stderr)
        return error.exit_code
    except BrokenPipeError:
        with contextlib.suppress(OSError):
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, sys.stdout.fileno())
        return EXIT_OK
    except KeyboardInterrupt:
        print("error: interrupted", file=sys.stderr)
        return 130
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
