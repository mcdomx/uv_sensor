# Raspberry Pi Setup — UV Sensor

## 1. Flash the SD Card

### Install Raspberry Pi Imager

Download from **raspberrypi.com/software** (Mac, Windows, Linux).

### Flash

1. Insert your SD card (16GB+ recommended, Class 10 / A1 or faster)
2. Open Raspberry Pi Imager
3. **Choose Device** → Raspberry Pi Zero (or Zero 2 W)
4. **Choose OS** → Raspberry Pi OS Lite (32-bit for the original Pi Zero; 64-bit is fine on Zero 2 W)
5. **Choose Storage** → your SD card
6. Click **Next**, then **Edit Settings** when prompted

### Customize before flashing

**General tab:**
- Hostname: `uv-sensor-pi` (or your preference)
- Username: `mcdomx` (must match `deploy/uv-sensor.service`)
- Password: set a strong password
- WiFi SSID and password

**Services tab:**
- Enable SSH → Use password authentication

Click **Save** → **Yes** → **Yes** to flash.

---

## 2. First Boot

Insert the SD card, power on the Pi, wait ~60 seconds, then SSH in:

```bash
ssh mcdomx@uv-sensor-pi.local
```

If `.local` doesn't resolve, find the Pi's IP from your router and use that instead.

---

## 3. System Prerequisites

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install python3-pip git i2c-tools -y

pip3 install --user pipenv --break-system-packages
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
source ~/.bashrc
```

Check the system Python version:

```bash
python3 --version
```

> **Note:** `Pipfile` pins `python_version = "3.9"`. Recent Raspberry Pi OS releases (Bookworm)
> ship Python 3.11, not 3.9 — if `python3 --version` doesn't match, either install a Python 3.9
> alongside it (e.g. via `pyenv`) or update `[requires] python_version` in `Pipfile` to match what's
> actually on the Pi (this is what the sibling projects do — `tempest_weather`'s `Pipfile` pins
> `3.13` to match its dev/deploy machines rather than forcing 3.9). Confirm this before Sprint 6.

---

## 4. Clone the Repo

```bash
cd ~
git clone https://github.com/<your-repo>/uv_sensor.git
cd uv_sensor
```

---

## 5. Configure Environment

```bash
cp .env.example .env
nano .env
```

Defaults work for a standard LTR390-UV + Hosyond LCD setup; see `CLAUDE.md` for the full list of
supported env vars.

---

## 6. Install Dependencies

```bash
PIPENV_VENV_IN_PROJECT=1 pipenv lock && pipenv install --deploy
```

`pipenv lock` regenerates `Pipfile.lock` for the Pi's Python version. `--deploy` then enforces
those exact versions. This also pulls in `smbus2` and `RPLCD` (Linux-only in `Pipfile`, skipped on
macOS dev machines).

---

## 7. Wire Up the Hardware

Both devices share I2C bus 1 on the Pi's 40-pin header — no address conflict (LTR390-UV is fixed at
`0x53`; the LCD is `0x27` or `0x3f`).

### LTR390-UV sensor

| Sensor pin | Pi pin       | Pi signal    |
|------------|--------------|--------------|
| VCC        | Pin 1 (3.3V) | 3.3V         |
| GND        | Pin 9        | GND          |
| SDA        | Pin 3        | GPIO2 / SDA1 |
| SCL        | Pin 5        | GPIO3 / SCL1 |

> Check your specific Waveshare module's silkscreen/manual for the VCC voltage — most LTR390-UV
> breakouts are 3.3V-only; do not feed 5V into VCC unless the module explicitly supports it.
>
> Some breakouts expose a 5th `INT` pin (hardware interrupt on a threshold crossing). `app/sensor.py`
> polls on a fixed interval and never enables the chip's interrupt registers, so `INT` is unused —
> leave it unconnected.

### Hosyond I2C 1602 LCD (PCF8574 backpack)

| LCD pin | Pi pin       | Pi signal    |
|---------|--------------|--------------|
| VCC     | Pin 2 (or 4) | 5V           |
| GND     | Pin 6        | GND          |
| SDA     | Pin 3        | GPIO2 / SDA1 |
| SCL     | Pin 5        | GPIO3 / SCL1 |

> The 1602 needs **5V** on VCC for a usable backlight/contrast. SDA/SCL are 3.3V logic from the Pi;
> the PCF8574 backpack tolerates this fine. Both devices' SDA/SCL lines land on the same two GPIO
> pins (3 and 5) — this is normal for I2C, which is a shared *bus*: every device wires to the same
> SDA/SCL lines, and it's the I2C **address** (`0x53` for the sensor, `0x27`/`0x3f` for the LCD)
> that lets the Pi tell them apart, not the pins. Do not move either device to different GPIO pins.
>
> **Physically**, the Pi's 40-pin header only has one hole per pin, so you can't plug two separate
> jumper wires into pin 3 (or pin 5) directly. To join both devices' SDA wires (and both SCL wires)
> onto the Pi's single pin 3 / pin 5, either:
> - run one jumper from Pi pin 3 (and one from pin 5) to a breadboard rail, then branch both
>   devices off that rail (easiest, no soldering, easiest to redo), or
> - check whether your specific LTR390-UV/LCD breakout exposes a second pass-through SDA/SCL pin
>   pair for daisy-chaining (check the silkscreen/manual — some Waveshare boards have this), or
> - solder both devices' SDA wires together (and both SCL wires together) into a single wire back
>   to the Pi, or use a small screw-terminal/I2C junction block to combine them.

### Enable I2C

```bash
sudo raspi-config        # Interface Options -> I2C -> Enable
sudo reboot
```

(Equivalent: ensure `dtparam=i2c_arm=on` in `/boot/firmware/config.txt`.)

### Verify both devices are visible

```bash
i2cdetect -y 1
```

You should see **two** addresses: `53` (the LTR390-UV, fixed) and `27` or `3f` (the LCD). If the
LCD shows `3f` instead of `27`, set `LCD_I2C_ADDRESS=0x3f` in `.env`. If `53` is missing, re-check
the sensor's wiring before proceeding — `app/sensor.py` reads `PART_ID` at startup and refuses to
start polling if the chip doesn't respond there.

### Permissions

The systemd service runs as `mcdomx`, which must be in the `i2c` group to open `/dev/i2c-1`:

```bash
sudo usermod -aG i2c mcdomx
```

(Takes effect on next login / service restart.)

---

## 8. Install and Start the systemd Service

```bash
sudo cp deploy/uv-sensor.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable uv-sensor
sudo systemctl start uv-sensor

