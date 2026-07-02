# STATUS.md — UV Sensor

Last updated: 2026-07-02

## Current Sprint
Sprint 5 — CI/CD Auto-Deploy (next up)

## Done
- Sprint 0: Pipfile, .gitignore, .env/.env.example, conftest.py, main.py stub, README/PLAN/STATUS.md,
  git init + commits (local only — GitHub repo creation/push deferred, awaiting user confirmation)
- Sprint 1: `app/sensor.py` (LTR390-UV register driver + state store), `tests/test_sensor.py`
- Sprint 2: `app/api.py` (`/health`, `/uv/latest`, `/uv/stream` SSE), `tests/test_api.py` — verified
  live on macOS (`pipenv run python main.py`, curl'd both endpoints)
- Sprint 3: `app/display.py` (ported from tempest_weather, UV/lux/status 16x2 layout),
  `tests/test_display.py` — built alongside Sprint 2 since `api.py`'s lifespan depends on it
- Sprint 4: `README-PI.md` (flash, prereqs, wiring for both I2C devices, systemd install, CI/CD
  setup steps, troubleshooting) — flags a Python 3.9 vs. Pi OS Bookworm 3.11 version risk to
  resolve during Sprint 6
- All 14 tests passing (`pipenv run pytest tests/`), hardware-free

## Not Started
- Sprint 5: CI/CD auto-deploy scripts (README-PI.md's CI/CD section is already written; this sprint
  just needs to make `scripts/cicd_update.py` etc. match it)
- Sprint 6: End-to-end Pi bring-up

## Open Questions
- GitHub repo creation/push: asked user, no response yet — deferred, not blocking further local work.
- Local pipenv (2025.0.4) has a bug with tempest_weather-style `markers = "..."` Pipfile syntax;
  worked around with pipenv's `sys_platform = "== 'linux'"` shorthand (see CLAUDE.md Stack section).
