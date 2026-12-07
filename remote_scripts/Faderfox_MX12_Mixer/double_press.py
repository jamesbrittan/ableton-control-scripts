"""Pure double-press detector shared by both Remote Scripts.

IMPORTANT: Remote Script folders are separate Python packages in Live, so
this file is intentionally duplicated in both:
- ``remote_scripts/Faderfox_MX12_Mixer/double_press.py``
- ``remote_scripts/OXI_E16_Selected/double_press.py``

Keep both copies byte-identical (verified by ``tests/test_double_press.py``).

This module intentionally imports only the Python standard library (never
``Live`` or ``ableton``) so it can be unit-tested outside Live.
"""

import time
from collections.abc import Callable

PRESS_FIRST = "first"
PRESS_DOUBLE = "double"


class DoublePressDetector:
    """Detects a double press occurring within a fixed time window.

    Uses ``time.monotonic`` by default (a clock that only moves forward and
    cannot jump when the system time changes). Tests can inject a fake clock
    function returning seconds as a ``float``.
    """

    def __init__(
        self,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if window_seconds < 0:
            raise ValueError("window_seconds must not be negative")
        self._window_seconds = window_seconds
        self._clock = clock
        self._last_press_time: float | None = None

    def press(self) -> str:
        """Record a button press and return ``"first"`` or ``"double"``.

        A second press within ``window_seconds`` of the first returns
        ``"double"`` and resets the detector, so an immediate third press
        starts a new sequence as ``"first"``.
        """
        now = self._clock()
        # Python chained comparison checks both bounds at once; the 0 <= lower
        # bound ensures a clock that goes backwards counts as a fresh first press.
        if (
            self._last_press_time is not None
            and 0 <= (now - self._last_press_time) <= self._window_seconds
        ):
            self._last_press_time = None
            return PRESS_DOUBLE

        self._last_press_time = now
        return PRESS_FIRST
