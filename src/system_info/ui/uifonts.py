"""Explicit dialog font tuples matching the sibling product's UI style."""

from __future__ import annotations

from typing import Optional, Tuple, Union

UI_FONT_FAMILY = "Arial"


def ui_font(
    size: int, weight: Optional[str] = None
) -> Union[Tuple[str, int], Tuple[str, int, str]]:
    """Build a Tk font tuple in the active UI family."""
    if weight:
        return (UI_FONT_FAMILY, size, weight)
    return (UI_FONT_FAMILY, size)
