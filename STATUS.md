# STATUS.md — UV Sensor

Last updated: 2026-07-02

## Current Sprint
Sprint 6 — End-to-End Pi Bring-Up (next up; requires physical hardware)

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
- Sprint 5: `scripts/cicd_update.py`/`run_cicd.sh`/`run_cicd_boot.sh` (via `pi-autoupdate` skill,
  verbatim templates), `deploy/uv-sensor.service`, `logs/.gitkeep` — sanity-checked locally
  (non-production run logs and exits 0 without side effects)
- All 14 tests passing (`pipenv run pytest tests/`), hardware-free

## Not Started
- Sprint 6: End-to-end Pi bring-up — requires physical Pi Zero + LTR390-UV + Hosyond LCD hardware,
  cannot be done in this environment

## Open Questions
- GitHub repo creation/push: asked user, no response yet — deferred, not blocking further local work.
- Local pipenv (2025.0.4) has a bug with tempest_weather-style `markers = "..."` Pipfile syntax;
  worked around with pipenv's `sys_platform = "== 'linux'"` shorthand (see CLAUDE.md Stack section).
- Python 3.9 (pinned in `Pipfile`) vs. likely Pi OS Bookworm default of 3.11 — needs reconciling on
  the actual Pi during Sprint 6 (see README-PI.md step 3).
