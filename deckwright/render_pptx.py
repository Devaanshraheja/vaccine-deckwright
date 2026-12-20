"""Render a Deck to an editable PowerPoint file with native charts."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import List, Optional

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from .formula import inputs
from .schema import Deck, Fact, Slide
from .theme import Theme

W, H = Inches(13.333), Inches(7.5)
MARGIN = Inches(0.6)
BODY_TOP = Inches(1.75)
BODY_BOTTOM = Inches(6.75)
BOLD = re.compile(r"\*\*(.+?)\*\*")


class Renderer:
    def __init__(self, deck: Deck, theme: Theme):
        self.deck = deck
        self.t = theme
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = W, H
        self.blank = self.prs.slide_layouts[6]
        self.page = 0

    # ------------------------------------------------------------ primitives

    def _slide(self):
        self.page += 1
        return self.prs.slides.add_slide(self.blank)

    def _text(self, slide, x, y, w, h, text="", size=14, bold=False, color="ink", align=PP_ALIGN.LEFT,
              anchor=MSO_ANCHOR.TOP):
        box = slide.shapes.add_textbox(x, y, w, h)
        tf = box.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anchor
        tf.margin_left = tf.margin_right = Inches(0.05)
        if text:
            p = tf.paragraphs[0]
            p.alignment = align
            self._runs(p, text, size, bold, color)
        return box

    def _runs(self, paragraph, text, size, bold=False, color="ink"):
        """Write text, turning **lead-in** into bold runs."""
        parts = BOLD.split(text)
        for i, part in enumerate(parts):
            if not part:
                continue
            run = paragraph.add_run()
            run.text = part
            run.font.size = Pt(size)
            run.font.name = self.t.font
            run.font.bold = bold or i % 2 == 1
            run.font.color.rgb = self.t.rgb(color)

    def _rect(self, slide, x, y, w, h, fill, line=None):
        shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
        shape.fill.solid()
        shape.fill.fore_color.rgb = self.t.rgb(fill)
        if line:
            shape.line.color.rgb = self.t.rgb(line)
        else:
            shape.line.fill.background()
        shape.shadow.inherit = False
        return shape

    def _bullets(self, slide, x, y, w, h, bullets: List[str], size=14, numbered=False, gap=8):
        box = self._text(slide, x, y, w, h)
        tf = box.text_frame
        for i, text in enumerate(bullets):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.space_after = Pt(gap)
            marker = f"{i + 1}.  " if numbered else "\u2022  "
            self._runs(p, marker, size, color="accent", bold=True)
            self._runs(p, text, size)
        return box

    def _header(self, slide, title: str, section: Optional[int]):
        if section:
            label = f"{section}  |  {self._short(self.deck.exec_summary[section - 1])}"
            self._text(slide, MARGIN, Inches(0.3), W - 2 * MARGIN, Inches(0.3), label, size=11, color="muted")
        self._text(slide, MARGIN, Inches(0.6), W - 2 * MARGIN, Inches(0.95), title, size=24, bold=True,
                   anchor=MSO_ANCHOR.BOTTOM)
        self._rect(slide, MARGIN, Inches(1.58), W - 2 * MARGIN, Emu(19050), "primary")

    def _footer(self, slide, facts: List[Fact]):
        source_ids, derived = [], False
        for f in facts:
            if f.formula:
                derived = True
            elif f.source_id and f.source_id not in source_ids:
                source_ids.append(f.source_id)
        notes = []
        if source_ids:
            names = "; ".join(self.deck.source(s).title for s in source_ids if self.deck.source(s))
            notes.append(f"Source: {names}")
        if derived:
            notes.append("Calculated figures: see the Calculations sheet in the source workbook")
        self._text(slide, MARGIN, Inches(6.9), Inches(11), Inches(0.45), "   ·   ".join(notes), size=9, color="muted")
        self._text(slide, W - MARGIN - Inches(0.6), Inches(6.9), Inches(0.6), Inches(0.3), str(self.page),
                   size=9, color="muted", align=PP_ALIGN.RIGHT)

    @staticmethod
    def _short(text: str, words: int = 9) -> str:
        parts = BOLD.sub(r"\1", text).split()
        return " ".join(parts[:words]) + ("…" if len(parts) > words else "")

    # ------------------------------------------------------------ pages

    def cover(self):
        s = self._slide()
        self._rect(s, 0, 0, W, H, "primary")
        self._rect(s, MARGIN, Inches(3.55), Inches(1.2), Emu(38100), "accent")
        self._text(s, MARGIN, Inches(1.6), Inches(11.5), Inches(1.9), self.deck.title, size=40, bold=True,
                   color="panel", anchor=MSO_ANCHOR.BOTTOM)
        self._text(s, MARGIN, Inches(3.8), Inches(11.5), Inches(1.0), self.deck.subtitle, size=18, color="panel")
        self._text(s, MARGIN, Inches(6.6), Inches(6), Inches(0.4), date.today().strftime("%B %Y"), size=12,
                   color="panel")

    def exec_summary(self):
        s = self._slide()
        self._header(s, "Executive summary", None)
        band = self._rect(s, MARGIN, BODY_TOP, W - 2 * MARGIN, Inches(1.0), "panel")
        band.text_frame.word_wrap = True
        band.text_frame.margin_left = Inches(0.25)
        band.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        self._runs(band.text_frame.paragraphs[0], self.deck.governing_thought, 18, bold=True, color="primary")
        self._bullets(s, MARGIN, BODY_TOP + Inches(1.3), W - 2 * MARGIN, Inches(3.6), self.deck.exec_summary,
                      size=16, numbered=True, gap=14)
        self._footer(s, [])

    def content(self, slide: Slide):
        s = self._slide()
        self._header(s, slide.title, slide.section)
        facts = self._facts_on(slide)
        bullets = [b.text for b in slide.bullets]
        if slide.kind in ("bar_chart", "line_chart") and slide.chart:
            chart_w = Inches(7.9) if bullets else W - 2 * MARGIN
            self._chart(s, slide, MARGIN, BODY_TOP, chart_w, BODY_BOTTOM - BODY_TOP)
            if bullets:
                self._sidebar(s, MARGIN + chart_w + Inches(0.3), bullets)
        elif slide.kind == "kpi":
            self._kpis(s, slide)
            if bullets:
                self._bullets(s, MARGIN, Inches(4.5), W - 2 * MARGIN, Inches(2.2), bullets, size=14)
        else:
            self._bullets(s, MARGIN, BODY_TOP + Inches(0.2), W - 2 * MARGIN, BODY_BOTTOM - BODY_TOP, bullets,
                          size=16, gap=14)
        self._footer(s, facts)

    def _sidebar(self, s, x, bullets: List[str]):
        w = W - MARGIN - x
        self._rect(s, x, BODY_TOP, w, BODY_BOTTOM - BODY_TOP, "panel")
        self._text(s, x + Inches(0.2), BODY_TOP + Inches(0.15), w - Inches(0.4), Inches(0.4), "What this shows",
                   size=12, bold=True, color="primary")
        self._bullets(s, x + Inches(0.2), BODY_TOP + Inches(0.6), w - Inches(0.4), Inches(4.2), bullets, size=13)

    def _kpis(self, s, slide: Slide):
        n = len(slide.kpis)
        gap = Inches(0.3)
        card_w = int((W - 2 * MARGIN - gap * (n - 1)) / n)
        for i, kpi in enumerate(slide.kpis):
            fact = self.deck.fact(kpi.fact_id)
            x = MARGIN + i * (card_w + gap)
            self._rect(s, x, BODY_TOP, card_w, Inches(2.4), "panel")
            self._rect(s, x, BODY_TOP, Emu(57150), Inches(2.4), "accent")
            self._text(s, x + Inches(0.3), BODY_TOP + Inches(0.25), card_w - Inches(0.4), Inches(1.1),
                       fact.display if fact else "?", size=44, bold=True, color="primary")
            self._text(s, x + Inches(0.3), BODY_TOP + Inches(1.35), card_w - Inches(0.4), Inches(1.0), kpi.caption,
                       size=13)

    def _chart(self, s, slide: Slide, x, y, w, h):
        chart_spec = slide.chart
        data = CategoryChartData()
        data.categories = chart_spec.categories
        units = set()
        for series in chart_spec.series:
            values = []
            for fid in series.fact_ids:
                fact = self.deck.fact(fid)
                values.append(fact.value if fact else None)
                if fact:
                    units.add(fact.unit)
            data.add_series(series.name, values)

        kind = XL_CHART_TYPE.COLUMN_CLUSTERED if slide.kind == "bar_chart" else XL_CHART_TYPE.LINE_MARKERS
        chart = s.shapes.add_chart(kind, x, y, w, h, data).chart
        chart.font.size = Pt(12)
        chart.font.name = self.t.font
        chart.font.color.rgb = self.t.rgb("ink")
        multi = len(chart_spec.series) > 1
        chart.has_legend = multi
        if multi:
            chart.legend.position = XL_LEGEND_POSITION.TOP
            chart.legend.include_in_layout = False

        value_axis = chart.value_axis
        value_axis.visible = False
        value_axis.has_major_gridlines = False
        chart.category_axis.format.line.color.rgb = self.t.rgb("muted")
        chart.category_axis.tick_labels.font.size = Pt(12)

        number_format = '0"%"' if units == {"%"} else "#,##0.0" if self._has_decimals(chart_spec) else "#,##0"
        palette = ["primary", "muted", "accent"]
        plot = chart.plots[0]
        if slide.kind == "bar_chart":
            plot.gap_width = 60
            plot.overlap = -10 if multi else 0
        for i, series in enumerate(plot.series):
            colour = self.t.rgb(palette[i % len(palette)])
            if slide.kind == "bar_chart":
                series.format.fill.solid()
                series.format.fill.fore_color.rgb = colour
            else:
                series.format.line.color.rgb = colour
                series.format.line.width = Pt(2.5)
                series.smooth = False
            labels = series.data_labels
            labels.show_value = True
            labels.number_format = number_format
            labels.number_format_is_linked = False
            labels.font.size = Pt(12)
            labels.position = XL_LABEL_POSITION.OUTSIDE_END if slide.kind == "bar_chart" else XL_LABEL_POSITION.ABOVE

        if chart_spec.highlight in chart_spec.categories and slide.kind == "bar_chart" and not multi:
            point = plot.series[0].points[chart_spec.categories.index(chart_spec.highlight)]
            point.format.fill.solid()
            point.format.fill.fore_color.rgb = self.t.rgb("accent")

        unit = next(iter(units)) if len(units) == 1 else ""
        if unit and unit != "%":
            self._text(s, x, y - Inches(0.05), w, Inches(0.3), unit, size=11, color="muted")

    def _has_decimals(self, chart_spec) -> bool:
        return any(
            (f := self.deck.fact(fid)) is not None and f.value != int(f.value)
            for series in chart_spec.series for fid in series.fact_ids
        )

    def _facts_on(self, slide: Slide) -> List[Fact]:
        ids = list(slide.title_fact_ids) + [k.fact_id for k in slide.kpis]
        ids += [fid for b in slide.bullets for fid in b.fact_ids]
        if slide.chart:
            ids += [fid for series in slide.chart.series for fid in series.fact_ids]
        out = []
        for fid in dict.fromkeys(ids):
            fact = self.deck.fact(fid)
            if fact:
                out.append(fact)
                if fact.formula:  # a calculated number also credits the sources of its inputs
                    out += [f for f in (self.deck.fact(i) for i in inputs(fact.formula)) if f]
        return out

    def next_steps(self):
        if not self.deck.next_steps:
            return
        s = self._slide()
        self._header(s, "Next steps", None)
        rows = len(self.deck.next_steps) + 1
        table = s.shapes.add_table(rows, 3, MARGIN, BODY_TOP, W - 2 * MARGIN, Inches(0.5) * rows).table
        widths = [Inches(7.6), Inches(2.6), Inches(1.93)]
        for i, width in enumerate(widths):
            table.columns[i].width = width
        for c, head in enumerate(["Action", "Owner", "Timing"]):
            self._cell(table.cell(0, c), head, bold=True, fill="primary", color="panel")
        for r, step in enumerate(self.deck.next_steps, start=1):
            for c, value in enumerate([step.action, step.owner, step.timing]):
                self._cell(table.cell(r, c), value, fill="panel" if r % 2 == 0 else None)
        self._footer(s, [])

    def _cell(self, cell, text, bold=False, fill=None, color="ink"):
        cell.text = ""
        self._runs(cell.text_frame.paragraphs[0], text, 13, bold=bold, color=color)
        if fill:
            cell.fill.solid()
            cell.fill.fore_color.rgb = self.t.rgb(fill)
        else:
            cell.fill.background()

    def appendix(self):
        s = self._slide()
        self._header(s, "Appendix: sources", None)
        lines = [f"**{src.id}**  {src.title}  ({src.path})" for src in self.deck.sources]
        self._bullets(s, MARGIN, BODY_TOP + Inches(0.1), W - 2 * MARGIN, Inches(4.8), lines, size=13)
        self._footer(s, [])

    def build(self, out: Path) -> Path:
        self.cover()
        self.exec_summary()
        for slide in sorted(self.deck.slides, key=lambda sl: sl.section):
            self.content(slide)
        self.next_steps()
        self.appendix()
        out.parent.mkdir(parents=True, exist_ok=True)
        self.prs.save(out)
        return out


def render(deck: Deck, out: Path, theme: Theme) -> Path:
    return Renderer(deck, theme).build(out)
