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
- Pi's actual Python turned out to be 3.13, not Bookworm's usual 3.11. Rather than installing/
  removing Python versions on the Pi (risky on Debian, and would hit the same kind of slow
  source-build pain as pydantic-core), updated `Pipfile`'s `[requires] python_version` to `3.13` to
  match — same approach `tempest_weather` uses. Verified locally: `pipenv lock` resolves cleanly
  (declares `python_version: 3.13` in the lock metadata), `pipenv install` + all 14 tests pass on
  macOS. **Next step for the user**: `git pull`, then `PIPENV_VENV_IN_PROJECT=1 pipenv lock &&
  pipenv install --deploy` on the Pi (per README-PI.md step 6) to regenerate the lock using the
  Pi's real 3.13 interpreter.
- Install still failing/slow after both fixes above. User asked whether dropping pipenv for plain
  pip would help — no, that wouldn't fix a missing-wheel/source-build problem, since pip hits the
  same compile. Real suspect: `uvicorn[standard]` (the `extras = ["standard"]`) also pulls in
  `watchfiles` (Rust, same class of issue as pydantic-core) plus `uvloop`/`httptools` (C
  extensions) and `websockets` — none needed for this project (no `--reload`, no uvloop-level
  perf need on a single Pi Zero, SSE isn't websockets). Switched to plain `uvicorn = "*"`. Verified
  locally: lockfile no longer contains `watchfiles`/`uvloop`/`httptools`/`websockets` at all, all 14
  tests pass, server boots and serves `/health`/`/uv/latest` correctly.
  **Next step for the user**: `git pull`, `rm -rf .venv`, `PIPENV_VENV_IN_PROJECT=1 pipenv lock &&
  pipenv install --deploy` again. If still slow/failing after this, we're out of Rust/C-extension
  suspects in our own direct deps — next step would be getting the actual pip/pipenv error text.
- Install succeeded (confirmed via a shared error log showing `uvloop`'s C build getting OOM-killed
  mid-compile, from *before* the uvicorn[standard] fix landed — validated the diagnosis).
- Reported bug: UV index and illuminance readings both very low via the API. Root cause: **ALS and
  UVS share a single ADC and are mutually exclusive modes** on the LTR-390UV-01 (confirmed against
  Adafruit's CircuitPython driver) — the original driver set `MAIN_CTRL` to UVS mode once at init
  and then read both `UVSDATA`/`ALSDATA` every cycle without ever switching modes, so ALS was never
  actually measured (permanently near-zero illuminance) and UV reads may have been stale depending
  on timing. Fixed: `app/sensor.py`'s `_read_reading()` now alternates — switch to UVS, poll
  `MAIN_STATUS`'s data-ready bit, read `UVSDATA`; switch to ALS, poll data-ready, read `ALSDATA` —
  every poll cycle. Added `tests/test_sensor.py::test_read_reading_alternates_modes_per_channel`
  (fake bus asserts each register is only read while its matching mode is active) and
  `test_wait_for_data_ready_times_out`. All 16 tests pass; server still boots correctly.
  Also worth noting: a near-zero UV index *indoors* is expected/correct (indoor lighting emits
  negligible UV) — not a scaling bug on its own; direct sunlight is needed to see it respond.
  **Next step for the user**: `git pull` and restart the service; check `/uv/latest` again,
  ideally with the sensor near a bright light or in sunlight for a visible lux/UV response.

## Done
- Sprint 0: Pipfile, .gitignore, .env/.env.example, conftest.py, main.py stub, README/PLAN/STATUS.md,
  git init + commits. Pushed to https://github.com/mcdomx/uv_sensor (public, matching
  tempest_weather/awning_protector).
- Sprint 1: `app/sensor.py` (LTR390-UV register driver + state store), `tests/test_sensor.py`
  (later fixed in Sprint 6 to alternate ALS/UVS modes — see below)
- Sprint 2: `app/api.py` (`/health`, `/uv/latest`, `/uv/stream` SSE), `tests/test_api.py` — verified
  live on macOS (`pipenv run python main.py`, curl'd both endpoints)
- Sprint 3: `app/display.py` (ported from tempest_weather, UV/lux/status 16x2 layout),
  `tests/test_display.py` — built alongside Sprint 2 since `api.py`'s lifespan depends on it
- Sprint 4: `README-PI.md` (flash, prereqs, wiring for both I2C devices, systemd install, CI/CD
  setup steps, troubleshooting)
- Sprint 5: `scripts/cicd_update.py`/`run_cicd.sh`/`run_cicd_boot.sh` (via `pi-autoupdate` skill,
  verbatim templates), `deploy/uv-sensor.service`, `logs/.gitkeep` — sanity-checked locally
  (non-production run logs and exits 0 without side effects)
- All 16 tests passing (`pipenv run pytest tests/`), hardware-free

## Not Started
- Sprint 6: End-to-end Pi bring-up — requires physical Pi Zero + LTR390-UV + Hosyond LCD hardware,
  cannot be done in this environment

## Open Questions
- Local pipenv (2025.0.4) has a bug with tempest_weather-style `markers = "..."` Pipfile syntax;
  worked around with pipenv's `sys_platform = "== 'linux'"` shorthand (see CLAUDE.md Stack section).
