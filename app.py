"""SFDR Greenwashing & Claim Consistency Auditor - Streamlit front end."""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import streamlit as st

from sfdr_auditor import __version__
from sfdr_auditor.engine import run_audit
from sfdr_auditor.ingest import load_eet, load_holdings, read_any, read_text, read_url
from sfdr_auditor.llm import DEFAULT_BASE_URL, DEFAULT_MODEL, LLMClient, executive_summary, second_opinion
from sfdr_auditor.model import Document
from sfdr_auditor.report import DISCLAIMER, to_json, to_markdown

SAMPLES = Path(__file__).parent / "samples"

st.set_page_config(page_title="SFDR Claim Auditor", page_icon="🔎", layout="wide")

SEV_COLOUR = {"high": "🔴", "medium": "🟠", "low": "🟡", "info": "🔵"}


def _secret(key: str, default: str = "") -> str:
    try:
        return st.secrets.get(key, os.environ.get(key, default))
    except Exception:  # noqa: BLE001 - no secrets file locally
        return os.environ.get(key, default)


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.title("SFDR Claim Auditor")
    st.caption(f"v{__version__}. The second pair of eyes before a claim goes live.")
    fund_name = st.text_input("Fund name (as marketed)", placeholder="e.g. Horizon Green Future Equity Fund")
    declared = st.selectbox("Declared SFDR status (override)", ["auto-detect", "Article 6", "Article 8", "Article 9"])
    declared_article = None if declared == "auto-detect" else declared.split()[-1]
    include_sfdr2 = st.toggle("Include SFDR 2.0 readiness checks", value=True,
                              help="Based on the provisional political agreement of 19 Nov 2026. Not yet in force.")
    use_sample = st.toggle("Load the worked sample", value=False,
                           help="A synthetic Article 8 fund with deliberate inconsistencies, so you can see every rule fire.")

    st.divider()
    st.subheader("Model-assisted layer (optional)")
    st.caption("Adds a second opinion per finding and an executive summary. Rule findings never depend on it.")
    llm_key = st.text_input("API key", value=_secret("LLM_API_KEY"), type="password")
    llm_base = st.text_input("Base URL", value=_secret("LLM_BASE_URL", DEFAULT_BASE_URL))
    llm_model = st.text_input("Model", value=_secret("LLM_MODEL", DEFAULT_MODEL))
    llm_enabled = bool(llm_key)
    max_opinions = st.slider("Second opinions (max)", 0, 12, 6, disabled=not llm_enabled)
    if llm_enabled and st.button("Test connection"):
        try:
            st.success(LLMClient(llm_key, llm_base, llm_model).test())
        except Exception as exc:  # noqa: BLE001
            st.error(str(exc))

# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
st.header("SFDR Greenwashing & Claim Consistency Auditor")
st.markdown(
    "Upload what an investor would see (prospectus or pre-contractual annex, periodic report, website text, "
    "marketing) plus what the fund actually holds (holdings table, EET). The engine cross-checks claims against "
    "declared status, disclosed commitments, PAI data and portfolio composition under **SFDR**, **Delegated "
    "Regulation 2022/1288**, the **ESMA fund-naming guidelines** and the **SFDR 2.0** provisional agreement."
)

c1, c2 = st.columns(2)
with c1:
    st.subheader("1. Disclosures and claims")
    prospectus_files = st.file_uploader("Prospectus / pre-contractual annex (PDF or TXT)", type=["pdf", "txt", "md"], accept_multiple_files=True, key="pro")
    periodic_files = st.file_uploader("Periodic report / annual report annex (PDF or TXT)", type=["pdf", "txt", "md"], accept_multiple_files=True, key="per")
    marketing_files = st.file_uploader("Marketing / factsheet (PDF or TXT)", type=["pdf", "txt", "md"], accept_multiple_files=True, key="mkt")
    marketing_text = st.text_area("Or paste marketing / website copy", height=140, placeholder="Paste the fund page, factsheet text or a LinkedIn post here.")
    url = st.text_input("Or fetch a website disclosure URL (Art. 10 page, fund page)", placeholder="https://…")
with c2:
    st.subheader("2. Data")
    holdings_file = st.file_uploader("Holdings (CSV/XLSX)", type=["csv", "xlsx", "xls"], key="hold",
                                     help="Needs a weight column. Optional: esg_aligned, sustainable_investment, taxonomy_aligned_pct, revenue_coal_pct, revenue_oil_pct, revenue_gas_pct, revenue_power_pct, controversial_weapons, tobacco, ungc_violation, ghg_intensity, sector.")
    eet_file = st.file_uploader("EET (FinDatEx European ESG Template, CSV/XLSX)", type=["csv", "xlsx", "xls"], key="eet",
                                help="Columns are matched by keyword (works across v1.1.1 to v1.1.3). Filter to one ISIN.")
    with st.expander("Expected holdings columns"):
        st.code(open(SAMPLES / "sample_holdings.csv").read().splitlines()[0])
        st.download_button("Download sample holdings CSV", data=open(SAMPLES / "sample_holdings.csv", "rb"), file_name="sample_holdings.csv")

