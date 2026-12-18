from pathlib import Path

import pytest

from sfdr_auditor.engine import run_audit
from sfdr_auditor.ingest import load_eet, load_holdings, read_text
from sfdr_auditor.profile import classify_name, detect_article, extract_min_si
from sfdr_auditor.rules.naming import required_regime

S = Path(__file__).parent.parent / "samples"

CLEAN_ANNEX = """
Pre-contractual disclosure for the financial products referred to in Article 8 of Regulation (EU) 2019/2088.
Does this financial product have a sustainable investment objective?
[ ] Yes [X] No. It promotes Environmental/Social (E/S) characteristics and while it does not have as its objective a
sustainable investment, it will have a minimum proportion of 40% of sustainable investments with an environmental objective.
What environmental and/or social characteristics are promoted by this financial product?
The Fund promotes climate change mitigation, measured by the weighted average carbon intensity (Scope 1 and 2, tCO2e per EUR m revenue).
How do the sustainable investments that the financial product partially intends to make, not cause significant harm?
Sustainable investments are tested against all Annex I Table 1 PAI indicators; issuers breaching PAI 10 (UNGC/OECD violations),
PAI 14 (controversial weapons) or with PAI 4 fossil fuel exposure above 5% of revenue are excluded. Thresholds are reviewed annually.
How have the indicators for adverse impacts on sustainability factors been taken into account?
All 14 mandatory indicators of Annex I Table 1 plus indicator 4 of Table 2 and indicator 4 of Table 3 are screened quarterly.
How are the sustainable investments aligned with the OECD Guidelines for Multinational Enterprises and the UN Guiding Principles on Business and Human Rights?
Issuers are screened for alignment with the OECD Guidelines and the UN Guiding Principles using third-party norms research.
Does this financial product consider principal adverse impacts on sustainability factors?
[X] Yes, the Fund considers PAI indicators 1, 2, 3, 4, 10 and 14 through exclusions and engagement. [ ] No
What are the binding elements of the investment strategy?
The Fund excludes companies deriving more than 1% of revenue from coal, 10% from oil, 50% from gas, 50% from power generation above 100 gCO2e/kWh,
tobacco producers, controversial weapons and UNGC violators, in line with the Paris-aligned Benchmark exclusions of Regulation (EU) 2020/1818 Article 12(1).
What is the policy to assess good governance practices of the investee companies?
Good governance is assessed on sound management structures, employee relations, remuneration of staff and tax compliance using controversy research and voting records.
What is the asset allocation planned for this financial product?
#1 Aligned with E/S characteristics: minimum 85% of net assets. #2 Other: maximum 15% (cash and hedging derivatives).
To what minimum extent are sustainable investments with an environmental objective aligned with the EU Taxonomy?
The Fund commits to a minimum of 5% Taxonomy-aligned investments.
"""


def _sample():
    docs = [
        read_text((S / "sample_prospectus_annex.txt").read_text(), "annex", "prospectus"),
        read_text((S / "sample_marketing.txt").read_text(), "mkt", "marketing"),
    ]
    h, _, _ = load_holdings((S / "sample_holdings.csv").read_bytes(), "h.csv")
    e, _, _ = load_eet((S / "sample_eet_subset.csv").read_bytes(), "e.csv")
    return docs, h, e


def test_name_classification():
    assert classify_name("Horizon Green Future Equity Fund") == {"environmental": ["green"]}
    assert "sustainability" in classify_name("Nordic Sustainable Bond")
    assert "impact" in classify_name("Global Impact Opportunities")
    assert classify_name("European Equity Income") == {}
    assert classify_name("Fair Value Growth") == {}


def test_regime_strictest_applies():
    r = required_regime({"sustainability": ["sustainable"], "transition": ["transition"]})
    assert r["exclusions"] == "PAB"
    r = required_regime({"transition": ["transition"], "environmental": ["climate"]})
    assert r["exclusions"] == "CTB"
    r = required_regime({"social": ["social"]})
    assert r["exclusions"] == "CTB" and r["threshold_pct"] == 80


def test_article_detection_ignores_template_question():
    art, _ = detect_article("Does this financial product have a sustainable investment objective? No. It promotes environmental characteristics. Article 8.")
    assert art == "8"
    art, _ = detect_article("This Fund has sustainable investment as its objective within the meaning of Article 9.")
    assert art == "9"


def test_min_si_extraction():
    assert extract_min_si("it will have a minimum proportion of 20% of sustainable investments") == 20.0
    assert extract_min_si("The fund commits to invest at least 35% in sustainable investments.") == 35.0


def test_sample_fires_expected_rules():
    docs, h, e = _sample()
    res = run_audit("Horizon Green Future Equity Fund", docs, h, e)
    ids = {f.rule_id for f in res.findings}
    assert res.profile.declared_article == "8"
    assert res.profile.min_sustainable_investment_pct == 20.0
    assert res.profile.considers_pai is False
    for expected in [
        "CON-ART8-SIOBJ", "CON-ART8-IMPACT", "CLM-ABSOLUTE_PERCENTAGE", "CLM-ZERO_CLAIM",
        "NAM-80PCT-LOW", "NAM-80PCT-BREACH", "NAM-PAB-BREACH", "NAM-PAB-MISSING",
        "DNSH-NOPAI", "GOV-BYREFERENCE", "PF-FOSSILFREE-CONTRADICTED",
        "PAI-EET-SI-MISMATCH", "PAI-EET-CONSIDER-MISMATCH", "PAI-FOSSILFREE-EET",
    ]:
        assert expected in ids, expected
    assert res.score < 30


def test_clean_annex_has_no_high_findings():
    docs = [read_text(CLEAN_ANNEX, "annex", "prospectus")]
    res = run_audit("Nordic Climate Equity", docs)
    highs = [f for f in res.findings if f.severity == "high" and not f.forward_looking]
    assert highs == [], [f.rule_id for f in highs]
    assert res.profile.declared_article == "8"
    assert res.profile.considers_pai is True
    assert res.profile.aligned_min_pct == 85.0
    assert res.profile.min_sustainable_investment_pct == 40.0
    assert res.score >= 85


def test_portfolio_thresholds():
    docs, h, e = _sample()
    res = run_audit("Horizon Green Future Equity Fund", docs, h, None)
    ps = res.portfolio_summary
    assert 74 < ps["aligned_pct"] < 75
    assert len(ps["exclusion_breaches"]["PAB"]) == 7
    assert len(ps["exclusion_breaches"]["CTB"]) == 2   # Glencore (UNGC), Philip Morris (tobacco)


def test_article6_with_esg_name():
    docs = [read_text("This fund is an Article 6 product and does not promote environmental or social characteristics.", "p", "prospectus"),
            read_text("A green, responsible way to grow your money.", "m", "marketing")]
    res = run_audit("Alpha Green Opportunities", docs)
    ids = {f.rule_id for f in res.findings}
    assert "CON-ART6-ESGNAME" in ids and "S2-NONCAT-CLAIMS" in ids
