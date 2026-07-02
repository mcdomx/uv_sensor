# STATUS.md — UV Sensor

Last updated: 2026-07-02

## Current Sprint
Sprint 1 — LTR390-UV Sensor Driver (in progress, core driver done)

## Done
- Sprint 0: Pipfile, .gitignore, .env/.env.example, conftest.py, main.py stub, README/PLAN/STATUS.md,
  git init + commits (local only — GitHub repo creation/push deferred, awaiting user confirmation)
- Sprint 1: `app/sensor.py` (LTR390-UV register driver + state store), `tests/test_sensor.py`
  (6 tests, all passing, no hardware required)

## Not Started
- Sprint 2: FastAPI service
- Sprint 3: LCD display
- Sprint 4: Hardware setup docs
- Sprint 5: CI/CD auto-deploy
- Sprint 6: End-to-end Pi bring-up

## Open Questions
- GitHub repo creation/push: asked user, no response yet — deferred, not blocking further local work.
- Local pipenv (2025.0.4) has a bug with tempest_weather-style `markers = "..."` Pipfile syntax;
  worked around with pipenv's `sys_platform = "== 'linux'"` shorthand (see CLAUDE.md Stack section).
