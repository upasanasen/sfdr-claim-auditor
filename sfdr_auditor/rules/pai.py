"""Principal adverse impact consistency: narrative vs numbers vs EET fields."""
from __future__ import annotations

import re

import pandas as pd

from ..lexicon import PAI_PATTERNS, PAI_TABLE1
from ..model import Document, Finding, FundProfile
from ..template import strip_questions

RTS = "Commission Delegated Regulation (EU) 2022/1288"


def _num(v):
    try:
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return None
        s = str(v).replace("%", "").replace(",", ".").strip()
        return float(s)
    except (TypeError, ValueError):
        return None


def run(docs: list[Document], profile: FundProfile, eet: dict | None, portfolio_summary: dict | None) -> list[Finding]:
    out: list[Finding] = []
    text = strip_questions("\n".join(d.text for d in docs)).lower()
    eet = eet or {}
    ps = portfolio_summary or {}

    indicator_hits = {k: bool(re.search(p, text)) for k, p in PAI_PATTERNS.items() if k not in ("considers_pai_yes", "considers_pai_no")}
    n_ind = sum(indicator_hits.values())

    if profile.considers_pai is True and n_ind == 0:
        out.append(Finding(
            rule_id="PAI-CLAIM-NODATA", category="pai", severity="high",
            title="Product states it considers PAI, but no PAI indicator is named anywhere",
            detail="A product that considers PAI must say which Annex I indicators it uses and, in the periodic report, how they performed. A bare 'we consider PAI' is unsubstantiated.",
            basis=f"SFDR Art. 7(1)(a); {RTS} Annex II ('Does this financial product consider PAI? Yes: which') and Annex IV.",
            recommendation="List the indicators (Table 1 mandatory: " + "; ".join(PAI_TABLE1[:4]) + " …).",
        ))
    if profile.considers_pai is True and 0 < n_ind < 3:
        out.append(Finding(
            rule_id="PAI-THIN", category="pai", severity="medium",
            title=f"Only {n_ind} PAI indicator theme(s) referenced",
            detail="Found: " + ", ".join(k for k, v in indicator_hits.items() if v) + ". Consideration of PAI normally covers several Table 1 indicators plus at least one each from Tables 2 and 3.",
            basis=f"{RTS} Art. 6, Annex I.",
        ))
    if profile.considers_pai is None and profile.declared_article in ("8", "9"):
        out.append(Finding(
            rule_id="PAI-SILENT", category="pai", severity="medium",
            title="No statement on whether the product considers principal adverse impacts",
            detail="Article 7(2) requires a clear 'yes/no' with reasons at product level.",
            basis="SFDR Art. 7(2); " + RTS + " Annex II/III.",
        ))

    # fossil-free vs PAI 4
    pai_ff = _num(eet.get("pai_fossil_fuel"))
    if profile.claims_fossil_free and pai_ff is not None and pai_ff > 0:
        out.append(Finding(
            rule_id="PAI-FOSSILFREE-EET", category="pai", severity="high",
            title=f"'Fossil-free' claim vs EET PAI 4 (fossil fuel sector exposure) = {pai_ff:g}",
            detail="The EET reports a non-zero share of investments in companies active in the fossil fuel sector.",
            basis="PAI indicator 4, Annex I Table 1 of " + RTS + "; SFDR Art. 13(1).",
        ))

    # EET vs narrative
    if eet:
        eet_si = _num(eet.get("min_sustainable_investment"))
        if eet_si is not None and profile.min_sustainable_investment_pct is not None:
            # EET usually reports a fraction (0.2) or percent (20); accept both
            eet_si_pct = eet_si * 100 if eet_si <= 1 else eet_si
            if abs(eet_si_pct - profile.min_sustainable_investment_pct) > 1:
                out.append(Finding(
                    rule_id="PAI-EET-SI-MISMATCH", category="pai", severity="high",
                    title=f"Minimum sustainable investments: EET {eet_si_pct:g}% vs prospectus {profile.min_sustainable_investment_pct:g}%",
                    detail="Distributors and insurers rely on the EET figure for MiFID/IDD suitability; a mismatch with the prospectus is a direct inconsistency.",
                    basis="EET (FinDatEx) is the industry carrier of SFDR Art. 8/9 commitments to distributors; MiFID II Delegated Reg. 2017/565 Art. 54 sustainability preferences.",
                ))
        eet_pai = eet.get("considers_pai")
        if eet_pai is not None and profile.considers_pai is not None:
            eet_yes = str(eet_pai).strip().lower() in ("y", "yes", "true", "1")
            if eet_yes != profile.considers_pai:
                out.append(Finding(
                    rule_id="PAI-EET-CONSIDER-MISMATCH", category="pai", severity="high",
                    title=f"PAI consideration: EET says {'yes' if eet_yes else 'no'}, documents say {'yes' if profile.considers_pai else 'no'}",
                    basis="SFDR Art. 7; EET field on PAI consideration.",
                    detail="Both are investor-facing statements and must agree.",
                ))
        from ..ingest import eet_article
        ea = eet_article(eet)
        if ea and profile.declared_article and ea != profile.declared_article:
            out.append(Finding(
                rule_id="PAI-EET-ARTICLE-MISMATCH", category="pai", severity="high",
                title=f"SFDR product type: EET Article {ea} vs documents Article {profile.declared_article}",
                basis="SFDR Art. 6, 8, 9; EET SFDR product type field.",
                detail="Distributors classify the product from the EET; the prospectus governs. They must match.",
            ))

    # GHG numbers quoted without scope
    if re.search(r"\b(tco2e?|tonnes? of co2)", text) and not re.search(r"scope\s?[123]", text):
        out.append(Finding(
            rule_id="PAI-GHG-NOSCOPE", category="pai", severity="low",
            title="GHG figures quoted without Scope 1/2/3 breakdown",
            detail="PAI 1 requires Scope 1, Scope 2, Scope 3 and total; a single tCO2e figure is not comparable.",
            basis=f"{RTS} Annex I, Table 1, indicator 1.",
        ))
    return out
