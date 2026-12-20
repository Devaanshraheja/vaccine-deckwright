"""Data model for a deck.

The whole pipeline passes one object around: a ``Deck``. The LLM fills in a
``DeckDraft`` (everything except the source files, which the loader owns), and
the checker and renderers read the finished ``Deck``.

Every number shown on a slide is a ``Fact``. A fact is either *sourced* (it
carries a verbatim quote from one of the input files) or *derived* (it carries
a formula over other facts). Nothing else may put a number on a slide.
"""
from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field

SlideKind = Literal["bullets", "bar_chart", "line_chart", "kpi"]


# ---------------------------------------------------------------- storyline


class SlidePlan(BaseModel):
    """One planned slide: the claim it makes and how it will show it."""

    section: int = Field(description="1-based index of the executive-summary point this slide supports")
    title: str = Field(description="Action title: a full-sentence judgment, at most 25 words, no trailing period")
    kind: SlideKind
    evidence_needed: str = Field(description="What data from the sources this slide needs to prove its title")


class Storyline(BaseModel):
    """The argument, agreed before any data work starts."""

    deck_title: str
    audience: str
    governing_thought: str = Field(description="One sentence that answers the decision the deck supports")
    exec_summary: List[str] = Field(description="3-5 so-what sentences; each one becomes a section")
    slides: List[SlidePlan]


# ---------------------------------------------------------------- evidence


class Source(BaseModel):
    id: str
    title: str
    path: str = Field(description="File path, relative to the deck spec")


class Fact(BaseModel):
    id: str = Field(description="Short id such as F1, F2")
    label: str = Field(description="What the number measures, e.g. 'Adults 65+ vaccinated against RSV, 2025'")
    value: float
    display: str = Field(description="How it is written on the slide, e.g. '38%' or '$1.2B'")
    unit: str = Field(description="e.g. '%', 'USD M', 'doses', 'pp'")
    source_id: Optional[str] = Field(default=None, description="Id of the source file; null for derived facts")
    quote: Optional[str] = Field(default=None, description="Verbatim excerpt from the source that contains the value")
    formula: Optional[str] = Field(
        default=None,
        description="For derived facts only: arithmetic over other fact ids, e.g. '(F2 - F1) / F1 * 100'",
    )


# ---------------------------------------------------------------- slides


class Bullet(BaseModel):
    text: str
    fact_ids: List[str] = Field(default_factory=list, description="Facts behind every number in the text")


class Series(BaseModel):
    name: str
    fact_ids: List[str] = Field(description="One fact per category, in category order")


class Chart(BaseModel):
    categories: List[str]
    series: List[Series]
    highlight: Optional[str] = Field(default=None, description="Category the title is about, drawn in the accent colour")


class Kpi(BaseModel):
    fact_id: str
    caption: str


class Slide(BaseModel):
    id: str
    section: int
    title: str
    kind: SlideKind
    chart: Optional[Chart] = None
    kpis: List[Kpi] = Field(default_factory=list)
    bullets: List[Bullet] = Field(default_factory=list, description="Takeaways; beside the chart, or the body of a bullets slide")
    title_fact_ids: List[str] = Field(default_factory=list, description="Facts behind every number in the title")


class NextStep(BaseModel):
    action: str
    owner: str
    timing: str


class DeckDraft(BaseModel):
    """What the model writes."""

    title: str
    subtitle: str
    governing_thought: str
    exec_summary: List[str]
    slides: List[Slide]
    facts: List[Fact]
    next_steps: List[NextStep]


class Deck(DeckDraft):
    """A complete deck: the draft plus the source files it was built from."""

    sources: List[Source]

    def fact(self, fact_id: str) -> Optional[Fact]:
        return next((f for f in self.facts if f.id == fact_id), None)

    def source(self, source_id: str) -> Optional[Source]:
        return next((s for s in self.sources if s.id == source_id), None)
