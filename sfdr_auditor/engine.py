"""Audit orchestration."""
from __future__ import annotations

from typing import Optional

import pandas as pd

from .model import AuditResult, Document
from .profile import build_profile
from .rules import claims, dnsh, naming, pai, portfolio, sfdr2


def run_audit(
    fund_name: str,
    docs: list[Document],
    holdings: Optional[pd.DataFrame] = None,
    eet_values: Optional[dict] = None,
    declared_article: Optional[str] = None,
    include_sfdr2: bool = True,
) -> AuditResult:
    profile = build_profile(fund_name, docs, declared_article=declared_article)

    # If the documents are silent, fall back to the EET for article / commitments
    if eet_values:
        from .ingest import eet_article
        if profile.declared_article is None:
            profile.declared_article = eet_article(eet_values)
        if profile.min_sustainable_investment_pct is None and eet_values.get("min_sustainable_investment") is not None:
            try:
                v = float(str(eet_values["min_sustainable_investment"]).replace("%", "").replace(",", "."))
                profile.min_sustainable_investment_pct = v * 100 if v <= 1 else v
            except ValueError:
                pass

    psummary: dict = {}
    findings = []
    if holdings is not None and not holdings.empty:
        psummary = portfolio.summarise(holdings)
        findings += portfolio.run(holdings, profile, psummary)

    findings += claims.run(docs, profile)
    findings += naming.run(docs, profile, psummary)
    findings += dnsh.run(docs, profile)
    findings += pai.run(docs, profile, eet_values, psummary)
    if include_sfdr2:
        findings += sfdr2.run(docs, profile, psummary)

    # de-duplicate on rule_id + evidence
    seen = set()
    unique = []
    for f in findings:
        key = (f.rule_id, f.evidence[:120], f.title)
        if key in seen:
            continue
        seen.add(key)
        unique.append(f)
    return AuditResult(profile=profile, findings=unique, portfolio_summary=psummary, pai_summary=eet_values or {})