sudo systemctl status uv-sensor
```

Logs via:

```bash
journalctl -u uv-sensor -f
```

---

## 9. Set Up CI/CD (Auto-Deploy on New Commits)

The CI/CD script calls `sudo systemctl restart uv-sensor` non-interactively, so the `mcdomx` user
needs passwordless sudo permission for that one command.

```bash
sudo visudo -f /etc/sudoers.d/uv-sensor
```

Add this line:

```
mcdomx ALL=(ALL) NOPASSWD: /usr/bin/systemctl restart uv-sensor
```

Then install the cron jobs:

```bash
(crontab -l 2>/dev/null; echo "* * * * * ENVIRONMENT=production /usr/bin/python3 /home/mcdomx/uv_sensor/scripts/cicd_update.py") | crontab -
(crontab -l 2>/dev/null; echo "@reboot /home/mcdomx/uv_sensor/scripts/run_cicd_boot.sh") | crontab -
```

The first line fires every minute but gates on `CICD_INTERVAL_MINUTES` (default: 15). The
`@reboot` line runs once after a reboot, bypassing the interval throttle so any commits that landed
while the Pi was off deploy immediately (it still only deploys if `origin/main` is ahead of
`HEAD`). Logs go to `logs/cicd.log`.

**Pause / resume without editing cron:**

```bash
touch .cicd_disabled   # pause
rm .cicd_disabled      # resume
```

**Manual trigger:**

```bash
./scripts/run_cicd.sh
```

---

## 10. Verify

```bash
curl http://localhost:8768/health
curl http://localhost:8768/uv/latest
```

`/uv/latest` populates after the sensor's first poll cycle (a couple of seconds after service
start). The LCD should show a live UV index and ambient light reading within
`LCD_UPDATE_SECONDS`.

---

## Troubleshooting

**`i2cdetect` shows nothing at `53`** — re-check the LTR390-UV's wiring (SDA/SCL not swapped,
correct VCC voltage), confirm I2C is enabled and the Pi was rebooted.

**`/uv/latest` returns 503 forever** — check `journalctl -u uv-sensor -f` for a
"LTR390-UV not detected" log line; this means `PART_ID` read failed at startup (wiring/address
issue) or `smbus2` didn't install (`pipenv install --deploy` step).

**LCD blank / dim with a lit backlight** — adjust the small blue potentiometer on the backpack to
set contrast.

**LCD shows `NO DATA`** — this is the display's own guarded fallback when the sensor has no reading
yet or isn't detected; check the sensor troubleshooting above, not the LCD wiring.

**`Permission denied` on `/dev/i2c-1`** — add the service user to the `i2c` group (step 7) and
restart the service.

**pipenv not found in CI/CD** — Check `which pipenv` on the Pi; cron doesn't source `~/.bashrc`, so
add a `PATH=` line to the crontab if needed:
```
PATH=/home/mcdomx/.local/bin:/usr/local/bin:/usr/bin:/bin
```
