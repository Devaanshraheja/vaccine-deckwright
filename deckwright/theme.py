"""Colour and font themes. Layout never changes between themes."""
from __future__ import annotations

from dataclasses import dataclass

from pptx.dml.color import RGBColor


@dataclass(frozen=True)
class Theme:
    name: str
    ink: str          # titles and body text
    primary: str      # cover band, chart bars
    accent: str       # highlighted bar, numbers that matter
    muted: str        # footers, gridlines, secondary text
    panel: str        # sidebar and card fill
    font: str = "Calibri"

    def rgb(self, attr: str) -> RGBColor:
        return RGBColor.from_string(getattr(self, attr))


THEMES = {
    "teal": Theme("teal", ink="1B2A33", primary="0E5A6B", accent="E07A3F", muted="7A8B94", panel="EEF4F5"),
    "indigo": Theme("indigo", ink="1C1E33", primary="2F3A8F", accent="1BA39C", muted="80859A", panel="EFF0F8"),
    "graphite": Theme("graphite", ink="111111", primary="3A3A3A", accent="C8102E", muted="8C8C8C", panel="F2F2F2"),
}


def get(name: str) -> Theme:
    try:
        return THEMES[name]
    except KeyError:
        raise SystemExit(f"Unknown theme '{name}'. Choose from: {', '.join(THEMES)}")
