"""Forward-looking checks against the SFDR 2.0 provisional political agreement.

Status (verified 18 Dec 2026): Commission proposal 20 Nov 2025; Council mandate
24 Jun 2026; Parliament mandate 5 Oct 2026; provisional agreement between
Council and Parliament 19 Nov 2026. Formal adoption and OJ publication are
pending; application is two years after entry into force, so not before 2029.
Figures below come from the Council press release and law-firm summaries of
the agreement (Norton Rose Fulbright, Loyens & Loeff, Arendt, Ogier). Points
still unconfirmed in the agreed text are labelled as such.
"""
from __future__ import annotations

import re

from ..model import Document, Finding, FundProfile
from ..template import strip_questions

BASIS = "SFDR 2.0 provisional agreement (Council/Parliament, 19 Nov 2026), building on COM(2025) proposal of 20 Nov 2025. Not yet in force."

THRESHOLD = 70.0


def likely_category(profile: FundProfile, text: str) -> str:
    """Rough mapping of a current product to the future category a reader would expect."""
    if profile.declared_article == "9":
        return "Sustainable"
    if "transition" in profile.name_terms or re.search(r"\btransition (fund|strategy)\b", text):
        return "Transition"
    if profile.declared_article == "8":
        return "ESG Basics"
    return "Non-categorised"


def run(docs: list[Document], profile: FundProfile, portfolio_summary: dict | None) -> list[Finding]:
    out: list[Finding] = []
    text = strip_questions("\n".join(d.text for d in docs)).lower()
    ps = portfolio_summary or {}
    cat = likely_category(profile, text)
    terms = sorted({t for ts in profile.name_terms.values() for t in ts})

    out.append(Finding(
        rule_id="S2-CATEGORY", category="sfdr2", severity="info", forward_looking=True,
        title=f"Indicative SFDR 2.0 category: {cat}",
        detail="All three categories (Sustainable, Transition, ESG Basics) require at least 70% of investments aligned with the category's strategy, tiered minimum exclusions and category-specific PAI disclosure. ESG claims in names and marketing are reserved for categorised products.",
        basis=BASIS,
    ))

    if cat == "Non-categorised" and (terms or re.search(r"\b(esg|sustainab|green|responsible|climate)\b", text)):
        out.append(Finding(
            rule_id="S2-NONCAT-CLAIMS", category="sfdr2", severity="high", forward_looking=True,
            title="Product would be non-categorised yet uses ESG terms in name or text",
            detail="Non-categorised products may include only limited, neutral sustainability information in pre-contractual disclosures; not in the name, not in marketing, not as a central element, and not in the PRIIPs/UCITS KID. A disclaimer that the product 'does not meet the minimum criteria to qualify as a sustainability-related financial product' is foreseen (Council wording).",
            basis=BASIS,
            recommendation="Plan either to categorise (meet 70% + exclusions) or to strip ESG terms from name and marketing before application.",
        ))

    if ps.get("aligned_pct") is not None and ps["aligned_pct"] < THRESHOLD:
        out.append(Finding(
            rule_id="S2-70PCT", category="sfdr2", severity="high", forward_looking=True,
            title=f"Aligned holdings {ps['aligned_pct']:.1f}% are below the 70% SFDR 2.0 threshold",
            detail="The Council text foresees a phase-in build-up period capped at three years; the agreed length is unconfirmed.",
            basis=BASIS,
        ))

    if "impact" in profile.name_terms and cat not in ("Sustainable", "Transition"):
        out.append(Finding(
            rule_id="S2-IMPACT", category="sfdr2", severity="high", forward_looking=True,
            title="'Impact' in the name is reserved for Sustainable or Transition products meeting the impact definition",
            basis=BASIS,
            detail="The impact definition requires a pre-defined, positive and measurable social or environmental impact.",
        ))

    # Exclusions per category
    pab_breaches = ps.get("exclusion_breaches", {}).get("PAB", [])
    ctb_breaches = ps.get("exclusion_breaches", {}).get("CTB", [])
    coal_breaches = [b for b in pab_breaches if "coal" in b["reason"].lower()]
    if cat == "Sustainable" and pab_breaches:
        out.append(Finding(
            rule_id="S2-SUST-EXCL", category="sfdr2", severity="high", forward_looking=True,
            title=f"Sustainable category: {len(pab_breaches)} holding(s) breach the full PAB exclusions",
            detail="Sustainable products apply the full PAB exclusions (1% coal/lignite, 10% oil, 50% gas, 50% high-carbon power, controversial weapons, tobacco, UNGC/OECD violators) and exclude developers of new fossil fuel projects.",
            evidence="; ".join(f"{b['name']} ({b['reason']})" for b in pab_breaches[:6]),
            basis=BASIS,
        ))
    if cat == "ESG Basics" and (ctb_breaches or coal_breaches):
        out.append(Finding(
            rule_id="S2-BASICS-EXCL", category="sfdr2", severity="medium", forward_looking=True,
            title=f"ESG Basics category: {len(ctb_breaches) + len(coal_breaches)} holding(s) breach CTB exclusions plus the coal/lignite revenue exclusion",
            detail="ESG Basics applies CTB exclusions (controversial weapons, tobacco, UNGC/OECD violators) plus the hard coal and lignite revenue exclusion, with no Taxonomy safe harbour.",
            evidence="; ".join(f"{b['name']} ({b['reason']})" for b in (ctb_breaches + coal_breaches)[:6]),
            basis=BASIS,
        ))

    # PAI per category
    if cat == "Sustainable" and not re.search(r"ghg|greenhouse", text):
        out.append(Finding(
            rule_id="S2-SUST-PAI", category="sfdr2", severity="medium", forward_looking=True,
            title="Sustainable category: GHG emissions and biodiversity PAI disclosure will be mandatory; GHG not evidenced",
            basis=BASIS, detail="Agreed text makes GHG emissions and biodiversity damage indicators mandatory for Sustainable products.",
        ))
    if cat == "Transition" and not (re.search(r"ghg|greenhouse", text) and re.search(r"fossil", text)):
        out.append(Finding(
            rule_id="S2-TRANS-PAI", category="sfdr2", severity="medium", forward_looking=True,
            title="Transition category: two indicators on fossil fuel use and GHG emissions will be mandatory; not both evidenced",
            basis=BASIS, detail="Transition products must report at least two PAI indicators covering fossil fuel use and GHG emissions.",
        ))
    if cat == "ESG Basics" and not re.search(r"fossil", text):
        out.append(Finding(
            rule_id="S2-BASICS-PAI", category="sfdr2", severity="low", forward_looking=True,
            title="ESG Basics category: fossil fuel exposure disclosure will be required; not evidenced",
            basis=BASIS, detail="The agreement requires ESG Basics products to disclose fossil fuel exposure.",
        ))
    return out
