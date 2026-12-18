from __future__ import annotations

import re
from typing import Iterator

from ..model import Document

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])|\n{2,}")


def sentences(doc: Document) -> Iterator[tuple[str, int]]:
    """Yield (sentence, start_offset) pairs."""
    pos = 0
    for part in _SENT_SPLIT.split(doc.text):
        if part is None:
            continue
        start = doc.text.find(part, pos)
        if start < 0:
            start = pos
        pos = start + len(part)
        s = part.strip()
        if len(s) > 15:
            yield s, start


def snippet(s: str, limit: int = 240) -> str:
    s = " ".join(s.split())
    return s if len(s) <= limit else s[: limit - 1] + "…"
