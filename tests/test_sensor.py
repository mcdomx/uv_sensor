"""Tests for the LTR390-UV sensor driver.

All tests are pure-function / no-hardware so they run on any platform (smbus2
is linux-only and absent in CI on macOS).
"""

import pytest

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


class _FakeAlternatingBus:
    """Fake I2C bus asserting UVS/ALS modes are never conflated.

    Tracks which mode MAIN_CTRL is currently set to and only returns the
    corresponding channel's bytes for that mode — reading ALSDATA while in
    UVS mode (or vice versa) would return the *other* channel's bytes,
    which would fail the assertions below if _read_channel ever regressed
    to reading both registers under a single mode.
    """

    def __init__(self, uvs_bytes, als_bytes):
        self._uvs_bytes = uvs_bytes
        self._als_bytes = als_bytes
        self._mode = None
        self.ctrl_writes = []

    def write_byte_data(self, addr, reg, value):
        assert reg == sensor.REG_MAIN_CTRL
        self.ctrl_writes.append(value)
        self._mode = value

    def read_byte_data(self, addr, reg):
        assert reg == sensor.REG_MAIN_STATUS
        return sensor.STATUS_DATA_READY

    def read_i2c_block_data(self, addr, reg, length):
        if reg == sensor.REG_UVSDATA:
            assert self._mode == sensor.MAIN_CTRL_UVS_MODE
            return self._uvs_bytes
        if reg == sensor.REG_ALSDATA:
            assert self._mode == sensor.MAIN_CTRL_ALS_MODE
            return self._als_bytes
        raise AssertionError(f"unexpected register read: {reg}")


def test_read_reading_alternates_modes_per_channel():
    bus = _FakeAlternatingBus(uvs_bytes=[0x00, 0x09, 0x00], als_bytes=[0x00, 0x05, 0x00])
    reading = sensor._read_reading(bus)

    assert bus.ctrl_writes == [sensor.MAIN_CTRL_UVS_MODE, sensor.MAIN_CTRL_ALS_MODE]
    assert reading["uv_index"] == _to_uv_index(0x0900)
    assert reading["illuminance_lux"] == _to_lux(0x0500)


def test_wait_for_data_ready_times_out():
    class _NeverReadyBus:
        def read_byte_data(self, addr, reg):
            return 0x00

    with pytest.raises(RuntimeError):
        sensor._wait_for_data_ready(_NeverReadyBus(), timeout_s=0.05)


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
