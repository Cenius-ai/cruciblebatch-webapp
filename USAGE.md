# Using cruciblebatch

## Overview

Foundry melt charge calculator by alloy, scrap-to-ingot ratio log and pour temperature checklist

## Quickstart

```bash
cruciblebatch --help
# or, if installed from source without symlink:
python -m cruciblebatch --help
```

## Commands

This CLI exposes **6** subcommands. Each was extracted from the source.

| Command | Source file |
|---------|-------------|
| `cruciblebatch charge` | `cruciblebatch.py` |
| `cruciblebatch list` | `cruciblebatch.py` |
| `cruciblebatch log` | `cruciblebatch.py` |
| `cruciblebatch pour` | `cruciblebatch.py` |
| `cruciblebatch record` | `cruciblebatch.py` |
| `cruciblebatch start` | `cruciblebatch.py` |

### Per-command help

```bash
cruciblebatch --help                # top-level help
cruciblebatch charge --help    # help for `charge`
```

## Worked example

1. Verify the CLI is on your PATH: `which cruciblebatch` (or run via `cargo run --`/`python -m`).
2. Show all subcommands: `cruciblebatch --help`.
3. Try the first detected subcommand:

```bash
cruciblebatch charge --help
```

## Reference

### Entry points

| Kind | Name | Source |
|------|------|--------|
| Console script | `cruciblebatch` | `cruciblebatch:main` (pyproject.toml) |

### Surface index (auto-extracted)

| Kind | Title | Source file |
|------|-------|-------------|
| command | `charge` | `cruciblebatch.py` |
| command | `list` | `cruciblebatch.py` |
| command | `log` | `cruciblebatch.py` |
| command | `pour` | `cruciblebatch.py` |
| command | `record` | `cruciblebatch.py` |
| command | `start` | `cruciblebatch.py` |

## Next steps

- Read [INSTALL.md](./INSTALL.md) if anything in the Quickstart didn't work.
- Inspect `.env.example` for the full list of environment variables this project understands.
- See [README.md](./README.md) for the architecture diagram + feature list.
