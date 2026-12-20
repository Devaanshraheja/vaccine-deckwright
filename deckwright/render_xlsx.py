"""Render the source workbook: where every number on every slide came from."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import formula as fx
from .schema import Deck, Slide
from .theme import Theme

FACT_COLUMNS = ["Fact", "Label", "Value", "Shown as", "Unit", "Source", "Verbatim quote", "Formula", "Used on slides"]
VALUE_COL = "C"


def _slides_using(deck: Deck) -> Dict[str, List[str]]:
    used: Dict[str, List[str]] = {}

    def add(fid: str, slide: Slide):
        used.setdefault(fid, [])
        if slide.id not in used[fid]:
            used[fid].append(slide.id)

    for slide in deck.slides:
        for fid in slide.title_fact_ids:
            add(fid, slide)
        for b in slide.bullets:
            for fid in b.fact_ids:
                add(fid, slide)
        for k in slide.kpis:
            add(k.fact_id, slide)
        if slide.chart:
            for series in slide.chart.series:
                for fid in series.fact_ids:
                    add(fid, slide)
    return used


def _style_header(ws, theme: Theme, ncols: int):
    fill = PatternFill("solid", fgColor=theme.primary)
    for col in range(1, ncols + 1):
        cell = ws.cell(row=1, column=col)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = fill
    ws.freeze_panes = "A2"


def _widths(ws, widths: List[int]):
    for i, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width


def render(deck: Deck, out: Path, theme: Theme) -> Path:
    wb = Workbook()
    used = _slides_using(deck)
    wrap = Alignment(wrap_text=True, vertical="top")

    # Facts: one row per number. Derived facts are live formulas over the sourced rows.
    facts = wb.active
    facts.title = "Facts"
    facts.append(FACT_COLUMNS)
    cell_of = {f.id: f"{VALUE_COL}{row}" for row, f in enumerate(deck.facts, start=2)}
    for f in deck.facts:
        value = fx.to_excel(f.formula, cell_of) if f.formula else f.value
        facts.append([f.id, f.label, value, f.display, f.unit, f.source_id or "calculated", f.quote or "",
                      f.formula or "", ", ".join(used.get(f.id, []))])
    for row in facts.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = wrap
    _style_header(facts, theme, len(FACT_COLUMNS))
    _widths(facts, [7, 38, 11, 11, 9, 11, 60, 22, 14])

    # Slides: one row per content slide, with how many of its numbers are sourced.
    slides = wb.create_sheet("Slides")
    slides.append(["Slide", "Section", "Action title", "Facts shown", "Sourced", "Calculated"])
    for slide in deck.slides:
        ids = [fid for fid, s_ids in used.items() if slide.id in s_ids]
        shown = [deck.fact(fid) for fid in ids if deck.fact(fid)]
        slides.append([slide.id, slide.section, slide.title, len(shown),
                       sum(1 for f in shown if not f.formula), sum(1 for f in shown if f.formula)])
    for row in slides.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = wrap
    _style_header(slides, theme, 6)
    _widths(slides, [8, 9, 80, 12, 10, 12])

    # Sources: every input file.
    sources = wb.create_sheet("Sources")
    sources.append(["Source", "Title", "File", "Facts cited"])
    for src in deck.sources:
        sources.append([src.id, src.title, src.path, sum(1 for f in deck.facts if f.source_id == src.id)])
    _style_header(sources, theme, 4)
    _widths(sources, [9, 50, 45, 12])

    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out
