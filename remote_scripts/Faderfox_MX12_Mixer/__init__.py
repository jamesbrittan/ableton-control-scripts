"""Ableton Live 12 Remote Script for the Faderfox MX12 mixer."""

from typing import Any

from .recall import RecallResult

# Module-level reference to the loaded Control Surface, set in its constructor
# and cleared on disconnect(). Used by the public hardware_recall() entry point.
_active_instance: Any = None


def _set_active_instance(instance: Any) -> None:
    """Register the active ``FaderfoxMX12MixerSurface`` instance."""
    global _active_instance
    _active_instance = instance


def _clear_active_instance(instance: Any) -> None:
    """Clear the active instance reference if it still points to ``instance``."""
    global _active_instance
    # Compare with ``is`` so a stale surface disconnecting during a reload
    # cannot clear a newer instance that already registered itself.
    if _active_instance is instance:
        _active_instance = None


def hardware_recall() -> RecallResult | None:
    """Trigger Hardware Recall on the active MX12 mixer Remote Script.

    This is the documented public cross-script API called by
    ``OXI_E16_Selected`` via
    ``importlib.import_module("Faderfox_MX12_Mixer").hardware_recall()``.
    Do not rename this function.

    Returns:
        A :class:`RecallResult` summarising how many controls were applied,
        unknown or automated, or ``None`` when no MX12 Control Surface is
        currently loaded in Live.
    """
    instance = _active_instance
    if instance is None:
        return None
    return instance.hardware_recall()


def create_instance(c_instance):
    """Entry point called by Ableton Live when loading this Control Surface.

    The surface implementation is imported lazily so pure logic modules in
    this package can be imported and unit-tested outside Live.
    """
    from .surface import FaderfoxMX12MixerSurface

    return FaderfoxMX12MixerSurface(c_instance=c_instance)
