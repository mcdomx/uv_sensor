# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> **Status: not yet implemented.** This directory is currently empty. This file documents the
> intended architecture, agreed with the user, so implementation follows the established sibling
> project patterns (`../tempest_weather`, `../awning_protector`) rather than inventing new ones.

## Purpose
Local HTTP API service, running on a Raspberry Pi Zero, that reads UV/ambient-light data from a
Waveshare LTR390-UV sensor over I2C and shows the current reading on an attached Hosyond I2C 1602
LCD display.

## Stack
- Python 3.9, FastAPI, uvicorn
- Dependency management: `pipenv`
- I2C: `smbus2` (sensor) + `RPLCD` (LCD), both Linux-only (`sys_platform == 'linux'` markers in
  `Pipfile` so `pipenv install` still works on macOS dev machines without the hardware libs)

## Planned Architecture

Modeled directly on `../tempest_weather` (FastAPI app + optional LCD display + CI/CD) since the
LCD hardware (Hosyond PCF8574-backpack 16x2) is identical to that project's — reuse
`app/display.py`'s guarded-hardware pattern rather than redesigning it.

```
app/
  sensor.py     # LTR390-UV I2C driver: reads UV index / ambient light, in-memory state, polling loop
  api.py        # FastAPI app, lifespan (starts sensor poller + display), REST endpoints
  display.py    # optional I2C 1602 LCD status display (no-op if absent) — port from tempest_weather
main.py         # uvicorn entry point
Dockerfile
docker-compose.yml
deploy/
  uv-sensor.service        # systemd unit for production Pi deployment
scripts/
  cicd_update.py           # CI/CD polling script (stdlib only)
  run_cicd.sh               # executable wrapper; sets ENVIRONMENT=production
tests/          # pytest test suite
conftest.py     # adds project root to sys.path for test imports
README-PI.md    # Raspberry Pi hardware + OS setup instructions (LTR390-UV wiring, LCD wiring, I2C enable)
```

**Sensor pattern (to build)**: `app/sensor.py` should own the I2C connection to the LTR390-UV over
`smbus2`, run a polling loop (thread or asyncio task) that updates an in-memory state dict, and
expose a `get_state()` accessor — mirroring `tempest_weather/app/listener.py`'s
state-store-plus-accessor shape rather than reading the sensor directly in request handlers.

**Display pattern (to reuse)**: Port `tempest_weather/app/display.py` as-is where possible — same
Hosyond PCF8574 LCD, same guarded-import (`RPLCD` optional), same "never raise into the caller"
contract. Replace the weather-specific `format_lines()` body with UV index / lux / sensor-health
fields; keep `LCD_ENABLED` / `LCD_I2C_ADDRESS` / `LCD_I2C_PORT` / `LCD_UPDATE_SECONDS` env vars.

**API pattern (to build)**: FastAPI `lifespan` starts the sensor poller then attempts
`start_display()` inside a try/except so a missing/failed LCD never blocks the API from serving —
same as `tempest_weather/app/api.py`'s `lifespan`.

## Hardware
- Raspberry Pi Zero (I2C bus enabled via `raspi-config`)
- Waveshare LTR390-UV sensor (I2C, UV index + ambient light)
- Hosyond I2C 1602 LCD (PCF8574 backpack) — same part as `tempest_weather`'s display; see
  `tempest_weather/README-LCD.md` and `README-LCD-RPI-Connections.png` for wiring reference
- `README-PI.md` (to write) should cover: enabling I2C, wiring both devices onto the same I2C bus
  (distinct addresses), confirming both are visible via `i2cdetect -y 1`, and Pi OS setup —
  following the structure of `tempest_weather/README-PI.md`

## Running (planned)

### Native (Raspberry Pi)
```bash
pipenv install
pipenv run python main.py
```

### Docker
```bash
docker compose build
docker compose up
```

## Testing
```bash
pipenv run pytest tests/
```

## CI/CD (Raspberry Pi production only)

Port `scripts/cicd_update.py` + `scripts/run_cicd.sh` directly from `../tempest_weather` (or
`../awning_protector`) — same stdlib-only polling script, same `ENVIRONMENT=production` gate, same
`.cicd_disabled` pause file, same `logs/.last_run` interval gate. Only the service name and repo
path change. See `../tempest_weather/CLAUDE.md#cicd-raspberry-pi-production-only` for the exact
mechanics (cron entry, sudoers prerequisite, deploy sequence) to replicate here. The `pi-autoupdate`
skill can also generate/refactor this scaffolding directly.

**Sudoers prerequisite** (once implemented) — required in `/etc/sudoers.d/uv-sensor`:
```
mcdomx ALL=(ALL) NOPASSWD: /usr/bin/systemctl restart uv-sensor
```

**Cron entry (Pi, as `mcdomx`)**:
```
* * * * * ENVIRONMENT=production /usr/bin/python3 /home/mcdomx/uv_sensor/scripts/cicd_update.py
```

## Environment Variables (planned, `.env`)
```
UV_SENSOR_PORT           # host port for docker-compose
LCD_ENABLED              # I2C LCD: auto (default) | true | false
LCD_I2C_ADDRESS          # LCD I2C address (default: 0x27; some modules use 0x3f)
LCD_I2C_PORT             # I2C bus number (default: 1)
LCD_UPDATE_SECONDS       # LCD refresh interval in seconds (default: 5)
CICD_INTERVAL_MINUTES    # polling interval for CI/CD script in minutes (default: 15)
```

## Open Questions / Decisions Needed
- Exact LTR390-UV I2C register map / read routine (Waveshare wiki vs. datasheet) — not yet
  researched in this repo.
- Whether the LTR390-UV shares the LCD's I2C bus/address space cleanly (need to confirm no address
  conflict once hardware is in hand).
- Service/container port number (siblings use 8765–8767; pick the next free one).