run = st.button("Run audit", type="primary", width='stretch')

# ---------------------------------------------------------------------------
# Collect documents
# ---------------------------------------------------------------------------
if run:
    docs: list[Document] = []
    holdings_df = None
    eet_values = None
    notes: list[str] = []

    if use_sample:
        fund_name = fund_name or "Horizon Green Future Equity Fund"
        docs.append(read_text((SAMPLES / "sample_prospectus_annex.txt").read_text(), "sample_prospectus_annex.txt", "prospectus"))
        docs.append(read_text((SAMPLES / "sample_marketing.txt").read_text(), "sample_marketing.txt", "marketing"))
        holdings_df, _, w = load_holdings((SAMPLES / "sample_holdings.csv").read_bytes(), "sample_holdings.csv")
        notes += w
        eet_values, _, w = load_eet((SAMPLES / "sample_eet_subset.csv").read_bytes(), "sample_eet_subset.csv")
        notes += w

    for files, kind in ((prospectus_files, "prospectus"), (periodic_files, "periodic"), (marketing_files, "marketing")):
        for f in files or []:
            try:
                docs.append(read_any(f, kind))
            except Exception as exc:  # noqa: BLE001
                st.error(f"Could not read {f.name}: {exc}")
    if marketing_text.strip():
        docs.append(read_text(marketing_text, "pasted marketing text", "marketing"))
    if url.strip():
        try:
            with st.spinner("Fetching URL…"):
                docs.append(read_url(url.strip()))
        except Exception as exc:  # noqa: BLE001
            st.error(f"Could not fetch URL: {exc}")
    if holdings_file is not None:
        try:
            holdings_df, mapping, w = load_holdings(holdings_file.read(), holdings_file.name)
            notes += w
            notes.append("Holdings columns recognised: " + ", ".join(f"{k}←{v}" for k, v in mapping.items()))
        except Exception as exc:  # noqa: BLE001
            st.error(f"Holdings file: {exc}")
    if eet_file is not None:
        try:
            eet_values, matched, w = load_eet(eet_file.read(), eet_file.name)
            notes += w
            notes.append("EET columns recognised: " + ", ".join(f"{k}←{v}" for k, v in matched.items()))
        except Exception as exc:  # noqa: BLE001
            st.error(f"EET file: {exc}")

    if not docs and holdings_df is None and not eet_values:
        st.warning("Nothing to audit. Upload at least one document, a holdings file or an EET, or load the worked sample.")
        st.stop()
    if not docs:
        docs.append(read_text(fund_name or "", "fund name only", "other"))

    with st.spinner("Running rule engine…"):
        res = run_audit(fund_name, docs, holdings_df, eet_values, declared_article, include_sfdr2)

    # ---------------------------------------------------------------------------
    # Optional model layer
    # ---------------------------------------------------------------------------
    llm_notes: dict = {}
    summary_text = None
    if llm_enabled:
        client = LLMClient(llm_key, llm_base, llm_model)
        with st.spinner("Model-assisted second opinions…"):
            targets = [f for f in res.sorted_findings() if f.category in ("claims", "consistency") and f.severity in ("high", "medium")][:max_opinions]
            for f in targets:
                llm_notes[f.rule_id] = second_opinion(client, f, docs)
            try:
                summary_text = executive_summary(client, fund_name, res.profile.declared_article, res.sorted_findings())
            except Exception as exc:  # noqa: BLE001
                st.warning(f"Executive summary unavailable: {exc}")

    # ---------------------------------------------------------------------------
    # Output
    # ---------------------------------------------------------------------------
    p = res.profile
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Claim consistency score", f"{res.score}/100")
    m2.metric("Declared status", f"Art. {p.declared_article}" if p.declared_article else "not found")
    m3.metric("Min. sustainable inv.", f"{p.min_sustainable_investment_pct:g}%" if p.min_sustainable_investment_pct is not None else "n/a")
    m4.metric("Considers PAI", {True: "Yes", False: "No", None: "silent"}[p.considers_pai])
    cur = [f for f in res.findings if not f.forward_looking]
    m5.metric("High / medium findings", f"{sum(f.severity=='high' for f in cur)} / {sum(f.severity=='medium' for f in cur)}")

    if notes:
        with st.expander("Input notes"):
            for n in notes:
                st.write("• " + n)

    if summary_text:
        st.info(summary_text)

    if p.name_terms:
        st.caption("Name terms by ESMA family: " + "; ".join(f"**{k}**: {', '.join(v)}" for k, v in p.name_terms.items()))

    tab_cur, tab_fut, tab_pf, tab_export = st.tabs(["Findings (current regime)", "SFDR 2.0 readiness", "Portfolio", "Export"])

    def render(fs):
        if not fs:
            st.success("No findings in this group.")
        for f in fs:
            with st.expander(f"{SEV_COLOUR[f.severity]} {f.severity.upper()} · {f.title}  —  {f.category} · {f.rule_id}", expanded=f.severity == "high"):
                st.write(f.detail)
                if f.evidence:
                    st.markdown("**Evidence**")
                    st.code(f.evidence, language=None)
                if f.location:
                    st.caption(f"Location: {f.location}")
                st.markdown(f"**Basis:** {f.basis}")
                if f.recommendation:
                    st.markdown(f"**Recommendation:** {f.recommendation}")
                n = llm_notes.get(f.rule_id)
                if n and "error" not in n:
                    st.markdown(f"**Second opinion (model-assisted, unverified):** misleading score {n.get('misleading_score')}/3. {n.get('rationale','')}")
                    if n.get("substantiation"):
                        st.code(n["substantiation"], language=None)
                elif n:
                    st.caption("Second opinion unavailable: " + n["error"])

    with tab_cur:
        render([f for f in res.sorted_findings() if not f.forward_looking])
    with tab_fut:
        st.caption("Provisional political agreement of 19 Nov 2026. Application not before 2029. These items do not affect the score.")
        render([f for f in res.sorted_findings() if f.forward_looking])
    with tab_pf:
        if res.portfolio_summary:
            ps = res.portfolio_summary
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Aligned (#1)", f"{ps['aligned_pct']:.1f}%" if "aligned_pct" in ps else "n/a", help="ESMA threshold 80%; SFDR 2.0 threshold 70%")
            k2.metric("Sustainable investments", f"{ps['si_pct']:.1f}%" if "si_pct" in ps else "n/a")
            k3.metric("Fossil-involved weight", f"{max(ps.get('fossil_pct',0), ps.get('fossil_sector_pct',0)):.1f}%")
            k4.metric("PAB / CTB breaches", f"{len(ps['exclusion_breaches']['PAB'])} / {len(ps['exclusion_breaches']['CTB'])}")
            if ps["exclusion_breaches"]["PAB"]:
                st.markdown("**Exclusion breaches (PAB list; CTB is the subset without revenue thresholds)**")
                st.dataframe(pd.DataFrame(ps["exclusion_breaches"]["PAB"]), width='stretch', hide_index=True)
            st.markdown("**Top 10 holdings**")
            st.dataframe(pd.DataFrame(ps["top10"]), width='stretch', hide_index=True)
        else:
            st.write("No holdings uploaded.")
        if res.pai_summary:
            st.markdown("**EET values used**")
            st.json({k: str(v) for k, v in res.pai_summary.items()})
    with tab_export:
        md = to_markdown(res, llm_notes, summary_text)
        st.download_button("Download Markdown report", md, file_name=f"sfdr_audit_{(fund_name or 'fund').replace(' ', '_')}.md")
        st.download_button("Download JSON", to_json(res, llm_notes, summary_text), file_name="sfdr_audit.json")
        st.markdown(md)

    st.caption(DISCLAIMER)
else:
    st.info("Configure inputs, or switch on **Load the worked sample** in the sidebar, then press **Run audit**.")
    with st.expander("What the engine checks"):
        st.markdown(
            """
| Family | What is tested | Basis |
|---|---|---|
| Claim language | Absolute, zero-harm, neutrality, superlative, guarantee, fossil-free and vague claims without a metric | SFDR Art. 13; ESMA Greenwashing Final Report (June 2024); UCITS/AIFMD/MiFID fair-clear-not-misleading |
| Status consistency | Art. 8 using objective/impact language; Art. 9 below 100% SI or ignoring PAI; Art. 6 with ESG name or marketing | SFDR Art. 6, 8, 9; ESAs Q&A JC 2023 18 |
| Fund name | ESMA term families, 80% threshold, PAB vs CTB exclusions, meaningful SI for "sustainable", measurable impact/transition | ESMA34-1592494965-657 |
| DNSH and governance | DNSH statement, PAI in DNSH, OECD/UNGP safeguards, good-governance policy, Annex II/III completeness | Delegated Regulation (EU) 2022/1288 |
| Portfolio | SI and Taxonomy shortfalls vs commitments, fossil exposure vs claims, PAB/CTB screen on holdings, 80%/70% alignment | 2020/1818 Art. 12; 2022/1288 |
| PAI | "Considers PAI" without indicators, EET vs prospectus mismatches, GHG without scopes | SFDR Art. 7; Annex I |
| SFDR 2.0 | Indicative category, 70% threshold, reserved ESG/impact terms, category exclusions and PAI sets | Provisional agreement 19 Nov 2026 |
"""
        )
