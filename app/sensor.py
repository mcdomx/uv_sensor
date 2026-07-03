"""LTR390-UV I2C sensor driver and shared state store.

Reads UV index and ambient light from a Waveshare LTR390-UV module (Lite-On
LTR-390UV-01 chip) over I2C. Hardware access is entirely optional: if smbus2
is missing or the sensor can't be opened on the bus, start_sensor() logs and
returns without raising — every hardware path is guarded, mirroring
app/display.py's contract.
"""

import asyncio
import logging
import os
import threading
import time
from typing import Optional

try:
    import smbus2

    _LIB_AVAILABLE = True
except ImportError:
    smbus2 = None  # type: ignore[assignment]
    _LIB_AVAILABLE = False

logger = logging.getLogger(__name__)

I2C_ADDRESS = 0x53

REG_MAIN_CTRL = 0x00
REG_MEAS_RATE = 0x04
REG_GAIN = 0x05
REG_PART_ID = 0x06
REG_MAIN_STATUS = 0x07
REG_ALSDATA = 0x0D
REG_UVSDATA = 0x10

MAIN_CTRL_ALS_MODE = 0x02  # enable (bit1) + ALS mode select (bit3=0)
MAIN_CTRL_UVS_MODE = 0x0A  # enable (bit1) + UVS mode select (bit3=1)
MEAS_RATE_20BIT_500MS = 0x04  # resolution=20-bit (bits 6:4 = 0) + rate=500ms (bits 2:0 = 4)
GAIN_18X = 4

# MAIN_STATUS bit 3: set once the current mode's conversion has completed.
STATUS_DATA_READY = 0x08
DATA_READY_TIMEOUT_S = 1.0
MODE_SWITCH_SETTLE_S = 0.03

# Lite-On's reference sensitivity constants, valid only at Gain=18x /
# Resolution=20-bit(400ms) — the fixed MEAS_RATE/GAIN config this driver
# always writes at init. Different gain/resolution combos require rescaling
# these constants; since the driver hardcodes the config, they're fixed here
# instead.
UV_SENSITIVITY = 2300.0
ALS_GAIN_FACTOR = 18
ALS_INT_FACTOR = 4  # 20-bit (400ms) integration relative to a 100ms baseline


def _to_uv_index(raw_uvs: int) -> float:
    return round(raw_uvs / UV_SENSITIVITY, 2)


def _to_lux(raw_als: int) -> float:
    return round(0.6 * raw_als / (ALS_GAIN_FACTOR * ALS_INT_FACTOR), 1)


def _read_24(bus, base_reg: int) -> int:
    """Read a 3-byte little-endian counter starting at base_reg."""
    data = bus.read_i2c_block_data(I2C_ADDRESS, base_reg, 3)
    return data[0] | (data[1] << 8) | (data[2] << 16)


def _init_bus(port: int):
    bus = smbus2.SMBus(port)
    part_id = bus.read_byte_data(I2C_ADDRESS, REG_PART_ID)
    if part_id in (0x00, 0xFF):
        raise RuntimeError(f"LTR390-UV not detected (PART_ID=0x{part_id:02x})")
    bus.write_byte_data(I2C_ADDRESS, REG_MEAS_RATE, MEAS_RATE_20BIT_500MS)
    bus.write_byte_data(I2C_ADDRESS, REG_GAIN, GAIN_18X)
    return bus


def _wait_for_data_ready(bus, timeout_s: float = DATA_READY_TIMEOUT_S) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if bus.read_byte_data(I2C_ADDRESS, REG_MAIN_STATUS) & STATUS_DATA_READY:
            return
        time.sleep(0.01)
    raise RuntimeError("LTR390-UV data not ready within timeout")


def _read_channel(bus, mode_ctrl: int, data_reg: int) -> int:
    """Switch to the given mode, wait for a fresh conversion, and read its data register.

    ALS and UVS share a single ADC on this chip (selected via MAIN_CTRL's mode
    bit) — they cannot be measured simultaneously. Reading a channel's data
    register while the other mode is active just returns stale/unrefreshed
    data, so every read here re-selects the mode first.
    """
    bus.write_byte_data(I2C_ADDRESS, REG_MAIN_CTRL, mode_ctrl)
    time.sleep(MODE_SWITCH_SETTLE_S)
    _wait_for_data_ready(bus)
    return _read_24(bus, data_reg)


def _read_reading(bus) -> dict:
    raw_uvs = _read_channel(bus, MAIN_CTRL_UVS_MODE, REG_UVSDATA)
    raw_als = _read_channel(bus, MAIN_CTRL_ALS_MODE, REG_ALSDATA)
    return {
        "uv_index": _to_uv_index(raw_uvs),
        "illuminance_lux": _to_lux(raw_als),
        "timestamp": time.time(),
    }


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


_state_lock = threading.Lock()
_state: dict = {"reading": None}

_subscribers_lock = threading.Lock()
_subscribers: list = []

_started = threading.Event()


def _poll_loop(bus, interval_s: float) -> None:
    while True:
        try:
            reading = _read_reading(bus)
        except Exception:
            logger.exception("LTR390-UV read failed; stopping sensor poll loop")
            return

        with _state_lock:
            _state["reading"] = reading

        with _subscribers_lock:
            targets = list(_subscribers)
        for loop, queue in targets:
            loop.call_soon_threadsafe(queue.put_nowait, reading)

        time.sleep(interval_s)


def start_sensor() -> None:
    """Start the LTR390-UV polling thread if the sensor is enabled and available.

    Safe to call unconditionally: returns quietly (logging the reason) when
    smbus2 is missing or the sensor can't be opened on the I2C bus.
    """
    if _started.is_set():
        return

    if not _LIB_AVAILABLE:
        logger.info("smbus2 not installed; running without UV sensor")
        return

    port = _env_int("UV_SENSOR_I2C_PORT", 1)
    try:
        bus = _init_bus(port)
    except Exception:
        logger.info("LTR390-UV not detected on I2C bus; running without UV sensor")
        return

    interval = _env_int("UV_SENSOR_POLL_SECONDS", 2)
    _started.set()
    t = threading.Thread(target=_poll_loop, args=(bus, interval), daemon=True, name="uv-sensor-poll")
    t.start()
    logger.info("UV sensor polling started")


def get_state() -> Optional[dict]:
    with _state_lock:
        return _state.get("reading")


def subscribe(loop: asyncio.AbstractEventLoop) -> asyncio.Queue:
    queue: asyncio.Queue = asyncio.Queue()
    with _subscribers_lock:
        _subscribers.append((loop, queue))
    return queue


def unsubscribe(loop: asyncio.AbstractEventLoop, queue: asyncio.Queue) -> None:
    with _subscribers_lock:
        try:
            _subscribers.remove((loop, queue))
        except ValueError:
            pass
