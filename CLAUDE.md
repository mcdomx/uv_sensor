# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> **Status: in progress.** See `STATUS.md`/`PLAN.md` for current sprint. Sprints 0–5 (scaffolding,
> sensor driver, API, LCD display, hardware docs, CI/CD) are done and pushed to
> https://github.com/mcdomx/uv_sensor. Sprint 6 (physical Pi bring-up) is in progress.

## Purpose
Local HTTP API service, running on a Raspberry Pi Zero, that reads UV index/ambient-light data from
a Waveshare LTR390-UV sensor over I2C and shows the current reading on an attached Hosyond I2C 1602
LCD display.

## Stack
- Python 3.13 (matches the actual Pi's system Python — see `Pipfile`'s `[requires]`; not a hard
  code dependency, just pinned to whatever's on the deploy target, same as `tempest_weather`),
  FastAPI, uvicorn
- Dependency management: `pipenv`
- I2C: `smbus2` (sensor) + `RPLCD` (LCD), both Linux-only. **Note**: the `Pipfile` uses pipenv's
  `sys_platform = "== 'linux'"` shorthand key rather than tempest_weather's `markers = "sys_platform
  == 'linux'"` inline-table form — the `markers` key crashes dependency resolution on the locally
  installed pipenv (2025.0.4, `Invalid requirement: 'RPLCD*'`); the shorthand produces an identical
  lockfile marker and avoids the bug.
- **No Docker** — systemd-only deployment (Pi Zero is resource-constrained; the sibling projects'
  Docker paths aren't actually used in production either).
- **`pydantic` pinned to `<2`** in `Pipfile` — pydantic v2's `pydantic-core` is a Rust extension
  with no prebuilt wheel for the Pi Zero's architecture, forcing a source build that can hang for
  30–60+ minutes (or worse, thrash swap) on a Pi Zero's single weak core and 512MB RAM. Pydantic v1
  is pure Python and installs instantly; FastAPI supports both.
- **`uvicorn` installed plain, without the `[standard]` extra** — that extra pulls in `watchfiles`
  (Rust, same class of problem as `pydantic-core`) plus `uvloop`/`httptools` (C extensions) and
  `websockets`, none of which this project needs (no `--reload` in production, no uvloop-level
  performance needed for a single Pi Zero's local API, no websockets — SSE is plain HTTP streaming).
  Plain `uvicorn` uses its pure-Python asyncio loop + `h11`, avoiding compiled deps entirely.

## Architecture

```
app/
  sensor.py     # LTR390-UV I2C driver: reads UV index / ambient light, in-memory state, polling loop [done]
  api.py        # FastAPI app, lifespan (starts sensor poller + display), REST endpoints [done]
  display.py    # optional I2C 1602 LCD status display (no-op if absent) — port from tempest_weather [done]
main.py         # uvicorn entry point, port 8768
deploy/
  uv-sensor.service        # systemd unit for production Pi deployment [done]
scripts/
  cicd_update.py           # CI/CD polling script (stdlib only) [done]
  run_cicd.sh              # executable wrapper; sets ENVIRONMENT=production [done]
  run_cicd_boot.sh         # @reboot wrapper; bypasses CICD_INTERVAL_MINUTES [done]
tests/          # pytest test suite
conftest.py     # adds project root to sys.path for test imports
README-PI.md    # Raspberry Pi hardware + OS setup instructions [done]
```

**Sensor pattern** (`app/sensor.py`, done): raw I2C register driver over `smbus2` for the Lite-On
LTR-390UV-01 chip, plus a state store mirroring `tempest_weather/app/listener.py`'s
lock-guarded-dict + `threading.Event` + daemon-thread + `get_state()`/`subscribe()`/`unsubscribe()`
shape. Hardware access is fully guarded (missing `smbus2`, absent sensor, or a failed I2C read all
log-and-return rather than raising), matching `app/display.py`'s contract in the sibling project.

Register map (I2C address `0x53`):

| Register | Addr | Purpose |
|---|---|---|
| `MAIN_CTRL` | `0x00` | enable + ALS/UVS mode select |
| `MEAS_RATE` | `0x04` | resolution (bits 6:4) + measurement interval (bits 2:0) |
| `GAIN` | `0x05` | ALS/UVS gain |
| `PART_ID` | `0x06` | device ID — read once at init to confirm the sensor is present |
| `MAIN_STATUS` | `0x07` | data-ready bit (bit 3) — polled after each mode switch |
| `ALSDATA` | `0x0D`–`0x0F` | 3-byte little-endian ambient light reading |
| `UVSDATA` | `0x10`–`0x12` | 3-byte little-endian UV reading |

**ALS and UVS share one ADC and cannot be measured simultaneously** — `MAIN_CTRL`'s mode bit
selects which channel is actively converting; reading the other channel's data register while a
mode is active returns stale/unrefreshed data (confirmed against Adafruit's reference driver, which
switches mode and polls `MAIN_STATUS`'s data-ready bit before every read). `_read_reading()`
therefore alternates: switch to UVS mode → wait for data-ready → read `UVSDATA`, then switch to ALS
mode → wait for data-ready → read `ALSDATA`, every poll cycle (`_read_channel()` in
`app/sensor.py`). An earlier version wrote `MAIN_CTRL` once at init and read both registers per
cycle without switching — that left ALS permanently unmeasured (near-zero illuminance regardless of
actual light) since the chip never left UVS mode.

The driver hardcodes Gain=18x / Resolution=20-bit(400ms) at init (`MEAS_RATE_20BIT_500MS`,
`GAIN_18X` in `app/sensor.py`) and uses Lite-On's reference sensitivity constants for that exact
config (`UV_SENSITIVITY = 2300.0` counts/UVI; lux via `0.6 * raw_als / (18 * 4)`) rather than a
runtime-configurable gain/resolution with scaling math. Note: indoors, a near-zero UV index is
*expected* and correct — typical indoor lighting (LED/fluorescent) emits negligible UV; this isn't
a scaling bug. Direct sunlight is needed to see a meaningful UV index.

**Display pattern** (`app/display.py`, done): ported from `tempest_weather/app/display.py` — same
Hosyond PCF8574 LCD, same guarded-import (`RPLCD` optional), same "never raise into the caller"
contract, same `LCD_ENABLED`/`LCD_I2C_ADDRESS`/`LCD_I2C_PORT`/`LCD_UPDATE_SECONDS` env vars.
`format_lines()` shows UV index + status (`OK`/`STALE`/`NO DATA`, based on reading age vs.
`_STALE_AFTER_S`) on line 1, ambient light + last-reading time on line 2.

**API pattern** (`app/api.py`, done): FastAPI `lifespan` starts `sensor.start_sensor()` then attempts
`start_display()` inside a try/except so a missing/failed LCD never blocks the API from serving —
same as `tempest_weather/app/api.py`'s `lifespan`. Endpoints: `/health`, `/uv/latest`, `/uv/stream`
(SSE, via `app/sensor.py`'s `subscribe`/`unsubscribe`). Verified live on macOS (server boots,
`/health` and `/uv/latest` respond correctly with no hardware attached).

## Hardware
- Raspberry Pi Zero (I2C bus enabled via `raspi-config`)
- Waveshare LTR390-UV sensor (I2C address `0x53`, UV index + ambient light)
- Hosyond I2C 1602 LCD (PCF8574 backpack, address `0x27` or `0x3f`) — same part as
  `tempest_weather`'s display; see `tempest_weather/README-LCD.md` and
  `README-LCD-RPI-Connections.png` for wiring reference. No address conflict with the sensor —
  both can share I2C bus 1.
- `README-PI.md` (done) covers: SD flash, SSH, prerequisites (with a flagged Python 3.9 vs. Pi OS
  Bookworm's 3.11 mismatch risk — resolve before Sprint 6), wiring both devices onto I2C bus 1,
  confirming both are visible via `i2cdetect -y 1` (`53` + `27`/`3f`), permissions, systemd install,
  and CI/CD setup (commands written ahead of Sprint 5's actual scripts, matching the sibling
  projects' documented mechanics exactly)

## Running

### Native (macOS dev or Raspberry Pi)
```bash
pipenv install
pipenv run python main.py
```
Serves on port `8768` (siblings use 8765–8767). On macOS, `smbus2`/`RPLCD` are absent (Linux-only
markers) so the sensor/display both log "not installed" and the API still serves.

## Testing
```bash
pipenv run pytest tests/
```
All current tests (`tests/test_sensor.py`) are pure-function / no-hardware, following
`tempest_weather/tests/test_display.py`'s convention.

See `README-PI.md` for the full Pi hardware bring-up (flash, wiring, `i2cdetect` verification,
systemd install, CI/CD setup, troubleshooting).

## CI/CD (Raspberry Pi production only)

Generated via the `pi-autoupdate` skill's Create path: `scripts/cicd_update.py`, `run_cicd.sh`,
`run_cicd_boot.sh` are copied verbatim from the skill's templates (config-driven via `.env` —
`CICD_DEPLOY_MODE=systemd`, `CICD_SERVICE_NAME`, `CICD_GIT_BRANCH`, `CICD_INTERVAL_MINUTES` — no
kiosk-reload logic, this project has no browser component). `deploy/uv-sensor.service` is filled in
from the skill's systemd template. Sanity-checked locally: running the script outside
`ENVIRONMENT=production` logs and exits 0 without touching git or systemd.

**Sudoers prerequisite** (once implemented) — required in `/etc/sudoers.d/uv-sensor`:
```
mcdomx ALL=(ALL) NOPASSWD: /usr/bin/systemctl restart uv-sensor
```

**Cron entries (Pi, as `mcdomx`)**:
```
* * * * * ENVIRONMENT=production /usr/bin/python3 /home/mcdomx/uv_sensor/scripts/cicd_update.py
@reboot /home/mcdomx/uv_sensor/scripts/run_cicd_boot.sh
```

## Environment Variables (`.env`)
```
UV_SENSOR_PORT           # host port for the FastAPI service (default: 8768)
UV_SENSOR_I2C_PORT       # I2C bus number for the LTR390-UV (default: 1)
UV_SENSOR_POLL_SECONDS   # sensor polling interval in seconds (default: 2)
LCD_ENABLED              # I2C LCD: auto (default) | true | false
LCD_I2C_ADDRESS          # LCD I2C address (default: 0x27; some modules use 0x3f)
LCD_I2C_PORT             # I2C bus number (default: 1)
LCD_UPDATE_SECONDS       # LCD refresh interval in seconds (default: 5)
CICD_DEPLOY_MODE         # deploy mode for scripts/cicd_update.py (systemd)
CICD_GIT_BRANCH          # deploy branch (default: main)
CICD_INTERVAL_MINUTES    # polling interval for CI/CD script in minutes (default: 15)
CICD_SERVICE_NAME        # systemd service name (uv-sensor)
```
