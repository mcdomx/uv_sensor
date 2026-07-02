# STATUS.md — UV Sensor

Last updated: 2026-07-02

## Current Sprint
Sprint 6 — End-to-End Pi Bring-Up (in progress on physical hardware)

## Sprint 6 Progress / Issues Hit So Far
- SSH "Connection refused" on first boot — just needed to wait for the Pi Zero to finish first-boot
  setup (slow single-core CPU); resolved.
- I2C wiring question: sharing pins 3/5 (SDA/SCL) between the sensor and LCD is correct/required
  (I2C is a shared bus — addresses distinguish devices, not pins); clarified in `README-PI.md`.
  Also clarified the sensor's unused `INT` pin is safe to leave disconnected.
- `uv-sensor.service` crash-looping with `ModuleNotFoundError: No module named 'uvicorn'` — the
  systemd unit's hardcoded `.venv/bin/python` didn't have deps installed; root cause was
  `PIPENV_VENV_IN_PROJECT=1` not being set for the `pipenv install --deploy` that created it.
- `pipenv install --deploy` then appeared to hang at "Installing dependencies from Pipfile.lock" —
  confirmed via `top` it was actively burning CPU, not truly stuck: pydantic v2's `pydantic-core`
  (Rust) has no prebuilt wheel for this Pi's architecture, forcing an extremely slow source build.
  User couldn't resize swap to help it along, so **fixed at the source**: pinned `pydantic = "<2"`
  in `Pipfile` (pure-Python, no Rust build). Verified locally on macOS: `pipenv lock` resolves
  cleanly with `pydantic-core` no longer present at all, `pydantic==1.10.26` locked instead, all 14
  tests pass, server boots and responds correctly on `/health` and `/uv/latest`.
  **Next step for the user**: re-run `pipenv install --deploy` on the Pi after pulling this fix —
  should now install in seconds instead of hanging.

## Done
- Sprint 0: Pipfile, .gitignore, .env/.env.example, conftest.py, main.py stub, README/PLAN/STATUS.md,
  git init + commits. Pushed to https://github.com/mcdomx/uv_sensor (public, matching
  tempest_weather/awning_protector).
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
- Local pipenv (2025.0.4) has a bug with tempest_weather-style `markers = "..."` Pipfile syntax;
  worked around with pipenv's `sys_platform = "== 'linux'"` shorthand (see CLAUDE.md Stack section).
- Python 3.9 (pinned in `Pipfile`) vs. likely Pi OS Bookworm default of 3.11 — needs reconciling on
  the actual Pi during Sprint 6 (see README-PI.md step 3).
