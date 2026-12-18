"""Derive a FundProfile (declared status, commitments, name terms) from the documents."""
from __future__ import annotations

import re
from collections import Counter
from typing import Optional

from .lexicon import ARTICLE_PATTERNS, NAME_TERM_FAMILIES, PAI_PATTERNS
from .model import Document, FundProfile
from .template import answers, checkbox_no, strip_questions


def classify_name(fund_name: str) -> dict[str, list[str]]:
    """Map a fund name to ESMA term families. Longest terms matched first."""
    low = " " + re.sub(r"[^a-z0-9 ]", " ", fund_name.lower()) + " "
    hits: dict[str, list[str]] = {}
    for family, terms in NAME_TERM_FAMILIES.items():
        for term in sorted(terms, key=len, reverse=True):
            pattern = r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])"
            if re.search(pattern, low):
                hits.setdefault(family, []).append(term)
    # "responsible" alone is ESG-related per ESMA examples; keep under environmental family as ESMA groups
    # ESG/SRI abbreviations there. Avoid double counting "sustainable" as environmental.
    return hits


def detect_article(text: str) -> tuple[Optional[str], Counter]:
    """Weighted detection. Explicit 'Article N' statements count triple; template
    question headings are stripped first; 'does not have as its objective a
    sustainable investment' is discounted."""
    counts: Counter = Counter()
    low = strip_questions(text).lower()
    low = re.sub(r"does not have as its objective a sustainable investment", " ", low)
    low = re.sub(r"while it does not have as its objective", " ", low)
    for art, pats in ARTICLE_PATTERNS.items():
        for i, p in enumerate(pats):
            n = len(re.findall(p, low))
            counts[art] += n * (3 if i < 2 else 1)   # first two patterns are the explicit 'Article N' forms
    if not counts or max(counts.values()) == 0:
        return None, counts
    best = max(counts.items(), key=lambda kv: (kv[1], kv[0]))
    return best[0], counts


def detect_article_docs(docs: list[Document]) -> Optional[str]:
    """Prospectus and periodic documents govern; marketing is consulted only if they are silent."""
    primary = [d for d in docs if d.kind in ("prospectus", "periodic")]
    for group in (primary, docs):
        if not group:
            continue
        art, _ = detect_article("\n".join(d.text for d in group))
        if art:
            return art
    return None


_PCT = r"(\d{1,3}(?:[.,]\d+)?)\s?%"


def extract_min_si(text: str) -> Optional[float]:
    low = text.lower()
    pats = [
        r"minimum (?:proportion|share|percentage|commitment) of\s?" + _PCT + r"\s+(?:in|of)\s+sustainable investments?",
        r"minimum (?:proportion|share|percentage|commitment) of sustainable investments?[^.%]{0,80}?" + _PCT,
        r"minimum (?:proportion|share|percentage) of sustainable investments?[^.%]{0,120}?" + _PCT,
        r"(?:commits? to|will) (?:make|hold|invest)[^.%]{0,40}?(?:a minimum of|at least)\s?" + _PCT + r"[^.%]{0,40}?sustainable investments?",
        r"at least\s?" + _PCT + r"\s+(?:of its assets\s+)?in sustainable investments?",
        _PCT + r"\s+(?:minimum\s+)?(?:in\s+)?sustainable investments?",
    ]
    for p in pats:
        m = re.search(p, low)
        if m:
            return float(m.group(1).replace(",", "."))
    return None


def extract_min_taxonomy(text: str) -> Optional[float]:
    low = text.lower()
    pats = [
        r"minimum (?:proportion|share|percentage|extent) of[^.%]{0,80}?taxonomy[- ]aligned[^.%]{0,60}?" + _PCT,
        r"taxonomy[- ]aligned (?:investments?|activities)[^.%]{0,60}?(?:minimum|at least)[^.%]{0,20}?" + _PCT,
        r"(?:minimum|at least)\s?" + _PCT + r"[^.%]{0,60}?taxonomy[- ]aligned",
        r"does not commit to (?:a minimum|any) (?:proportion|share) of[^.]{0,40}taxonomy",
    ]
    for p in pats:
        m = re.search(p, low)
        if m:
            if "does not commit" in m.group(0):
                return 0.0
            return float(m.group(1).replace(",", "."))
    return None


def detect_pai_consideration(text: str) -> Optional[bool]:
    # 1. Template checkbox answer governs if present
    ans = answers(text).get("pai")
    if ans:
        box = checkbox_no(ans)
        if box is not None:
            return not box
    # 2. Otherwise count statements outside the question headings
    low = strip_questions(text).lower()
    no = len(re.findall(PAI_PATTERNS["considers_pai_no"], low))
    yes = len(re.findall(PAI_PATTERNS["considers_pai_yes"], low))
    if no == 0 and yes == 0:
        return None
    return yes > no


def extract_aligned_min(text: str) -> Optional[float]:
    """Minimum share of '#1 Aligned with E/S characteristics' (or 'sustainable' for Art. 9)."""
    low = text.lower()
    pats = [
        r"#\s?1\s+aligned with e/s characteristics[^%]{0,80}?" + _PCT,
        r"#\s?1\s+sustainable[^%]{0,80}?" + _PCT,
        r"(?:at least|minimum(?: of)?)\s?" + _PCT + r"[^.]{0,120}?(?:meet|attain|aligned with)[^.]{0,40}?(?:characteristics|objective)",
        r"(?:at least|minimum(?: of)?)\s?" + _PCT + r"\s+of (?:its|the fund'?s?) (?:net )?assets[^.]{0,80}?(?:characteristics|aligned|sustainable)",
    ]
    for p in pats:
        m = re.search(p, low, re.DOTALL)
        if m:
            return float(m.group(1).replace(",", "."))
    return None


def build_profile(fund_name: str, docs: list[Document], declared_article: Optional[str] = None) -> FundProfile:
    text = "\n".join(d.text for d in docs)
    low = text.lower()
    art = detect_article_docs(docs)
    profile = FundProfile(
        fund_name=fund_name,
        declared_article=declared_article or art,
        aligned_min_pct=extract_aligned_min(text),
        min_sustainable_investment_pct=extract_min_si(text),
        min_taxonomy_aligned_pct=extract_min_taxonomy(text),
        considers_pai=detect_pai_consideration(text),
        claims_fossil_free=bool(re.search(r"fossil[- ]?(fuel[- ])?free|free (of|from) fossil", low)),
        claims_impact=bool(re.search(r"\bimpact (fund|strategy|investing|objective)\b|positive,? measurable", low)) or "impact" in classify_name(fund_name),
        claims_net_zero=bool(re.search(r"net[- ]zero", low)),
        name_terms=classify_name(fund_name),
    )
    return profile
