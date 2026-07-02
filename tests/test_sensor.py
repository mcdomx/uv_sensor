"""Tests for the LTR390-UV sensor driver.

All tests are pure-function / no-hardware so they run on any platform (smbus2
is linux-only and absent in CI on macOS).
"""

import app.sensor as sensor
from app.sensor import _to_lux, _to_uv_index, get_state, start_sensor


def test_to_uv_index():
    # 2300 raw counts == 1.0 UVI at the driver's fixed Gain=18x/Res=20-bit config.
    assert _to_uv_index(2300) == 1.0
    assert _to_uv_index(0) == 0.0
    assert _to_uv_index(6900) == 3.0


def test_to_lux():
    # lux = 0.6 * raw / (18 * 4); raw=1440 -> exactly 12.0 lux.
    assert _to_lux(1440) == 12.0
    assert _to_lux(0) == 0.0


def test_read_24_little_endian():
    class FakeBus:
        def read_i2c_block_data(self, addr, reg, length):
            return [0x01, 0x02, 0x03]

    assert sensor._read_24(FakeBus(), sensor.REG_UVSDATA) == 0x030201


def test_start_sensor_noop_without_library(monkeypatch):
    """The 'works without a sensor' guarantee: no raise, no thread started."""
    monkeypatch.setattr(sensor, "_LIB_AVAILABLE", False)
    sensor._started.clear()
    start_sensor()  # must not raise
    assert not sensor._started.is_set()


def test_start_sensor_noop_when_bus_init_fails(monkeypatch):
    monkeypatch.setattr(sensor, "_LIB_AVAILABLE", True)

    def _raise(port):
        raise RuntimeError("no sensor on bus")

    monkeypatch.setattr(sensor, "_init_bus", _raise)
    sensor._started.clear()
    start_sensor()  # must not raise
    assert not sensor._started.is_set()


def test_get_state_defaults_to_none():
    sensor._state["reading"] = None
    assert get_state() is None
