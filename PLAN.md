# PLAN.md — UV Sensor

Sprint plan for standing up the UV Sensor project, following patterns established in the sibling
`../tempest_weather` (API/LCD/state-store shape) and the `pi-autoupdate` skill (CI/CD auto-deploy).
No Docker — systemd-only deployment.

## Sprint 0 — Repo & Project Scaffolding
Pipfile, .gitignore, .env(.example), conftest.py, main.py, README.md, PLAN.md, STATUS.md, docs/,
tests/, .claude/. Port: `8768`. I2C: LTR390-UV fixed at `0x53`, LCD at `0x27`/`0x3f` — no conflict.
Git init, first commit, create GitHub repo (push requires confirmation).

## Sprint 1 — LTR390-UV Sensor Driver (`app/sensor.py`)
Raw I2C driver via `smbus2`. Register map (Lite-On LTR-390UV-01):

| Register | Addr | Purpose |
|---|---|---|
| `MAIN_CTRL` | `0x00` | enable + ALS/UVS mode select |
| `MEAS_RATE` | `0x04` | resolution + measurement interval |
| `GAIN` | `0x05` | ALS/UVS gain |
| `PART_ID` | `0x06` | device ID — verify presence at init |
| `MAIN_STATUS` | `0x07` | data-ready bit |
| `ALSDATA` | `0x0D`–`0x0F` | 3-byte ambient light |
| `UVSDATA` | `0x10`–`0x12` | 3-byte UV reading |

State-store pattern mirrors `tempest_weather/app/listener.py`: `_state` dict + lock, `_started`
Event, daemon poll thread, `start_sensor()`, `get_state()`, `subscribe`/`unsubscribe`.
Tests: pure-function conversion math + no-hardware no-op, no real I2C required.

## Sprint 2 — FastAPI Service (`app/api.py`)
`lifespan` starts sensor poller, guarded `start_display()`. Endpoints: `/health`, `/uv/latest`,
`/uv/stream` (SSE). Tests via `TestClient` with monkeypatched sensor state.

## Sprint 3 — LCD Display (`app/display.py`)
Port `tempest_weather/app/display.py` structure (guarded RPLCD import, same env vars). New
`format_lines()` for UV index / lux / health. Tests mirror sibling's pure-function suite.

## Sprint 4 — Hardware Setup Docs (`README-PI.md`)
Pi OS flash/SSH/prerequisites/clone/systemd install. Wiring for both I2C devices on bus 1,
`i2cdetect` verification (`0x53` + `0x27`/`0x3f`), permissions, troubleshooting.

## Sprint 5 — CI/CD Auto-Deploy
`pi-autoupdate` skill Create path: `scripts/cicd_update.py`, `run_cicd.sh`, `run_cicd_boot.sh`,
`deploy/uv-sensor.service`. `.env`: `CICD_DEPLOY_MODE=systemd`, `CICD_SERVICE_NAME=uv-sensor`,
`CICD_GIT_BRANCH=main`, `CICD_INTERVAL_MINUTES=15`. Manual Pi-side steps: sudoers entry, cron
lines, `systemctl enable --now`.

## Sprint 6 — End-to-End Pi Bring-Up & Verification
Hardware-in-the-loop pass: flash Pi, wire both devices, confirm `i2cdetect`, systemd service
running, `/health` + `/uv/latest` return real data, LCD shows live readings, CI/CD picks up a test
commit.
