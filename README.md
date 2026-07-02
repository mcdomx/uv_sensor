# UV Sensor

Local FastAPI service for a Raspberry Pi Zero that reads UV index and ambient light from a
Waveshare LTR390-UV I2C sensor and displays the current reading on an attached Hosyond I2C 1602
LCD.

## Status

Early development — see [STATUS.md](STATUS.md) and [PLAN.md](PLAN.md) for current sprint progress.

## Stack

- Python 3.9, FastAPI, uvicorn
- Dependency management: `pipenv`
- I2C: `smbus2` (sensor) + `RPLCD` (LCD), both Linux-only

## Running (dev)

```bash
pipenv install
pipenv run python main.py
```

Serves on `http://localhost:8768`.

## Testing

```bash
pipenv run pytest tests/
```

## Hardware & Deployment

See [CLAUDE.md](CLAUDE.md) for architecture details and [README-PI.md](README-PI.md) (once
written) for Raspberry Pi hardware setup and CI/CD auto-deploy instructions.
