"""Pure Hardware Recall logic and encoder-push double-press handler for MX12.

Forces every known MX12 Hardware Position onto Live on demand while leaving
unknown controls, missing targets, and automated parameters untouched (see
``docs/adr/0001-mx12-hardware-is-truth.md``).

This module imports only the Python standard library and sibling pure modules
(never ``Live`` or ``ableton``) so it can be unit-tested outside Live.
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from .config import (
    DEFAULT_CONFIG,
    MAX_DOUBLE_PRESS_SECONDS,
    is_valid_double_press_seconds,
    show_value,
)
from .double_press import PRESS_DOUBLE, DoublePressDetector
from .mixer_controls import MixerControl, is_live_object

# Confirmed in Cycling '74's DeviceParameter Live Object Model docs:
# 0 = no automation, 1 = automation active, 2 = automation overridden.
AUTOMATION_NONE = 0


@dataclass(frozen=True)
class RecallResult:
    """Counts produced by one Hardware Recall run."""

    applied: int
    skipped_unknown: int
    skipped_automated: int


def format_recall_summary(result: RecallResult) -> str:
    """Format the one-line ``Log.txt`` summary for a Hardware Recall run."""
    return (
        f"Hardware Recall: {result.applied} applied, "
        f"{result.skipped_unknown} unknown, "
        f"{result.skipped_automated} automated"
    )


def run_hardware_recall(
    controls: Sequence[MixerControl],
    log: Callable[[str], None] | None = None,
) -> RecallResult:
    """Force every known Hardware Position onto its Live target parameter.

    For each fader or pot control:
    - skip silently when the target parameter is missing (empty Column or
      missing return track);
    - skip and count ``skipped_unknown`` when ``hardware_position`` is ``None``;
    - skip and count ``skipped_automated`` when ``target.automation_state != 0``;
    - otherwise write ``hardware_position`` to Live (under the control's
      re-entrancy guard) and mark Pick-up engaged via ``on_recalled()``.
    """
    applied = 0
    skipped_unknown = 0
    skipped_automated = 0

    for control in controls:
        target = control.target
        if not is_live_object(target):
            continue

        hardware_position = control.pickup.hardware_position
        if hardware_position is None:
            skipped_unknown += 1
            continue

        try:
            automation_state = target.automation_state
        except Exception as exc:
            if log is not None:
                log(f"Could not read automation state for {control.name}: {exc}")
            continue

        if automation_state != AUTOMATION_NONE:
            skipped_automated += 1
            continue

        if control.write_to_live(hardware_position):
            control.pickup.on_recalled()
            applied += 1

    return RecallResult(
        applied=applied,
        skipped_unknown=skipped_unknown,
        skipped_automated=skipped_automated,
    )


class RecallPushHandler:
    """Trigger Hardware Recall on a double press of the MX12 encoder push.

    Validates ``double_press_seconds`` before constructing
    ``DoublePressDetector`` (falling back to the factory default ``0.4`` and
    logging once if invalid), ignores momentary releases (value ``0``), and
    does nothing on a single press.
    """

    def __init__(
        self,
        *,
        double_press_seconds: Any,
        on_recall: Callable[[], RecallResult],
        log: Callable[[str], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        default_seconds = DEFAULT_CONFIG.double_press_seconds
        if is_valid_double_press_seconds(double_press_seconds):
            window_seconds = float(double_press_seconds)
        else:
            if log is not None:
                # :g drops trailing ".0" (so 5.0 prints as "5"); !r shows the
                # factory default with Python syntax.
                log(
                    f"DOUBLE_PRESS_SECONDS must be a number of seconds above 0 "
                    f"and at most {MAX_DOUBLE_PRESS_SECONDS:g} "
                    f"(got {show_value(double_press_seconds)}); "
                    f"using default {default_seconds!r}"
                )
            window_seconds = default_seconds

        self._window_seconds = window_seconds
        self._detector = DoublePressDetector(window_seconds, clock=clock)
        self._on_recall = on_recall

    @property
    def window_seconds(self) -> float:
        """Validated double-press window in seconds."""
        return self._window_seconds

    def on_cc_value(self, value: int) -> RecallResult | None:
        """Handle a raw CC value from the MX12 encoder push (``RECALL_PUSH_CC``).

        Momentary releases (``value <= 0``) and single presses do nothing and
        return ``None``. A second press within the window runs ``on_recall``
        and returns its :class:`RecallResult`.
        """
        if value <= 0:
            return None
        if self._detector.press() == PRESS_DOUBLE:
            return self._on_recall()
        return None
