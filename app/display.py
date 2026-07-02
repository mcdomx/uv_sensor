"""Optional I2C 1602 LCD status display.

Drives a Hosyond (PCF8574-backpack) 16x2 character LCD attached to a Raspberry
Pi, showing the current UV index / ambient light reading. The display is
entirely optional: if the LCD library is missing, the hardware is absent, or
the I2C bus errors at runtime, the application keeps running normally — every
hardware path is guarded and never raises into the caller.

Fixed 16x2 layout::

    UV 3.2          OK    UV index (left)   sensor status (right)
    12klx        14:32    ambient light (left)   last-reading time (right)
"""

import logging
import os
import threading
import time
from datetime import datetime
from typing import Optional, Tuple

from app.sensor import get_state

try:
    from RPLCD.i2c import CharLCD

    _LIB_AVAILABLE = True
except ImportError:
    CharLCD = None  # type: ignore[assignment, misc]
    _LIB_AVAILABLE = False

logger = logging.getLogger(__name__)

LCD_COLS: int = 16
LCD_ROWS: int = 2

# A reading older than this many seconds (relative to the configured poll
# interval) is shown as STALE rather than OK.
_STALE_AFTER_S = 10

_started = threading.Event()


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _fmt_lux(lux: Optional[float]) -> str:
    """Format illuminance compactly, abbreviating thousands (max 6 chars)."""
    if lux is None:
        return "--lx"
    lux = float(lux)
    if lux >= 1000:
        return f"{round(lux / 1000)}klx"
    return f"{round(lux)}lx"


def _pad(line: str) -> str:
    """Truncate/pad a line to exactly LCD_COLS characters."""
    return line[:LCD_COLS].ljust(LCD_COLS)


def _lr(left: str, right: str) -> str:
    """Place two strings left / right-justified within LCD_COLS characters."""
    gap = LCD_COLS - len(left) - len(right)
    if gap < 0:
        return _pad(f"{left}{right}")
    return f"{left}{' ' * gap}{right}"


def format_lines(reading: Optional[dict]) -> Tuple[str, str]:
    """Build the two LCD rows from the current sensor state. Pure; no hardware access."""
    if reading is None:
        return _pad(_lr("UV --", "NO DATA")), _pad(_lr("--lx", "--:--"))

    uv_s = f"UV {reading['uv_index']:.1f}"
    age_s = time.time() - reading["timestamp"]
    status = "OK" if age_s < _STALE_AFTER_S else "STALE"
    lux_s = _fmt_lux(reading.get("illuminance_lux"))
    time_s = datetime.fromtimestamp(reading["timestamp"]).strftime("%H:%M")

    line1 = _lr(uv_s, status)
    line2 = _lr(lux_s, time_s)
    return _pad(line1), _pad(line2)


def _init_lcd():
    """Create and return a CharLCD handle, or raise if it cannot be opened."""
    address = int(os.getenv("LCD_I2C_ADDRESS", "0x27"), 0)
    port = _env_int("LCD_I2C_PORT", 1)
    lcd = CharLCD(
        i2c_expander="PCF8574",
        address=address,
        port=port,
        cols=LCD_COLS,
        rows=LCD_ROWS,
        auto_linebreaks=False,
    )
    lcd.clear()
    return lcd


def _display_thread(lcd) -> None:
    interval = _env_int("LCD_UPDATE_SECONDS", 5)
    prev: Optional[Tuple[str, str]] = None
    while True:
        line1, line2 = format_lines(get_state())
        if (line1, line2) != prev:
            try:
                lcd.cursor_pos = (0, 0)
                lcd.write_string(line1)
                lcd.cursor_pos = (1, 0)
                lcd.write_string(line2)
                prev = (line1, line2)
            except Exception:
                logger.exception("LCD write failed; disabling display")
                return
        time.sleep(interval)


def start_display() -> None:
    """Start the LCD render loop if a display is enabled and available.

    Safe to call unconditionally: returns quietly (logging the reason) when the
    display is disabled, the library is missing, or the LCD cannot be opened.
    """
    if _started.is_set():
        return

    mode = os.getenv("LCD_ENABLED", "auto").lower()
    if mode in ("false", "0", "no", "off"):
        logger.info("LCD display disabled via LCD_ENABLED")
        return

    if not _LIB_AVAILABLE:
        logger.info("LCD library (RPLCD) not installed; running without display")
        return

    try:
        lcd = _init_lcd()
    except Exception:
        logger.info("LCD not detected on I2C bus; running without display")
        return

    _started.set()
    t = threading.Thread(target=_display_thread, args=(lcd,), daemon=True, name="lcd-display")
    t.start()
    logger.info("LCD display started")
