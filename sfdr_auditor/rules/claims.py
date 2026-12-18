"""Claim-language rules: overstated, absolute and vague sustainability claims,
and consistency between claims and the declared Article 6/8/9 status."""
from __future__ import annotations

import re

from ..lexicon import ABSOLUTE_CLAIM_PATTERNS, SUBSTANTIATION_PATTERNS, VAGUE_TERMS
from ..model import Document, Finding, FundProfile
from ..template import strip_questions
from ._util import sentences, snippet

BASIS_FAIR_CLEAR = "SFDR Art. 13(1): marketing communications must not contradict the information disclosed under SFDR. UCITS Dir. Art. 77 / AIFMD Art. 23 / MiFID II Art. 24(3): information must be fair, clear and not misleading."
BASIS_GREENWASHING = "ESMA Final Report on Greenwashing (ESMA36-287652198-2699, June 2024): misleading claims include unsubstantiated, exaggerated, selective or vague statements."

_ABS_SEVERITY = {
    "absolute_percentage": "high", "absolute_adverb": "high", "absolute_scope": "high",
    "zero_claim": "high", "no_harm_claim": "high", "neutrality_claim": "medium",
    "net_zero_without_target": "medium", "guarantee_claim": "high", "fossil_free_claim": "medium",
    "superlative_claim": "medium", "hyperbole": "low",
}
_ABS_TITLE = {
    "absolute_percentage": "Absolute percentage claim",
    "absolute_adverb": "Unqualified absolute claim",
    "absolute_scope": "Whole-portfolio claim",
    "zero_claim": "Zero-impact / zero-emission claim",
    "no_harm_claim": "No-harm claim",
    "neutrality_claim": "Carbon- or climate-neutrality claim",
    "net_zero_without_target": "Net-zero claim without a dated target",
    "guarantee_claim": "Guaranteed outcome claim",
    "fossil_free_claim": "Fossil-free claim (verifiable against holdings and PAI 4)",
    "superlative_claim": "Superlative / comparative claim",
    "hyperbole": "Hyperbolic language",
}


def run(docs: list[Document], profile: FundProfile) -> list[Finding]:
    findings: list[Finding] = []
    seen: set[tuple[str, str]] = set()
    vague_hits: list[tuple[str, str]] = []

    for doc in docs:
        marketing_weight = doc.kind in ("marketing", "website", "factsheet")
        for sent, off in sentences(doc):
            low = sent.lower()
            # --- absolute claims ---
            for pat, tag in ABSOLUTE_CLAIM_PATTERNS:
                if re.search(pat, low):
                    key = (tag, low[:80])
                    if key in seen:
                        continue
                    seen.add(key)
                    sev = _ABS_SEVERITY[tag]
                    if marketing_weight and sev == "medium":
                        sev = "high"
                    findings.append(Finding(
                        rule_id=f"CLM-{tag.upper()}",
                        category="claims",
                        severity=sev,
                        title=_ABS_TITLE[tag],
                        detail="The statement is absolute or unqualified. Supervisors treat such claims as misleading unless the document shows how the claim is measured, over what scope, and with what exceptions (hedging, cash, derivatives).",
                        evidence=snippet(sent),
                        location=doc.locate(off),
                        basis=BASIS_GREENWASHING + " " + BASIS_FAIR_CLEAR,
                        recommendation="Qualify the claim (scope, metric, date, exclusions) or remove it. Align wording with the binding elements of the Annex II/III disclosure.",
                    ))
            # --- vague claims ---
            if marketing_weight or doc.kind == "other":
                for term in VAGUE_TERMS:
                    if re.search(r"(?<![a-z])" + re.escape(term) + r"(?![a-z])", low) and not SUBSTANTIATION_PATTERNS.search(sent):
                        vague_hits.append((snippet(sent, 160), doc.locate(off)))
                        break

    # Aggregate vague hits into one finding per severity band to avoid noise
    if vague_hits:
        n = len(vague_hits)
        sev = "high" if n >= 8 else "medium" if n >= 3 else "low"
        examples = "\n".join(f"• {s} ({loc})" for s, loc in vague_hits[:6])
        findings.append(Finding(
            rule_id="CLM-VAGUE",
            category="claims",
            severity=sev,
            title=f"{n} sustainability statement(s) in marketing or website text without a metric, threshold or binding element nearby",
            detail="Terms such as 'sustainable', 'green' or 'responsible' are used without a percentage, indicator, exclusion or Taxonomy reference in the same sentence. ESMA's naming guidelines and greenwashing report both require claims to be supported in a material way by commitments the investor can verify.",
            evidence=examples,
            location="multiple",
            basis=BASIS_GREENWASHING + " ESMA Guidelines on funds' names, para. 15 to 21.",
            recommendation="Anchor each statement to the binding element it relies on (e.g. 'at least 80% of investments meet the fund's environmental characteristics; the fund applies PAB exclusions').",
        ))

    findings.extend(_status_consistency(docs, profile))
    return findings


