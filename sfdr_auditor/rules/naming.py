"""ESMA fund-naming guideline checks (ESMA34-1592494965-657).

Applies to UCITS and AIFs using ESG or sustainability-related terms in their
names. New funds: from 21 November 2024. Existing funds: from 21 May 2025.
"""
from __future__ import annotations

import re

from ..lexicon import FAMILY_REQUIREMENTS
from ..model import Document, Finding, FundProfile

BASIS = "ESMA Guidelines on funds' names using ESG or sustainability-related terms (ESMA34-1592494965-657, 21 Aug 2024), paras 16 to 21."


def required_regime(name_terms: dict[str, list[str]]) -> dict:
    """Return the strictest combined requirement for the name (para. 20: strictest applies)."""
    families = [f for f in name_terms if f in FAMILY_REQUIREMENTS]
    if not families:
        return {}
    exclusions = "PAB" if any(FAMILY_REQUIREMENTS[f]["exclusions"] == "PAB" for f in families) else "CTB"
    # Para. 20: if transition is combined with an environmental term, CTB exclusions apply
    # (ESMA carved this out so transition funds can hold transitioning fossil exposure).
    if "transition" in families and set(families) <= {"transition", "environmental", "social", "governance"}:
        exclusions = "CTB"
    extras = [FAMILY_REQUIREMENTS[f]["extra"] for f in families if FAMILY_REQUIREMENTS[f]["extra"]]
    return {"families": families, "threshold_pct": 80.0, "exclusions": exclusions, "extras": extras}


