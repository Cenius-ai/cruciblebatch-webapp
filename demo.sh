#!/usr/bin/env bash
# CrucibleBatch - non-interactive end-to-end demo of all four commands.
#
# Runs against a THROWAWAY home directory, so your real
# ~/.cruciblebatch.json is never touched. Exits 0 when the demo completes.
#
#   sh demo.sh

set -uo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
DEMO_HOME="$(mktemp -d "${TMPDIR:-/tmp}/cruciblebatch-demo.XXXXXX")"
cleanup() { rm -rf "$DEMO_HOME"; }
trap cleanup EXIT

export HOME="$DEMO_HOME"

rule() { printf '\n%s\n' "==================================================================="; }

step() { printf '\n$ %s\n' "$*"; }

run() {
    step "cruciblebatch $*"
    "$PY" cruciblebatch.py "$@"
    printf '[exit %s]\n' "$?"
}

printf 'CrucibleBatch %s - foundry melt charge and pour checklist demo\n' \
    "$("$PY" cruciblebatch.py --version | awk '{print $2}')"
printf 'working home: %s (temporary, removed on exit)\n' "$DEMO_HOME"

rule
printf '1. help and the built-in alloy table\n'
run --help

rule
printf '2. the log starts empty and tells you the exact first command\n'
run log list

rule
printf '3. three melt charges, one per alloy\n'
run charge --alloy ADC12 --target 100
run charge --alloy A356 --target 84
run charge --alloy ZAMAK3 --target 250

rule
printf '4. the scrap-to-ingot ratio log with the running average\n'
run log list

rule
printf '5. a per-heat pour checklist for heat H-1 (ADC12)\n'
run pour start H-1 --alloy ADC12

rule
printf '6. recording gates: on temperature, below minimum, then back on temperature\n'
run pour record H-1 --gate tap --measured 706
run pour record H-1 --gate ladle --measured 688
run pour record H-1 --gate mold --measured 672

rule
printf '7. validation: nothing is written on a rejected command\n'
run charge --alloy UNKNOWN --target 100
run charge --alloy ADC12 --target -5
run pour start H-1 --alloy ADC12
run pour record H-1 --gate sprue --measured 700

rule
printf '8. the persisted state document\n'
step "cat \$HOME/.cruciblebatch.json"
cat "$DEMO_HOME/.cruciblebatch.json"

rule
printf 'demo complete - %s\n' "$DEMO_HOME"
