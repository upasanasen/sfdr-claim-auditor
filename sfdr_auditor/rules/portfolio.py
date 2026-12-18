"""Portfolio composition versus stated strategy."""
from __future__ import annotations

import pandas as pd

from ..lexicon import CTB_EXCLUSIONS, PAB_EXCLUSIONS
from ..model import Finding, FundProfile

FOSSIL_SECTOR_HINTS = ("oil", "gas", "coal", "energy", "petroleum", "mining", "utilities", "fossil")


def summarise(df: pd.DataFrame) -> dict:
    total = float(df["weight"].sum())
    out: dict = {"total_weight": total, "n_holdings": int(len(df))}
    if df["esg_aligned"].notna().any():
        out["aligned_pct"] = float(df.loc[df["esg_aligned"] == True, "weight"].sum())  # noqa: E712
    if df["sustainable_investment"].notna().any():
        out["si_pct"] = float(df.loc[df["sustainable_investment"] == True, "weight"].sum())  # noqa: E712
    if df["taxonomy_aligned_pct"].notna().any():
        out["taxonomy_pct"] = float((df["weight"] * df["taxonomy_aligned_pct"].fillna(0) / 100).sum())
    # Fossil exposure proxy
    ff = pd.Series(False, index=df.index)
    if df["fossil_fuel_involvement"].notna().any():
        ff |= df["fossil_fuel_involvement"] == True  # noqa: E712
    for col in ("revenue_coal_pct", "revenue_oil_pct", "revenue_gas_pct"):
        if df[col].notna().any():
            ff |= df[col].fillna(0) > 0
    sector_ff = df["sector"].str.lower().apply(lambda s: any(h in s for h in FOSSIL_SECTOR_HINTS) and s not in ("", "nan"))
    out["fossil_pct"] = float(df.loc[ff, "weight"].sum())
    out["fossil_sector_pct"] = float(df.loc[sector_ff, "weight"].sum())
    out["fossil_names"] = df.loc[ff | sector_ff, "name"].tolist()[:10]

    # Exclusion breaches
    breaches = {"PAB": [], "CTB": []}
    for idx, row in df.iterrows():
        for key, spec in PAB_EXCLUSIONS.items():
            val = row.get(key)
            if val is None or (isinstance(val, float) and pd.isna(val)):
                continue
            hit = False
            if spec["threshold"] is None:
                hit = bool(val) is True
            else:
                try:
                    hit = float(val) >= spec["threshold"]
                except (TypeError, ValueError):
                    hit = False
            if hit:
                item = {"name": row["name"], "isin": row["isin"], "weight": float(row["weight"] or 0), "reason": spec["label"]}
                breaches["PAB"].append(item)
                if key in CTB_EXCLUSIONS:
                    breaches["CTB"].append(item)
    out["exclusion_breaches"] = breaches
    if df["ghg_intensity"].notna().any():
        w = df["weight"].fillna(0)
        out["waci"] = float((w * df["ghg_intensity"].fillna(0)).sum() / w.sum()) if w.sum() else None
    # concentration
    top = df.sort_values("weight", ascending=False).head(10)
    out["top10"] = top[["name", "isin", "weight", "sector"]].to_dict("records")
    return out


