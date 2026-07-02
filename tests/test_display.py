"""Tests for the optional LCD display module.

All tests are pure-function / no-hardware so they run on any platform (the
RPLCD library is linux-only and absent in CI on macOS).
"""

import time

import app.display as display
from app.display import LCD_COLS, _fmt_lux, format_lines, start_display


def test_format_lines_fresh_reading():
    reading = {"uv_index": 3.2, "illuminance_lux": 12345, "timestamp": time.time()}
    line1, line2 = format_lines(reading)
    assert len(line1) == LCD_COLS
    assert len(line2) == LCD_COLS
    assert line1.startswith("UV 3.2")
    assert line1.endswith("OK")
    assert line2.startswith("12klx")


def test_format_lines_stale_reading():
    reading = {"uv_index": 1.0, "illuminance_lux": 100, "timestamp": time.time() - 60}
    line1, _ = format_lines(reading)
    assert line1.endswith("STALE")


def test_format_lines_missing_state_uses_placeholders():
    line1, line2 = format_lines(None)
    assert len(line1) == LCD_COLS
    assert len(line2) == LCD_COLS
    assert "NO DATA" in line1
    assert "--lx" in line2


def test_fmt_lux_thresholds():
    assert _fmt_lux(999) == "999lx"
    assert _fmt_lux(1000) == "1klx"
    assert _fmt_lux(12345) == "12klx"
    assert _fmt_lux(None) == "--lx"


def test_start_display_noop_without_library(monkeypatch):
    """The 'works without a display' guarantee: no raise, no thread started."""
    monkeypatch.setattr(display, "_LIB_AVAILABLE", False)
    display._started.clear()
    start_display()  # must not raise
    assert not display._started.is_set()
