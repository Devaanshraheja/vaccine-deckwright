"""Command line: build, check and render decks.

    deckwright build  --brief "..." --sources research/ --out out/
    deckwright check  out/deck.json
    deckwright render out/deck.json --theme teal
"""
from __future__ import annotations

import argparse
import sys
import textwrap
from pathlib import Path
from typing import Optional

from . import checks, render_pptx, render_xlsx, theme
from .agent import DeckAgent, load, save
from .llm import LLM, LLMError
from .schema import Deck, Storyline
from .sources import load_sources


def show_storyline(s: Storyline) -> None:
    print(f"\n{s.deck_title}  (for: {s.audience})")
    print(textwrap.fill(f"Governing thought: {s.governing_thought}", 100))
    for i, point in enumerate(s.exec_summary, start=1):
        print(f"\n {i}. {point}")
        for slide in (sl for sl in s.slides if sl.section == i):
            print(f"      [{slide.kind:<10}] {slide.title}")
    print()


def interactive_approver(storyline: Storyline) -> Optional[str]:
    show_storyline(storyline)
    answer = input("Approve this storyline? [y = build it / anything else = your feedback]: ").strip()
    return None if answer.lower() in ("y", "yes", "") else answer


def render_all(deck: Deck, spec: Path, theme_name: str) -> None:
    t = theme.get(theme_name)
    pptx = render_pptx.render(deck, spec.with_suffix(".pptx"), t)
    xlsx = render_xlsx.render(deck, spec.with_name(spec.stem + "-sources.xlsx"), t)
    print(f"Deck:     {pptx}\nSources:  {xlsx}")


def cmd_build(args) -> int:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    spec = out / f"{args.name}.json"
    brief = Path(args.brief[1:]).read_text(encoding="utf-8") if args.brief.startswith("@") else args.brief
    sources = load_sources(Path(args.sources), relative_to=out)
    print(f"Loaded {len(sources)} source file(s): " + ", ".join(f"{s.id} {s.title}" for s in sources))

    llm = LLM(model=args.model, effort=args.effort) if args.model else LLM(effort=args.effort)
    agent = DeckAgent(llm)
    approver = (lambda s: (show_storyline(s), None)[1]) if args.yes else interactive_approver
    try:
        deck = agent.run(brief, sources, out, approver)
    except LLMError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    save(deck, spec)
    print(f"Spec:     {spec}")
    render_all(deck, spec, args.theme)
    print(f"Tokens:   {llm.usage['input_tokens']:,} in · {llm.usage['output_tokens']:,} out")
    return 0


def cmd_check(args) -> int:
    spec = Path(args.spec)
    deck = load(spec)
    issues = checks.check(deck, spec.parent)
    for issue in issues:
        print(issue)
    print(checks.summary(issues, deck))
    return 1 if any(i.level == "fail" for i in issues) else 0


def cmd_render(args) -> int:
    spec = Path(args.spec)
    deck = load(spec)
    issues = checks.check(deck, spec.parent)
    fails = [i for i in issues if i.level == "fail"]
    if fails and not args.force:
        for issue in fails:
            print(issue)
        print("Not rendering: fix the failures above, or pass --force.", file=sys.stderr)
        return 1
    render_all(deck, spec, args.theme)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="deckwright", description="Vaccine DeckWright: evidence-checked decision decks")
    sub = ap.add_subparsers(dest="command", required=True)

    b = sub.add_parser("build", help="research files + brief -> checked deck")
    b.add_argument("--brief", required=True, help="the decision to support, or @file.md")
    b.add_argument("--sources", required=True, help="folder of .md / .txt / .csv research files")
    b.add_argument("--out", default="out", help="output folder (default: out)")
    b.add_argument("--name", default="deck", help="file name stem (default: deck)")
    b.add_argument("--theme", default="teal", choices=sorted(theme.THEMES))
    b.add_argument("--model", default=None, help="Claude model id (default: claude-opus-5-5)")
    b.add_argument("--effort", default="high", choices=["low", "medium", "high", "xhigh", "max"])
    b.add_argument("--yes", action="store_true", help="approve the storyline without asking")
    b.set_defaults(func=cmd_build)

    c = sub.add_parser("check", help="run the evidence checks on a deck spec")
    c.add_argument("spec")
    c.set_defaults(func=cmd_check)

    r = sub.add_parser("render", help="render a deck spec to .pptx and -sources.xlsx")
    r.add_argument("spec")
    r.add_argument("--theme", default="teal", choices=sorted(theme.THEMES))
    r.add_argument("--force", action="store_true", help="render even if checks fail")
    r.set_defaults(func=cmd_render)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