def run(docs: list[Document], profile: FundProfile, portfolio_summary: dict | None = None) -> list[Finding]:
    out: list[Finding] = []
    regime = required_regime(profile.name_terms)
    if not regime:
        out.append(Finding(
            rule_id="NAM-NOTERMS", category="naming", severity="info",
            title="No ESG or sustainability-related term detected in the fund name",
            detail="The ESMA naming guidelines do not apply to the name itself. Marketing claims are still subject to the fair, clear and not misleading standard.",
            basis=BASIS,
        ))
        return out

    text = "\n".join(d.text for d in docs).lower()
    fams = ", ".join(regime["families"])
    terms = ", ".join(sorted({t for ts in profile.name_terms.values() for t in ts}))
    out.append(Finding(
        rule_id="NAM-SCOPE", category="naming", severity="info",
        title=f"Name falls under the ESMA naming guidelines (terms: {terms}; families: {fams})",
        detail=f"Required: at least {regime['threshold_pct']:g}% of investments used to meet the E/S characteristics or sustainable investment objective, {regime['exclusions']} exclusions"
               + (", plus: " + "; ".join(regime["extras"]) if regime["extras"] else "") + ".",
        basis=BASIS,
    ))

    # 80% threshold disclosed?
    aligned = profile.aligned_min_pct
    if aligned is None:
        out.append(Finding(
            rule_id="NAM-80PCT-MISSING", category="naming", severity="high",
            title="No minimum '#1 Aligned' investment commitment found in the disclosures",
            detail="Funds in scope must commit to invest at least 80% of investments to meet the environmental or social characteristics or the sustainable investment objective, and disclose it in the binding elements and asset allocation of the pre-contractual annex.",
            basis=BASIS + " Para. 16 to 18.",
            recommendation="Add the 80% commitment to the binding elements and to the asset allocation section (#1 Aligned with E/S characteristics).",
        ))
    elif aligned < regime["threshold_pct"]:
        out.append(Finding(
            rule_id="NAM-80PCT-LOW", category="naming", severity="high",
            title=f"Disclosed minimum aligned investments is {aligned:g}%, below the 80% required by the name",
            detail="The pre-contractual asset allocation commits to less than the 80% minimum that ESMA attaches to ESG or sustainability-related terms in a fund name.",
            evidence=f"#1 Aligned minimum: {aligned:g}%",
            basis=BASIS + " Para. 16 to 18.",
            recommendation="Raise the commitment to at least 80% or remove the term from the name.",
        ))

    # Exclusions disclosed?
    pab = re.search(r"paris[- ]aligned benchmark|\bpab\b|regulation \(eu\) 2020/1818|article 12\(1\)", text)
    ctb = re.search(r"climate transition benchmark|\bctb\b", text)
    coal = re.search(r"(coal|lignite)[^.]{0,60}1\s?%", text)
    if regime["exclusions"] == "PAB" and not (pab or coal):
        out.append(Finding(
            rule_id="NAM-PAB-MISSING", category="naming", severity="high",
            title="PAB exclusions not evidenced",
            detail="The name uses environmental, impact or sustainability-related terms, which require the exclusions of Art. 12(1)(a) to (g) of Delegated Regulation (EU) 2020/1818: controversial weapons, tobacco, UNGC/OECD violators, and revenue thresholds of 1% coal, 10% oil, 50% gas and 50% high-carbon power generation.",
            basis=BASIS + " Para. 16, 17, 19.",
            recommendation="State the PAB exclusion list in the investment strategy / binding elements, or change the name.",
        ))
    if regime["exclusions"] == "CTB" and not (pab or ctb or re.search(r"controversial weapons[^.]{0,80}tobacco|tobacco[^.]{0,80}controversial weapons", text)):
        out.append(Finding(
            rule_id="NAM-CTB-MISSING", category="naming", severity="medium",
            title="CTB exclusions not evidenced",
            detail="Social, governance or transition-related terms require at least the exclusions of Art. 12(1)(a) to (c) of Delegated Regulation (EU) 2020/1818: controversial weapons, tobacco, UNGC/OECD violators.",
            basis=BASIS + " Para. 18, 19.",
        ))

    # Sustainability terms: meaningful SI commitment
    if "sustainability" in regime["families"]:
        msi = profile.min_sustainable_investment_pct
        if msi is None:
            out.append(Finding(
                rule_id="NAM-SUST-NOSI", category="naming", severity="high",
                title="'Sustainable' in the name but no minimum sustainable-investment commitment found",
                detail="Sustainability-related terms require a commitment to invest meaningfully in sustainable investments as defined in Art. 2(17) SFDR. ESMA deliberately dropped a fixed 50% figure, but 'meaningfully' must be evidenced by a disclosed minimum.",
                basis=BASIS + " Para. 17(c).",
            ))
        elif msi < 30:
            out.append(Finding(
                rule_id="NAM-SUST-LOWSI", category="naming", severity="medium",
                title=f"'Sustainable' in the name with a {msi:g}% sustainable-investment commitment",
                detail="Whether this is 'meaningful' is a supervisory judgement; several NCAs have questioned commitments below roughly a third. Treat as a point to defend.",
                basis=BASIS + " Para. 17(c).",
            ))

    if "impact" in regime["families"] and not re.search(r"positive,? measurable|measurable (social|environmental) impact|impact (measurement|metrics|kpi)", text):
        out.append(Finding(
            rule_id="NAM-IMPACT-UNMEASURED", category="naming", severity="high",
            title="'Impact' in the name without a positive, measurable impact objective",
            detail="Impact-related terms require that investments are made with the objective to generate a positive, measurable social or environmental impact alongside a financial return.",
            basis=BASIS + " Para. 21.",
        ))

    if "transition" in regime["families"] and not re.search(r"(clear|credible) and measurable path|transition (plan|pathway|trajectory)|decarboni[sz]ation (target|pathway)", text):
        out.append(Finding(
            rule_id="NAM-TRANSITION-PATH", category="naming", severity="medium",
            title="'Transition' in the name without a disclosed measurable transition path",
            detail="Transition-related terms require that investments are on a clear and measurable path to social or environmental transition.",
            basis=BASIS + " Para. 21.",
        ))

    # Cross-check with portfolio if available
    ps = portfolio_summary or {}
    if ps.get("aligned_pct") is not None and ps["aligned_pct"] < regime["threshold_pct"]:
        out.append(Finding(
            rule_id="NAM-80PCT-BREACH", category="naming", severity="high",
            title=f"Holdings show {ps['aligned_pct']:.1f}% aligned investments, below the 80% naming threshold",
            detail="Computed from the 'esg_aligned' column of the uploaded holdings, on stated weights.",
            evidence=f"aligned weight {ps['aligned_pct']:.1f}% of {ps.get('total_weight', 0):.1f}% total",
            basis=BASIS + " Para. 16 to 18.",
            recommendation="Rebalance, rename, or correct the alignment tagging.",
        ))
    breaches = ps.get("exclusion_breaches", {}).get(regime["exclusions"], [])
    if breaches:
        w = sum(b["weight"] for b in breaches)
        names = "; ".join(f"{b['name']} ({b['reason']}, {b['weight']:.2f}%)" for b in breaches[:8])
        out.append(Finding(
            rule_id=f"NAM-{regime['exclusions']}-BREACH", category="naming", severity="high",
            title=f"{len(breaches)} holding(s) ({w:.2f}% of NAV) breach the {regime['exclusions']} exclusions required by the name",
            detail="Exclusions under the naming guidelines are not 'best efforts'; a single breaching holding is a breach, though ESMA accepts passive breaches to be corrected in the investors' best interest.",
            evidence=names,
            basis=BASIS + " Para. 16 to 19; Delegated Regulation (EU) 2020/1818 Art. 12(1).",
        ))
    return out
