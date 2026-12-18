"""DNSH, minimum safeguards, good governance and template completeness checks.

Where the Annex II/III template is present, each question's *answer* is
evaluated. Where it is absent, free-text patterns are used.
"""
from __future__ import annotations

import re

from ..lexicon import DNSH_PATTERNS, TEMPLATE_QUESTIONS
from ..model import Document, Finding, FundProfile
from ..template import answers, strip_questions
from ._util import snippet

RTS = "Commission Delegated Regulation (EU) 2022/1288"

_PAI_EVIDENCE = re.compile(r"\bpai\b|principal adverse|indicator|annex i|table 1|threshold|ghg|carbon|biodiversity|water|waste|gender|board|weapons|ungc|global compact|oecd", re.I)
_SAFEGUARDS = re.compile(DNSH_PATTERNS["minimum_safeguards"], re.I)
_GOV_CRITERIA = re.compile(r"sound management structures?|employee relations|remuneration of staff|tax compliance", re.I)
_BY_REFERENCE = re.compile(r"^(see|refer to|please refer|as set out in|in accordance with the)[^.]{0,120}(policy|website|document)", re.I)
_NA = re.compile(r"^\s*(not applicable|n/?a\.?)\s*$", re.I)


def run(docs: list[Document], profile: FundProfile) -> list[Finding]:
    out: list[Finding] = []
    full = "\n".join(d.text for d in docs)
    ans = answers(full)
    body = strip_questions(full).lower()
    art = profile.declared_article
    makes_si = (profile.min_sustainable_investment_pct or 0) > 0 or art == "9"
    has_annex = bool(ans)
    present = {k: bool(re.search(p, body)) for k, p in DNSH_PATTERNS.items()}

    # ---------------- DNSH ----------------
    if makes_si:
        dnsh_ans = ans.get("dnsh")
        if has_annex and dnsh_ans is not None:
            if len(dnsh_ans) < 120 or not _PAI_EVIDENCE.search(dnsh_ans):
                out.append(Finding(
                    rule_id="DNSH-WEAK", category="dnsh", severity="high",
                    title="DNSH answer is generic: no indicator, threshold or screening criterion is named",
                    detail="The template requires an explanation of how sustainable investments do not significantly harm any objective. An answer that only mentions controversies or a policy by reference cannot be verified by the reader.",
                    evidence=snippet(dnsh_ans, 300),
                    basis=f"SFDR Art. 2(17); {RTS} Annex II/III (DNSH question); ESAs Q&A JC 2023 18 Section II.",
                    recommendation="Name the PAI indicators and thresholds used (e.g. exclusion where PAI 10 is breached, PAI 4 > 0%, etc.) and the data sources.",
                ))
        elif not present["dnsh_statement"]:
            out.append(Finding(
                rule_id="DNSH-MISSING", category="dnsh", severity="high",
                title="Sustainable investments claimed but no DNSH statement found",
                detail="Every sustainable investment under Art. 2(17) SFDR must not significantly harm any environmental or social objective. The pre-contractual annex must explain how this is tested.",
                basis=f"SFDR Art. 2(17); {RTS} Art. 14(1)(e)/18, Annex II/III.",
            ))

        pai_ans = ans.get("dnsh_pai")
        if pai_ans is not None and (_NA.match(pai_ans[:40]) or not _PAI_EVIDENCE.search(pai_ans)):
            out.append(Finding(
                rule_id="DNSH-NOPAI", category="dnsh", severity="high",
                title="'How have the indicators for adverse impacts been taken into account?' answered 'Not applicable' or without naming any indicator",
                detail="For a product that makes sustainable investments this question is never 'not applicable': the DNSH test must take the Annex I PAI indicators into account.",
                evidence=snippet(pai_ans, 200),
                basis=f"{RTS} Art. 14(1)(e), Annex II/III; ESAs Q&A JC 2023 18.",
            ))
        elif pai_ans is None and not has_annex and not present["pai_indicators_in_dnsh"]:
            out.append(Finding(
                rule_id="DNSH-NOPAI", category="dnsh", severity="high",
                title="DNSH test does not reference the PAI indicators",
                detail="A DNSH test that ignores Annex I indicators is incomplete.",
                basis=f"{RTS} Annex II/III; ESAs Q&A JC 2023 18 Section II.",
            ))

        oecd_ans = ans.get("dnsh_oecd")
        if (oecd_ans is not None and not _SAFEGUARDS.search(oecd_ans)) or (oecd_ans is None and not present["minimum_safeguards"]):
            out.append(Finding(
                rule_id="DNSH-NOSAFEGUARDS", category="dnsh", severity="medium",
                title="No evidence of alignment with the OECD Guidelines / UN Guiding Principles",
                detail="The DNSH section must explain how sustainable investments are aligned with the OECD Guidelines for Multinational Enterprises and the UN Guiding Principles on Business and Human Rights.",
                basis=f"{RTS} Annex II/III (DNSH sub-question).",
            ))

        if art == "9" and not present["taxonomy_alignment"] and "taxonomy" not in ans:
            out.append(Finding(
                rule_id="DNSH-NOTAXONOMY", category="dnsh", severity="medium",
                title="Article 9 product with no Taxonomy alignment disclosure",
                detail="Products with an environmental objective must disclose the minimum extent of Taxonomy-aligned investments, or state 0% and explain.",
                basis="Taxonomy Regulation (EU) 2020/852 Art. 5 and 6; " + RTS + " Art. 15 to 19.",
            ))

    # ---------------- Good governance ----------------
    if art in ("8", "9"):
        gov_ans = ans.get("governance")
        if gov_ans is not None:
            if _BY_REFERENCE.match(gov_ans.strip()) or not _GOV_CRITERIA.search(gov_ans):
                out.append(Finding(
                    rule_id="GOV-BYREFERENCE", category="dnsh", severity="medium",
                    title="Good-governance policy given by reference only, without the four statutory criteria",
                    detail="The answer must describe how sound management structures, employee relations, remuneration of staff and tax compliance are assessed, not merely point to an external policy.",
                    evidence=snippet(gov_ans, 200),
                    basis=f"SFDR Art. 2(17), 8(1), 9(1); {RTS} Annex II/III ('What is the policy to assess good governance practices?').",
                ))
        elif not present["good_governance"]:
            out.append(Finding(
                rule_id="GOV-MISSING", category="dnsh", severity="high",
                title="No good-governance assessment policy found",
                detail="Article 8 and 9 products must invest only in companies that follow good governance practices and must disclose the policy used to assess this.",
                basis=f"SFDR Art. 8(1), 9(1) and 2(17); {RTS} Annex II/III.",
            ))

        if not present["exclusion_policy"] and not present["engagement_policy"] and "binding" not in ans:
            out.append(Finding(
                rule_id="STRAT-NOBINDING", category="dnsh", severity="medium",
                title="No exclusion, engagement or binding-element disclosure found",
                detail="The binding elements of the investment strategy must be concrete enough to be verified.",
                basis=f"{RTS} Art. 14(1)(d)/17(1)(d).",
            ))

    # ---------------- Template completeness ----------------
    if any(d.kind in ("prospectus", "periodic") for d in docs):
        pre = TEMPLATE_QUESTIONS["annex_precontractual"]
        hits = [q for q in pre if re.search(q, full.lower())]
        if 0 < len(hits) < len(pre) - 2:
            missing = [re.sub(r"[\\(){}?.,0-9|]+|es", "", q).strip() for q in pre if q not in hits]
            out.append(Finding(
                rule_id="TPL-INCOMPLETE", category="dnsh", severity="medium",
                title=f"Pre-contractual template: {len(hits)} of {len(pre)} mandatory question headings detected",
                detail="Not detected: " + "; ".join(missing[:5]),
                basis=f"{RTS} Annex II (Art. 8) / Annex III (Art. 9) templates are mandatory in form.",
                recommendation="Confirm whether the uploaded PDF is the full annex; headings may be in images or split across lines.",
            ))
        elif len(hits) == 0 and art in ("8", "9"):
            out.append(Finding(
                rule_id="TPL-ABSENT", category="dnsh", severity="low",
                title="No Annex II/III template headings found in the prospectus text",
                detail="Either the annex was not uploaded, or the PDF is scanned. The consistency checks above therefore rely on free text.",
                basis=f"{RTS} Art. 14, 18.",
            ))
    return out
