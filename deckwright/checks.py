"""Deterministic quality gate for a deck.

These checks run before anything is rendered and again after every revision
the model makes. They are the reason the agent can be trusted with numbers:
a fact passes only if its quote is really in the source file, its value is
really in its quote, and every number in the slide text is backed by a fact.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Literal, Optional

from . import formula as fx
from .schema import Deck, Fact, Slide
from .sources import normalise, read_texts

MAX_TITLE_WORDS = 25
NUMBER = re.compile(r"(?<![A-Za-z\d])\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![A-Za-z\d])\d+(?:\.\d+)?")


@dataclass
class Issue:
    level: Literal["fail", "warn"]
    code: str
    where: str
    message: str

    def __str__(self) -> str:
        return f"[{self.level.upper()}] {self.code:<5} {self.where:<10} {self.message}"


AGE_BAND = re.compile(r"\b\d{1,3}\s*(?:\+|[-\u2013]\s*\d{1,3}\b)")


def numbers_in(text: str) -> List[float]:
    """Numbers written in text that need a source.

    Skipped: years (1900-2100), ids like F12 or Q3, and population labels such
    as "65+" or "50-64", which name a group rather than measure anything.
    """
    text = AGE_BAND.sub(" ", text)
    found = []
    for raw in NUMBER.findall(text):
        value = float(raw.replace(",", ""))
        if raw.isdigit() and len(raw) == 4 and 1900 <= value <= 2100:
            continue
        found.append(value)
    return found


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= max(0.005, 0.01 * max(abs(a), abs(b)))


def _fact_numbers(fact: Fact) -> List[float]:
    return [abs(fact.value)] + numbers_in(fact.display)


def check(deck: Deck, base: Path) -> List[Issue]:
    issues: List[Issue] = []
    texts = read_texts(deck.sources, base)
    facts: Dict[str, Fact] = {}

    # ---------------------------------------------------------------- deck-level
    if not 3 <= len(deck.exec_summary) <= 5:
        issues.append(Issue("fail", "D1", "exec", f"executive summary has {len(deck.exec_summary)} points (need 3-5)"))
    sections = {s.section for s in deck.slides}
    for i in range(1, len(deck.exec_summary) + 1):
        if i not in sections:
            issues.append(Issue("fail", "D2", "exec", f"summary point {i} has no slide proving it"))
    if not deck.next_steps:
        issues.append(Issue("warn", "D3", "deck", "no next steps"))
    every_number = [n for f in deck.facts for n in _fact_numbers(f)]
    for where, text in [("governing", deck.governing_thought)] + [
        (f"exec {i}", t) for i, t in enumerate(deck.exec_summary, start=1)
    ] + [(f"step {i}", n.action) for i, n in enumerate(deck.next_steps, start=1)]:
        missing = [n for n in numbers_in(text) if not any(_close(n, a) for a in every_number)]
        if missing:
            shown = ", ".join(f"{n:g}" for n in missing)
            issues.append(Issue("fail", "N2", where, f"number(s) {shown} match no fact in the deck"))

    # ---------------------------------------------------------------- facts
    for fact in deck.facts:
        if fact.id in facts:
            issues.append(Issue("fail", "F1", fact.id, "duplicate fact id"))
        facts[fact.id] = fact

    values = {f.id: f.value for f in deck.facts}
    for fact in deck.facts:
        issues.extend(_check_fact(fact, deck, texts, values))

    # ---------------------------------------------------------------- slides
    used: set = set()
    for slide in deck.slides:
        issues.extend(_check_slide(slide, deck, facts, used))
    for fid in sorted(set(facts) - used - _formula_inputs(deck.facts)):
        issues.append(Issue("warn", "F6", fid, "fact is never shown on a slide"))
    return issues


def _formula_inputs(facts: Iterable[Fact]) -> set:
    return {i for f in facts if f.formula for i in fx.inputs(f.formula)}


def _check_fact(fact: Fact, deck: Deck, texts: Dict[str, str], values: Dict[str, float]) -> List[Issue]:
    out: List[Issue] = []
    if fact.formula:
        try:
            result = fx.evaluate(fact.formula, values)
        except fx.FormulaError as exc:
            return [Issue("fail", "F2", fact.id, str(exc))]
        if not _close(result, fact.value):
            out.append(Issue("fail", "F2", fact.id, f"formula gives {result:.4g}, fact says {fact.value:g}"))
        return out

    if not fact.source_id or deck.source(fact.source_id) is None:
        return [Issue("fail", "F3", fact.id, f"no valid source (got '{fact.source_id}')")]
    if not fact.quote:
        return [Issue("fail", "F4", fact.id, "sourced fact has no quote")]
    if normalise(fact.quote) not in normalise(texts[fact.source_id]):
        out.append(Issue("fail", "F4", fact.id, f"quote not found word-for-word in {fact.source_id}"))
    # A CSV row such as "2025-Q4,520,310,60" is read both as written and split on commas.
    quoted = numbers_in(fact.quote) + numbers_in(fact.quote.replace(",", " "))
    if not any(_close(n, q) for n in _fact_numbers(fact) for q in quoted):
        out.append(Issue("fail", "F5", fact.id, f"value {fact.display} does not appear in its quote"))
    return out


def _check_slide(slide: Slide, deck: Deck, facts: Dict[str, Fact], used: set) -> List[Issue]:
    out: List[Issue] = []
    where = slide.id

    words = len(slide.title.split())
    if words > MAX_TITLE_WORDS:
        out.append(Issue("fail", "T1", where, f"title has {words} words (max {MAX_TITLE_WORDS})"))
    if slide.title.rstrip().endswith("."):
        out.append(Issue("warn", "T2", where, "action titles do not end with a period"))
    if not 1 <= slide.section <= len(deck.exec_summary):
        out.append(Issue("fail", "D2", where, f"section {slide.section} is not an exec-summary point"))

    def need(ids: Iterable[str], context: str) -> List[Fact]:
        found = []
        for fid in ids:
            used.add(fid)
            if fid in facts:
                found.append(facts[fid])
            else:
                out.append(Issue("fail", "S1", where, f"{context} cites unknown fact '{fid}'"))
        return found

    out.extend(_numbers_backed(slide.title, need(slide.title_fact_ids, "title"), where, "title"))
    for i, bullet in enumerate(slide.bullets, start=1):
        out.extend(_numbers_backed(bullet.text, need(bullet.fact_ids, f"bullet {i}"), where, f"bullet {i}"))

    if slide.kind in ("bar_chart", "line_chart"):
        if not slide.chart or not slide.chart.series:
            out.append(Issue("fail", "S2", where, f"{slide.kind} slide has no chart data"))
        else:
            for series in slide.chart.series:
                need(series.fact_ids, f"series '{series.name}'")
                if len(series.fact_ids) != len(slide.chart.categories):
                    out.append(Issue("fail", "S2", where,
                                     f"series '{series.name}' has {len(series.fact_ids)} values for "
                                     f"{len(slide.chart.categories)} categories"))
            if slide.chart.highlight and slide.chart.highlight not in slide.chart.categories:
                out.append(Issue("warn", "S3", where, f"highlight '{slide.chart.highlight}' is not a category"))
    if slide.kind == "kpi":
        if not 1 <= len(slide.kpis) <= 4:
            out.append(Issue("fail", "S2", where, f"kpi slide needs 1-4 numbers, has {len(slide.kpis)}"))
        need([k.fact_id for k in slide.kpis], "kpi")
    if slide.kind == "bullets" and not slide.bullets:
        out.append(Issue("fail", "S2", where, "bullets slide has no bullets"))
    if len(slide.bullets) > 5:
        out.append(Issue("warn", "S4", where, f"{len(slide.bullets)} bullets; keep it to 5 or fewer"))
    return out


def _numbers_backed(text: str, cited: List[Fact], where: str, what: str) -> List[Issue]:
    allowed = [n for f in cited for n in _fact_numbers(f)]
    missing = [n for n in numbers_in(text) if not any(_close(n, a) for a in allowed)]
    if not missing:
        return []
    shown = ", ".join(f"{n:g}" for n in missing)
    return [Issue("fail", "N1", where, f"{what}: number(s) {shown} not backed by a cited fact")]


def summary(issues: List[Issue], deck: Optional[Deck] = None) -> str:
    fails = sum(i.level == "fail" for i in issues)
    warns = sum(i.level == "warn" for i in issues)
    head = ""
    if deck is not None:
        head = f"{len(deck.slides)} slides · {len(deck.facts)} facts · {len(deck.sources)} sources · "
    return f"{head}{fails} fail · {warns} warn"