def _status_consistency(docs: list[Document], profile: FundProfile) -> list[Finding]:
    out: list[Finding] = []
    text = strip_questions("\n".join(d.text for d in docs))
    low = text.lower()
    low = re.sub(r"does not have as its objective a sustainable investment", " ", low)
    art = profile.declared_article

    if art is None:
        out.append(Finding(
            rule_id="CON-NOSTATUS", category="consistency", severity="medium",
            title="SFDR status could not be determined from the documents",
            detail="No Article 6/8/9 statement or template wording ('promotes environmental or social characteristics', 'has sustainable investment as its objective') was found.",
            basis="SFDR Art. 6, 8, 9; Delegated Regulation (EU) 2022/1288 Annex II/III templates.",
            recommendation="Set the status manually in the sidebar or upload the pre-contractual annex.",
        ))
        return out

    si_lang = re.search(r"sustainable investment (objective|as its objective)", low)
    impact_lang = re.search(r"\bimpact (fund|strategy|investing)\b", low)
    promotes_lang = re.search(r"promotes? (environmental|social|e/s)", low)

    if art == "8":
        if si_lang:
            out.append(Finding(
                rule_id="CON-ART8-SIOBJ", category="consistency", severity="high",
                title="Article 8 product uses Article 9 language ('sustainable investment objective')",
                detail="An Article 8 product promotes characteristics; it does not have sustainable investment as its objective. Using objective language overstates the product's status.",
                evidence=snippet(text[max(0, si_lang.start() - 100): si_lang.end() + 100]),
                basis="SFDR Art. 8 vs Art. 9; ESAs Q&A JC 2023 18, Section V.",
                recommendation="Reword to 'promotes environmental and/or social characteristics' and, if the fund makes some sustainable investments, state the minimum proportion.",
            ))
        if impact_lang or "impact" in profile.name_terms:
            out.append(Finding(
                rule_id="CON-ART8-IMPACT", category="consistency", severity="high",
                title="Article 8 product described as an 'impact' fund or carries 'impact' in its name",
                detail="ESMA requires impact-related terms to be backed by investments made with the objective to generate a positive, measurable impact. Under the SFDR 2.0 provisional agreement (19 Nov 2026), 'impact' in a name is reserved for Sustainable or Transition category products meeting the impact definition.",
                basis="ESMA Guidelines on funds' names, para. 21; SFDR 2.0 provisional agreement (Council press release, 19 Nov 2026).",
                recommendation="Either demonstrate the measurable impact objective in the pre-contractual annex or remove the term.",
            ))
        if profile.min_sustainable_investment_pct is None and re.search(r"sustainable investments?", low):
            out.append(Finding(
                rule_id="CON-ART8-NOMINSI", category="consistency", severity="medium",
                title="Sustainable investments are mentioned but no minimum proportion is stated",
                detail="An Article 8 product that makes sustainable investments must state the minimum proportion in the pre-contractual annex; marketing that references sustainable investments without the figure is selective.",
                basis="Delegated Regulation (EU) 2022/1288 Art. 14(1)(a), Annex II.",
                recommendation="State the minimum share of sustainable investments (or 0% if none is committed).",
            ))

    if art == "9":
        if promotes_lang and not si_lang:
            out.append(Finding(
                rule_id="CON-ART9-PROMOTES", category="consistency", severity="high",
                title="Article 9 product described only as 'promoting characteristics'",
                detail="Article 9 products must have sustainable investment as their objective; 'promotes characteristics' is Article 8 wording.",
                basis="SFDR Art. 9(1) to (3).",
            ))
        msi = profile.min_sustainable_investment_pct
        if msi is not None and msi < 100:
            sev = "high" if msi < 80 else "medium"
            out.append(Finding(
                rule_id="CON-ART9-SI-BELOW100", category="consistency", severity=sev,
                title=f"Article 9 product commits to only {msi:g}% sustainable investments",
                detail="The ESAs state that Article 9 products should only make sustainable investments, apart from cash and hedging held for liquidity or risk purposes. A low commitment is inconsistent with the status.",
                basis="ESAs Q&A JC 2023 18 (Commission answer of 14 July 2021); Delegated Regulation (EU) 2022/1288 Art. 18 and Annex III.",
                recommendation="Either raise the commitment or reclassify the product.",
            ))
        if profile.considers_pai is False:
            out.append(Finding(
                rule_id="CON-ART9-NOPAI", category="consistency", severity="high",
                title="Article 9 product states it does not consider principal adverse impacts",
                detail="Sustainable investments must pass a DNSH test that takes the Annex I PAI indicators into account; a product whose investments are all sustainable cannot coherently disregard PAI.",
                basis="SFDR Art. 2(17); Delegated Regulation (EU) 2022/1288 Art. 16(1)(a), Annex III ('How have the indicators for adverse impacts been taken into account?').",
            ))

    if art == "6":
        strong_terms = [t for fam in ("environmental", "sustainability", "impact") for t in profile.name_terms.get(fam, [])]
        if strong_terms:
            out.append(Finding(
                rule_id="CON-ART6-ESGNAME", category="consistency", severity="high",
                title=f"Article 6 product carries ESG terms in its name: {', '.join(strong_terms)}",
                detail="ESMA's naming guidelines apply to any fund with ESG or sustainability terms in its name regardless of SFDR article. An Article 6 fund has no binding E/S characteristics to meet the 80% test against.",
                basis="ESMA Guidelines on funds' names, para. 1 (scope) and 16 to 18.",
                recommendation="Remove the term or upgrade the product to Article 8 with binding elements.",
            ))
        if re.search(r"\b(esg|sustainab|green|responsible)", low) and any(d.kind in ("marketing", "website") for d in docs):
            out.append(Finding(
                rule_id="CON-ART6-ESGMARKETING", category="consistency", severity="medium",
                title="Article 6 product uses ESG or sustainability language in marketing",
                detail="Marketing must not suggest E/S characteristics that the pre-contractual disclosure does not commit to. Under the SFDR 2.0 provisional agreement, ESG claims in names and marketing are reserved for categorised products.",
                basis="SFDR Art. 13(1); SFDR 2.0 provisional agreement (19 Nov 2026).",
            ))
    return out
