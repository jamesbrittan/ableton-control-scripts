"""Test package setup.

Adds ``remote_scripts/`` to ``sys.path`` so tests can import pure modules
from both ``Faderfox_MX12_Mixer`` and ``OXI_E16_Selected`` outside Live.
"""

import sys
from pathlib import Path

_REMOTE_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent / "remote_scripts")
if _REMOTE_SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _REMOTE_SCRIPTS_DIR)
