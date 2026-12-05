#!/usr/bin/env bash
# CrucibleBatch setup.
#
# CrucibleBatch is a single-file, standard-library-only program: there is no
# third-party runtime package to download and no build step. This script
# checks the interpreter, byte-compiles the tool, runs an import self-check,
# honours the (empty) runtime requirements file and installs the optional
# `cruciblebatch` console script so the command is on PATH. It is idempotent,
# uses no sudo, installs no system package, needs no network and EXITS — it
# never starts anything long-running.
#
#   bash install.sh

set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"

if ! command -v "$PY" >/dev/null 2>&1; then
    echo "error: $PY not found on PATH (CrucibleBatch needs Python 3.8+)" >&2
    exit 1
fi

"$PY" - <<'PYCHECK'
import sys
if sys.version_info < (3, 8):
    sys.exit("error: CrucibleBatch needs Python 3.8 or newer, found %s" % sys.version.split()[0])
print("python %s OK" % sys.version.split()[0])
PYCHECK

"$PY" -m compileall -q cruciblebatch.py
"$PY" -c 'import cruciblebatch; print("import self-check OK: %s %s" % (cruciblebatch.PROGRAM, cruciblebatch.__version__))'
"$PY" cruciblebatch.py --version

# Runtime requirements are deliberately empty (standard library only); running
# this keeps the manifest honest and costs nothing.
if "$PY" -m pip --version >/dev/null 2>&1; then
    "$PY" -m pip install --disable-pip-version-check --quiet -r requirements.txt >/dev/null 2>&1
fi

# Optional but wanted: the `cruciblebatch` console script on PATH. --no-build-
# isolation and --no-deps keep this fully offline (setuptools is already local
# and the project declares no dependencies). A failure here never breaks the
# install: the tool also runs as `python3 cruciblebatch.py ...` and as
# `python3 -m cruciblebatch ...`.
install_console_script() {
    "$PY" -m pip --version >/dev/null 2>&1 || return 2
    "$PY" -m pip install --disable-pip-version-check --no-build-isolation --no-deps --user -e . >/dev/null 2>&1 && return 0
    "$PY" -m pip install --disable-pip-version-check --no-build-isolation --no-deps -e . >/dev/null 2>&1 && return 0
    return 1
}

if install_console_script; then
    echo "console script installed: $(command -v cruciblebatch || echo 'cruciblebatch')"
else
    echo "note: the optional 'cruciblebatch' console script was not installed." >&2
    echo "      the tool still runs as: $PY cruciblebatch.py ..." >&2
    echo "      or as:                  $PY -m cruciblebatch ..." >&2
fi

echo
echo "No third-party dependencies to install (standard library only)."
echo "Next steps:"
echo "  sh demo.sh                                   # end-to-end demo (throwaway home)"
echo "  $PY cruciblebatch.py --help                  # command reference"
echo "  $PY -m unittest discover -s tests            # smoke suite (stdlib only)"
echo
echo "Setup complete - nothing is left running."
