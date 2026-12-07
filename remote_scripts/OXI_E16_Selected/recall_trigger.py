"""Pure Hardware Recall double-press trigger and cross-script call for OXI_E16_Selected.

Handles momentary presses from CC ``RECALL_TRIGGER_CC`` (value > 0) and
incoming SysEx ``05`` Recall press messages via ``DoublePressDetector``:

- First press: shows the temporary Title ``RECALL?`` and schedules restoring
  the normal Title after ``DOUBLE_PRESS_SECONDS``.
- Second press within the window: imports ``MX12_SCRIPT_PACKAGE`` on demand via
  ``importlib.import_module`` (because Live does not guarantee Remote Script
  load order), calls its public ``hardware_recall()`` entry point, shows the
  outcome Title (``Recalled <n>``, ``No MX12`` or ``Recall error``) for about
  1.5 s, and restores the normal Title afterwards.

This module intentionally imports only the Python standard library and sibling
pure modules (never ``Live`` or ``ableton``) so it can be unit-tested outside
Live.
"""

import importlib
import time
import traceback
from collections.abc import Callable
from typing import Any

from .double_press import PRESS_DOUBLE, PRESS_FIRST, DoublePressDetector

TITLE_CONFIRM = "RECALL?"
TITLE_NO_MX12 = "No MX12"
TITLE_ERROR = "Recall error"
RESULT_DISPLAY_SECONDS = 1.5


def _is_plain_int(value: Any) -> bool:
    """Return True for an int that is not a bool (bool subclasses int in Python)."""
    return isinstance(value, int) and not isinstance(value, bool)


def trigger_mx12_recall(
    mx12_script_package: str,
    log: Callable[[str], None] | None = None,
) -> str:
    """Import ``mx12_script_package`` at press time, run Hardware Recall, return a Title.

    The import happens on press rather than at script load time because Ableton
    Live does not guarantee which Remote Script loads first. Never raises.

    Returns:
        - ``"Recalled <n>"`` when ``hardware_recall()`` succeeds;
        - ``"No MX12"`` if importing the package fails or ``hardware_recall()``
          returns ``None`` (MX12 script not currently loaded in a slot);
        - ``"Recall error"`` (logging a full traceback) on any other exception.
    """
    try:
        mx12_module = importlib.import_module(mx12_script_package)
    except ImportError:
        return TITLE_NO_MX12
    except Exception:  # Never raise into Live.
        if log is not None:
            log(
                f"Unexpected error importing {mx12_script_package}:\n"
                f"{traceback.format_exc()}"
            )
        return TITLE_ERROR

    try:
        result = mx12_module.hardware_recall()
        if result is None:
            return TITLE_NO_MX12
        applied = result.applied
        if not _is_plain_int(applied) or applied < 0:
            raise TypeError(
                # !r formats the value with repr() so unexpected types stand out.
                f"hardware_recall() returned unexpected applied count: {applied!r}"
            )
        return f"Recalled {applied}"
    except Exception:  # Never raise into Live.
        if log is not None:
            log(
                f"Unexpected error calling {mx12_script_package}.hardware_recall():\n"
                f"{traceback.format_exc()}"
            )
        return TITLE_ERROR


class RecallTrigger:
    """Double-press Hardware Recall trigger driven by CC or SysEx ``05``."""

    def __init__(
        self,
        *,
        double_press_seconds: float,
        mx12_script_package: str,
        show_temporary_title: Callable[[str], None],
        restore_normal_title: Callable[[], None],
        schedule_restore: Callable[[float, Callable[[], None]], None],
        log: Callable[[str], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._double_press_seconds = double_press_seconds
        self._mx12_script_package = mx12_script_package
        self._show_temporary_title = show_temporary_title
        self._restore_normal_title = restore_normal_title
        self._schedule_restore = schedule_restore
        self._log = log
        self._detector = DoublePressDetector(double_press_seconds, clock=clock)

    def _report(self, message: str) -> None:
        if self._log is not None:
            self._log(message)

    def _show_and_schedule_restore(self, title: str, duration_seconds: float) -> None:
        """Display ``title`` and schedule restoring the normal Title afterwards."""
        try:
            self._show_temporary_title(title)
        except Exception as exc:  # Never raise into Live.
            self._report(f"Could not show recall Title '{title}': {exc}")
        try:
            self._schedule_restore(duration_seconds, self._restore_normal_title)
        except Exception as exc:  # Never raise into Live.
            self._report(f"Could not schedule Title restore: {exc}")

    def on_cc_value(self, value: Any) -> str | None:
        """Handle one CC value from ``RECALL_TRIGGER_CC`` (momentary: value > 0 only)."""
        if not _is_plain_int(value) or value <= 0:
            return None
        return self.on_press()

    def on_press(self) -> str:
        """Record one recall press (from CC > 0 or incoming SysEx ``05``).

        Returns:
            ``PRESS_FIRST`` on the first press (shows ``RECALL?`` for
            ``double_press_seconds``) or ``PRESS_DOUBLE`` on a confirmed double
            press (calls MX12 ``hardware_recall()`` and shows the result for
            ``RESULT_DISPLAY_SECONDS``).
        """
        press_result = self._detector.press()
        if press_result == PRESS_FIRST:
            self._show_and_schedule_restore(TITLE_CONFIRM, self._double_press_seconds)
            return PRESS_FIRST

        title = trigger_mx12_recall(self._mx12_script_package, log=self._log)
        self._show_and_schedule_restore(title, RESULT_DISPLAY_SECONDS)
        return PRESS_DOUBLE
