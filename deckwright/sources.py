"""Load the research files a deck is built from."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Dict, List

from .schema import Source

SUPPORTED = {".md", ".txt", ".csv"}


def load_sources(folder: Path, relative_to: Path | None = None) -> List[Source]:
    """Give every supported file in ``folder`` an id (S1, S2, ...)."""
    files = sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED)
    if not files:
        raise FileNotFoundError(f"No .md, .txt or .csv files in {folder}")
    base = relative_to or folder
    out = []
    for i, path in enumerate(files, start=1):
        out.append(Source(id=f"S{i}", title=_title(path), path=_rel(path, base)))
    return out


def _title(path: Path) -> str:
    """A markdown/text file's first line; a CSV's file name ('02_channel_doses' -> 'Channel doses')."""
    stem = re.sub(r"^\d+[_\-\s]*", "", path.stem).replace("_", " ").replace("-", " ").strip() or path.stem
    if path.suffix.lower() == ".csv":
        return stem[:1].upper() + stem[1:]
    lines = path.read_text(encoding="utf-8").strip().splitlines()
    return (lines[0].lstrip("# ").strip() if lines else "") or stem


def read_texts(sources: List[Source], base: Path) -> Dict[str, str]:
    return {s.id: (base / s.path).read_text(encoding="utf-8") for s in sources}


def normalise(text: str) -> str:
    """Compare quotes without caring about whitespace, case or curly quotes."""
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", text).strip().lower()


def _rel(path: Path, base: Path) -> str:
    return Path(os.path.relpath(path.resolve(), base.resolve())).as_posix()
