"""Prefixed, once-per-session logging for Faderfox_MX12_Mixer.

CODING_STANDARDS.md asks for every log line to carry a ``[<ScriptName>]``
prefix and for repeated messages to be logged once per session, so a problem
that recurs on every track change can't flood ``Log.txt``.

This module imports only the Python standard library so it can be unit-tested
outside Live.
"""

from collections.abc import Callable

SCRIPT_NAME = "Faderfox_MX12_Mixer"


class OnceLogger:
    """Write each distinct message once, prefixed with ``[<script_name>]``.

    ``write`` is whatever actually writes to ``Log.txt``; in Live that is the
    surface's ``self._c_instance.log_message`` (see docs/adr/0002).
    """

    def __init__(
        self, write: Callable[[str], None], script_name: str = SCRIPT_NAME
    ) -> None:
        self._write = write
        self._prefix = f"[{script_name}]"
        self._seen: set[str] = set()

    def __call__(self, message: str) -> None:
        """Log ``message`` unless the same text was already logged this session."""
        if message in self._seen:
            return
        self._seen.add(message)
        try:
            self._write(f"{self._prefix} {message}")
        except Exception:
            # Logging must never be the thing that raises into Live.
            pass
