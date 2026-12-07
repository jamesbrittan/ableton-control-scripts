"""Ableton Live 12 Remote Script for the OXI E16 selected-track controller."""


def create_instance(c_instance):
    """Entry point called by Ableton Live when loading this Control Surface.

    The surface implementation is imported lazily so pure logic modules in
    this package can be imported and unit-tested outside Live.
    """
    from .surface import OXIE16SelectedSurface

    return OXIE16SelectedSurface(c_instance=c_instance)
