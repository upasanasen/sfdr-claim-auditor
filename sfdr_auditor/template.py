"""Helpers for the Annex II/III/IV/V templates of Delegated Regulation (EU) 2022/1288.

The templates are mandatory in form, so the same question headings appear in
every compliant document. Headings must be removed before pattern counting
(otherwise 'Does this financial product have a sustainable investment
objective?' reads as an Article 9 claim) and answers must be evaluated on
their own.
"""
from __future__ import annotations

import re

# Ordered list of recognisable question stems (lower-case). Each entry: (key, regex)
QUESTIONS: list[tuple[str, str]] = [
    ("si_objective", r"does this financial product have a sustainable investment objective\??"),
    ("characteristics", r"what environmental and/or social characteristics are promoted by this financial product\??"),
    ("indicators", r"what sustainability indicators are used to measure[^?]*\??"),
    ("si_objectives", r"what are the objectives of the sustainable investments[^?]*\??"),
    ("dnsh", r"how do(?:es)? the sustainable investments?[^?]*not cause significant harm[^?]*\??"),
    ("dnsh_pai", r"how have the indicators for adverse impacts on sustainability factors been taken into account\??"),
    ("dnsh_oecd", r"how are the sustainable investments aligned with the oecd guidelines[^?]*\??"),
    ("pai", r"does this financial product consider principal adverse impacts on sustainability factors\??"),
    ("strategy", r"what investment strategy does this financial product follow\??"),
    ("binding", r"what are the binding elements of the investment strategy[^?]*\??"),
    ("committed_rate", r"what is the committed minimum rate to reduce the scope of the investments[^?]*\??"),
    ("governance", r"what is the policy to assess good governance practices of the investee companies\??"),
    ("allocation", r"what is the asset allocation planned for this financial product\??"),
    ("derivatives", r"how does the use of derivatives attain[^?]*\??"),
    ("taxonomy", r"to what minimum extent are sustainable investments with an environmental objective aligned with the eu taxonomy\??"),
    ("other", r"what investments are included under .{0,5}#2 other.{0,80}\??"),
    ("website", r"where can i find more product specific information online\??"),
]

_Q_RE = [(k, re.compile(p, re.IGNORECASE | re.DOTALL)) for k, p in QUESTIONS]


def strip_questions(text: str) -> str:
    out = text
    for _, rx in _Q_RE:
        out = rx.sub(" ", out)
    return out


def answers(text: str) -> dict[str, str]:
    """Return {question_key: answer_text} for every template question found."""
    hits = []
    for key, rx in _Q_RE:
        for m in rx.finditer(text):
            hits.append((m.start(), m.end(), key))
    hits.sort()
    res: dict[str, str] = {}
    for i, (s, e, key) in enumerate(hits):
        nxt = hits[i + 1][0] if i + 1 < len(hits) else min(len(text), e + 1500)
        ans = text[e:nxt].strip()
        # keep the first answer per key
        res.setdefault(key, ans)
    return res


def checkbox_no(answer: str) -> bool | None:
    """Interpret '[X] No / [ ] Yes' style boxes. Returns True if 'No' is ticked."""
    low = answer[:300].lower()
    yes = re.search(r"\[\s?[x✓✔]\s?\]\s?yes|☒\s?yes|\byes\s?☒", low)
    no = re.search(r"\[\s?[x✓✔]\s?\]\s?no|☒\s?no|\bno\s?☒|\bno,\s", low)
    if no and not yes:
        return True
    if yes and not no:
        return False
    return None
