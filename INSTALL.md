# Install

Step-by-step setup guide for this project. Every prerequisite, command, and environment variable referenced here is derived from files actually present in this repo (manifests like `package.json` / `pyproject.toml` / `build.gradle.kts` / `pom.xml` / `pubspec.yaml` / `Cargo.toml` / `go.mod` / `composer.json` and the source itself).

## 1. Prerequisites

- Python 3.8 or later (declared as `>=3.8`)
- **Git** (to clone the repo)

## 2. Get the code

```bash
git clone <repo-url> && cd <project>
```

The repo's top-level project is named **cruciblebatch**.

## 3. Install dependencies

This project uses **pip** as the package manager — dependency files: `pyproject.toml`.

Run:

```bash
python -m venv .venv && . .venv/bin/activate && pip install -e .
```

## 4. Configure environment variables

The source code references **4** environment variables. Copy the bundled `.env.example` to `.env` and fill in the real values:

```bash
cp .env.example .env
$EDITOR .env  # fill in real values
```

**Variable reference**:

| Variable | Required? | Provider | Where to obtain |
|----------|-----------|----------|-----------------|
| `DEMO_HOME` | no | (application) | (see source) |
| `NO_COLOR` | no | (application) | (see source) |
| `PY` | no | (application) | (see source) |
| `PYTHON` | no | (application) | (see source) |

Secrets should NEVER be committed. `.env` is in your `.gitignore` by default; verify with `git check-ignore .env`.

## 5. Run in development

_No run command could be derived from this project's manifests. Check the project's build files / scripts for the entry point._

## 6. Run tests

```bash
pytest
```

## 7. Common pitfalls + troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| `pip install ...` fails with build errors | Missing system headers (e.g. libpq-dev for psycopg2, libssl-dev) | `apt-get install build-essential libpq-dev libssl-dev` (Debian) or `xcode-select --install` (macOS), then retry the install. |
| `ModuleNotFoundError` after install | Virtualenv not activated for this shell | Re-activate with `. .venv/bin/activate` (or use a tool like direnv to auto-activate on `cd`). |
| Dev server fails: `Address already in use` | Another process holding the port | `lsof -i :<port>` to find the PID, then `kill <pid>`. Or set `PORT=<free_port>` before the dev command. |
| App boots but crashes immediately with `KeyError` / `undefined env var` | Required variable missing from `.env` | Cross-check the variable name against `.env.example` — every variable without a `Default` line is required. |