def run(df: pd.DataFrame, profile: FundProfile, summary: dict) -> list[Finding]:
    out: list[Finding] = []
    art = profile.declared_article

    if "si_pct" in summary and profile.min_sustainable_investment_pct is not None:
        if summary["si_pct"] + 0.5 < profile.min_sustainable_investment_pct:
            out.append(Finding(
                rule_id="PF-SI-SHORTFALL", category="portfolio", severity="high",
                title=f"Sustainable investments in holdings ({summary['si_pct']:.1f}%) below the committed minimum ({profile.min_sustainable_investment_pct:g}%)",
                detail="The minimum proportion of sustainable investments is a binding commitment, not a target.",
                basis="Delegated Regulation (EU) 2022/1288 Art. 14(1)(a), Annex II; periodic Annex IV must report the actual share.",
            ))
    if art == "9" and "si_pct" in summary and summary["si_pct"] < 90:
        out.append(Finding(
            rule_id="PF-ART9-SI", category="portfolio", severity="high",
            title=f"Article 9 product with {summary['si_pct']:.1f}% of holdings tagged as sustainable investments",
            detail="Article 9 products should hold only sustainable investments apart from cash and hedging for liquidity or risk purposes.",
            basis="ESAs Q&A JC 2023 18 (Commission answer of 14 July 2021).",
        ))
    if "taxonomy_pct" in summary and profile.min_taxonomy_aligned_pct:
        if summary["taxonomy_pct"] + 0.5 < profile.min_taxonomy_aligned_pct:
            out.append(Finding(
                rule_id="PF-TAX-SHORTFALL", category="portfolio", severity="high",
                title=f"Weighted Taxonomy alignment ({summary['taxonomy_pct']:.1f}%) below the committed minimum ({profile.min_taxonomy_aligned_pct:g}%)",
                basis="Taxonomy Regulation Art. 5 to 7; Delegated Regulation (EU) 2022/1288 Art. 15 to 19.",
                detail="Computed as the weight-averaged Taxonomy-aligned revenue share of holdings.",
            ))

    if profile.claims_fossil_free and (summary.get("fossil_pct", 0) > 0 or summary.get("fossil_sector_pct", 0) > 0):
        exp = max(summary.get("fossil_pct", 0), summary.get("fossil_sector_pct", 0))
        out.append(Finding(
            rule_id="PF-FOSSILFREE-CONTRADICTED", category="portfolio", severity="high",
            title=f"'Fossil-free' claim contradicted by {exp:.2f}% of NAV in fossil-fuel-involved or energy-sector holdings",
            detail="Named holdings: " + ", ".join(summary.get("fossil_names", [])[:8]),
            basis="SFDR Art. 13(1); PAI indicator 4 (Annex I, Table 1) is the reference metric for fossil-fuel exposure.",
            recommendation="Either divest, narrow the claim to a revenue threshold ('no companies deriving more than X% of revenue from…'), or drop it.",
        ))

    pab = summary["exclusion_breaches"]["PAB"]
    if pab and not profile.name_terms:
        # Naming rules did not already report it; still relevant if the strategy claims PAB exclusions
        out.append(Finding(
            rule_id="PF-PAB-HITS", category="portfolio", severity="medium",
            title=f"{len(pab)} holding(s) would fail PAB exclusion criteria",
            detail="; ".join(f"{b['name']} ({b['reason']})" for b in pab[:8]),
            basis="Delegated Regulation (EU) 2020/1818 Art. 12(1). Relevant if the strategy claims Paris alignment or net-zero.",
        ))
    if profile.claims_net_zero and summary.get("fossil_sector_pct", 0) > 10:
        out.append(Finding(
            rule_id="PF-NETZERO-EXPOSURE", category="portfolio", severity="medium",
            title=f"Net-zero claim alongside {summary['fossil_sector_pct']:.1f}% energy/fossil-sector weight",
            detail="Not a breach per se, but a net-zero claim needs a documented decarbonisation pathway (e.g. 7% annual reduction per PAB methodology) that the holdings can be tested against.",
            basis="Delegated Regulation (EU) 2020/1818 Art. 9 to 11 (PAB trajectory); ESMA Greenwashing Final Report, June 2024.",
        ))
    if "aligned_pct" not in summary and art in ("8", "9"):
        out.append(Finding(
            rule_id="PF-NOALIGNTAG", category="portfolio", severity="low",
            title="Holdings file has no alignment tag column; the 80% / 70% threshold could not be tested",
            detail="Add a column 'esg_aligned' (Y/N) marking holdings that count towards #1 Aligned with E/S characteristics.",
            basis="ESMA Guidelines on funds' names, para. 16; SFDR 2.0 provisional agreement 70% threshold.",
        ))
    return out
