# CrucibleBatch — complete Full-stack app command-line tool example app

If you want a self-hosted command-line tool without the vendor lock-in, **CrucibleBatch** is ready to run. Built with Full-stack app and Apache-2.0-licensed, CrucibleBatch ships complete — one clone, one install command. A single-file, standard-library Python CLI that helps a foundry operator pick an alloy, calculate the scrap-to-virgin melt charge needed for a target ingot weight, append that charge to an append-only scrap-to-ingot r…. [Open CrucibleBatch on cenius.ai](https://cenius.ai/marketplace/p/cruciblebatch?ref=gh&utm_campaign=cruciblebatch-webapp) to customise it without touching a line of CrucibleBatch code.


[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE) ![Stack](https://img.shields.io/badge/Stack-Full--stack%20app-3b82f6) [![Built with cenius.ai](https://img.shields.io/badge/Built%20with-cenius.ai-8b5cf6)](https://cenius.ai)

[![Open in cenius.ai](https://img.shields.io/badge/▶%20Open%20%26%20edit%20in-cenius.ai-8b5cf6?style=for-the-badge)](https://cenius.ai/marketplace/p/cruciblebatch?ref=gh&utm_campaign=cruciblebatch-webapp)

> **▶ [Open & edit in cenius.ai](https://cenius.ai/marketplace/p/cruciblebatch?ref=gh&utm_campaign=cruciblebatch-webapp)** — one click to an editable workspace: describe changes in plain English, get an instant preview, one-click deploy and host. Modifications made on the platform come with full rebrand & relicense rights.

_Local clone? See [Quick start](#quick-start) below. cenius.ai is the zero-setup path._

## Demo

![CrucibleBatch demo — command-line tool built with Full-stack app](.github/media/hero.gif)

▶ **[Watch the full demo video](https://cenius.ai/marketplace/p/cruciblebatch?ref=gh&utm_campaign=cruciblebatch-webapp)** — the complete walkthrough, playing on the project's cenius.ai page · [MP4 file](.github/media/demo.mp4)

## Screenshots

<img src=".github/media/shot-1.png" width="32%" alt="CrucibleBatch command-line tool screenshot 1"/> <img src=".github/media/shot-2.png" width="32%" alt="CrucibleBatch command-line tool screenshot 2"/>

## Quick start

```bash
./install.sh   # installs dependencies + seeds demo data
```

See [`INSTALL.md`](INSTALL.md) for full setup and usage instructions.

## Usage guide

### Overview

Foundry melt charge calculator by alloy, scrap-to-ingot ratio log and pour temperature checklist

### Quickstart

```bash
cruciblebatch --help
## or, if installed from source without symlink:
python -m cruciblebatch --help
```

### Commands

This CLI exposes **6** subcommands. Each was extracted from the source.

| Command | Source file |
|---------|-------------|
| `cruciblebatch charge` | `cruciblebatch.py` |
| `cruciblebatch list` | `cruciblebatch.py` |
| `cruciblebatch log` | `cruciblebatch.py` |
| `cruciblebatch pour` | `cruciblebatch.py` |
| `cruciblebatch record` | `cruciblebatch.py` |
| `cruciblebatch start` | `cruciblebatch.py` |

#### Per-command help

```bash
cruciblebatch --help                # top-level help
cruciblebatch charge --help    # help for `charge`
```

### Worked example

1. Verify the CLI is on your PATH: `which cruciblebatch` (or run via `cargo run --`/`python -m`).
2. Show all subcommands: `cruciblebatch --help`.
3. Try the first detected subcommand:

```bash
cruciblebatch charge --help
```

### Reference

#### Entry points

| Kind | Name | Source |
|------|------|--------|
| Console script | `cruciblebatch` | `cruciblebatch:main` (pyproject.toml) |

#### Surface index (auto-extracted)

| Kind | Title | Source file |
|------|-------|-------------|
| command | `charge` | `cruciblebatch.py` |
| command | `list` | `cruciblebatch.py` |
| command | `log` | `cruciblebatch.py` |
| command | `pour` | `cruciblebatch.py` |
| command | `record` | `cruciblebatch.py` |
| command | `start` | `cruciblebatch.py` |

### Next steps

_Full guide: [`USAGE.md`](USAGE.md)_

## Features

- Melt charge calculator by alloy
- Scrap-to-ingot ratio log
- Pour temperature checklist per heat

## Architecture

Open the repo and you'll find a complete Full-stack app application (24 files). Top-level layout: `tests/`. Dependency management and data seeding are both handled by `./install.sh` — run it once, then start the server. See [`INSTALL.md`](INSTALL.md) for complete setup instructions.

## FAQ

### How do I run CrucibleBatch on my own server?

Everything you need ships in this repo: clone it, run `./install.sh` to install dependencies and seed demo data, then follow [`INSTALL.md`](INSTALL.md) to start it. No external services required.

### How do I make CrucibleBatch my own brand?

Rebranding is straightforward under the MIT license — change what you want in the source. Or [open it on cenius.ai](https://cenius.ai/marketplace/p/cruciblebatch?ref=gh&utm_campaign=cruciblebatch-webapp): the platform handles the changes and grants full rebrand rights on the result.

### Is CrucibleBatch free for commercial use?

It is. Apache-2.0 licensing means you can build a product on it, sell it, or use it inside a company with no fees. Details: [LICENSE](LICENSE).

### How is CrucibleBatch built technically?

CrucibleBatch is a Full-stack app application — and this repository holds the complete, runnable source, not a stripped-down sample. Highlights include pour temperature checklist per heat.

### Can non-developers customise CrucibleBatch?

Describe what you want changed on [cenius.ai](https://cenius.ai/marketplace/p/cruciblebatch?ref=gh&utm_campaign=cruciblebatch-webapp) — no code editing needed; the platform produces a fresh build you can download and deploy.

## License & rebranding

Released under the [Apache License 2.0](LICENSE) (© 2026 Cenius AI) — free for personal and commercial use. The Cenius name/logo are trademarks (see NOTICE).

**Need a customized version?** [Remix this app on cenius.ai](https://cenius.ai/marketplace/p/cruciblebatch?ref=gh&utm_campaign=cruciblebatch-webapp) — modifications made on the platform come with **full rebrand & relicense rights** over your derivative.

## Built with cenius.ai

This entire application — code, design, seeded demo data — was generated on **[cenius.ai](https://cenius.ai)** from a plain-English description.

- 🚀 [Build your own app on cenius.ai](https://cenius.ai)
- 🎛️ [Remix CrucibleBatch on the marketplace](https://cenius.ai/marketplace/p/cruciblebatch?ref=gh&utm_campaign=cruciblebatch-webapp) — open it in a workspace, prompt for changes, and ship your own version.

More open-source apps: [the Cenius-ai catalog](https://github.com/Cenius-ai) · [showcase index](https://github.com/Cenius-ai/showcase)
