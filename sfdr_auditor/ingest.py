"""Input handling: PDF, pasted text, URL, holdings table, EET file."""
from __future__ import annotations

import io
import re
from typing import Optional

import pandas as pd

from .model import Document


def _normalise(text: str) -> str:
    text = text.replace("\xa0", " ")
    text = re.sub(r"-\n(?=[a-z])", "", text)          # de-hyphenate line breaks
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def read_pdf(data: bytes, name: str, kind: str) -> Document:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    pages = []
    for page in reader.pages:
        try:
            pages.append(_normalise(page.extract_text() or ""))
        except Exception:  # noqa: BLE001 - a single bad page should not kill the run
            pages.append("")
    return Document(name=name, kind=kind, text="\n".join(pages), pages=pages)


def read_text(text: str, name: str, kind: str) -> Document:
    return Document(name=name, kind=kind, text=_normalise(text), pages=[])


def read_url(url: str, kind: str = "website", timeout: int = 20) -> Document:
    import requests
    from bs4 import BeautifulSoup

    resp = requests.get(url, timeout=timeout, headers={"User-Agent": "sfdr-claim-auditor/0.1"})
    resp.raise_for_status()
    ctype = resp.headers.get("content-type", "")
    if "pdf" in ctype or url.lower().endswith(".pdf"):
        return read_pdf(resp.content, name=url, kind=kind)
    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        tag.decompose()
    text = soup.get_text("\n")
    return Document(name=url, kind=kind, text=_normalise(text), pages=[])


def read_any(uploaded, kind: str) -> Document:
    """Dispatch on a Streamlit UploadedFile or any object with .name and .read()."""
    name = getattr(uploaded, "name", "upload")
    data = uploaded.read()
    if name.lower().endswith(".pdf"):
        return read_pdf(data, name, kind)
    return read_text(data.decode("utf-8", errors="replace"), name, kind)


# ---------------------------------------------------------------------------
# Holdings
# ---------------------------------------------------------------------------
HOLDINGS_ALIASES = {
    "name": ["name", "security", "security name", "issuer", "holding", "instrument"],
    "isin": ["isin"],
    "weight": ["weight", "weight %", "weight_pct", "% nav", "nav %", "portfolio weight", "allocation", "weight (%)"],
    "sector": ["sector", "gics sector", "industry", "nace", "sector name"],
    "country": ["country", "domicile", "country of risk"],
    "esg_aligned": ["esg_aligned", "aligned", "meets characteristics", "e/s aligned", "aligned_with_characteristics", "#1 aligned"],
    "sustainable_investment": ["sustainable_investment", "sustainable investment", "si", "is_si", "sustainable"],
    "taxonomy_aligned_pct": ["taxonomy_aligned_pct", "taxonomy aligned %", "taxonomy alignment", "taxonomy_alignment_pct"],
    "revenue_coal_pct": ["revenue_coal_pct", "coal revenue %", "thermal coal revenue", "coal_rev_pct"],
    "revenue_oil_pct": ["revenue_oil_pct", "oil revenue %", "oil_rev_pct"],
    "revenue_gas_pct": ["revenue_gas_pct", "gas revenue %", "gas_rev_pct"],
    "revenue_power_pct": ["revenue_power_pct", "high carbon power revenue %", "power_rev_pct"],
    "fossil_fuel_involvement": ["fossil_fuel_involvement", "fossil fuel", "fossil_fuel", "fossil fuel sector"],
    "controversial_weapons": ["controversial_weapons", "controversial weapons", "weapons"],
    "tobacco": ["tobacco", "tobacco involvement"],
    "ungc_violation": ["ungc_violation", "ungc violation", "ungc/oecd violation", "norms violation", "global compact violation"],
    "ghg_intensity": ["ghg_intensity", "ghg intensity", "carbon intensity", "tco2e/m eur", "wacі"],
}

TRUE_SET = {"y", "yes", "true", "1", "t", "x"}


def _match_columns(df: pd.DataFrame, aliases: dict[str, list[str]]) -> dict[str, str]:
    mapping = {}
    lowered = {c: str(c).strip().lower() for c in df.columns}
    for canon, names in aliases.items():
        for col, low in lowered.items():
            if low in names or low.replace("_", " ") in names:
                mapping[canon] = col
                break
    return mapping


def _to_bool(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip().str.lower().isin(TRUE_SET)


def _to_pct(series: pd.Series) -> pd.Series:
    s = pd.to_numeric(series.astype(str).str.replace("%", "", regex=False).str.replace(",", ".", regex=False), errors="coerce")
    # Accept fractions (0.25) as well as percentages (25)
    if s.dropna().between(0, 1).all() and s.dropna().sum() <= 1.5:
        s = s * 100
    return s


def read_table(data: bytes, name: str) -> pd.DataFrame:
    if name.lower().endswith((".xlsx", ".xlsm", ".xls")):
        return pd.read_excel(io.BytesIO(data))
    # try common delimiters
    text = data.decode("utf-8-sig", errors="replace")
    for sep in [",", ";", "\t", "|"]:
        try:
            df = pd.read_csv(io.StringIO(text), sep=sep)
            if df.shape[1] > 1:
                return df
        except Exception:  # noqa: BLE001
            continue
    return pd.read_csv(io.StringIO(text))


def load_holdings(data: bytes, name: str) -> tuple[pd.DataFrame, dict, list[str]]:
    """Return (normalised holdings, column mapping, warnings)."""
    raw = read_table(data, name)
    mapping = _match_columns(raw, HOLDINGS_ALIASES)
    warnings: list[str] = []
    if "weight" not in mapping:
        raise ValueError("No weight column found. Expected one of: " + ", ".join(HOLDINGS_ALIASES["weight"]))
    df = pd.DataFrame()
    df["name"] = raw[mapping["name"]].astype(str) if "name" in mapping else [f"Row {i}" for i in range(len(raw))]
    df["isin"] = raw[mapping["isin"]].astype(str) if "isin" in mapping else ""
    df["weight"] = _to_pct(raw[mapping["weight"]])
    df["sector"] = raw[mapping["sector"]].astype(str) if "sector" in mapping else ""
    df["country"] = raw[mapping["country"]].astype(str) if "country" in mapping else ""
    for col in ["esg_aligned", "sustainable_investment", "fossil_fuel_involvement", "controversial_weapons", "tobacco", "ungc_violation"]:
        df[col] = _to_bool(raw[mapping[col]]) if col in mapping else None
    for col in ["taxonomy_aligned_pct", "revenue_coal_pct", "revenue_oil_pct", "revenue_gas_pct", "revenue_power_pct", "ghg_intensity"]:
        df[col] = pd.to_numeric(raw[mapping[col]], errors="coerce") if col in mapping else None
    total = df["weight"].sum()
    if total and abs(total - 100) > 2:
        warnings.append(f"Weights sum to {total:.1f}%, not 100%. Shares are computed on the stated weights.")
    missing = [c for c in ["esg_aligned", "sustainable_investment", "revenue_coal_pct"] if c not in mapping]
    if missing:
        warnings.append("Columns not supplied, related checks skipped: " + ", ".join(missing))
    return df, mapping, warnings


# ---------------------------------------------------------------------------
# EET (FinDatEx European ESG Template)
# ---------------------------------------------------------------------------
# The EET has 600+ fields whose codes change between versions (1.1.1, 1.1.2, 1.1.3).
# Columns are matched by keyword rather than by field code so that the parser
# survives version drift. Always confirm the match table shown in the app.
EET_KEYWORDS = {
    "sfdr_product_type": ["sfdr_product_type", "sfdr product type", "productsfdrtype", "sfdr article", "sfdr_article"],
    "min_sustainable_investment": ["minimum_or_planned_investments_sustainable_investments", "minimum sustainable investments", "sustainable_investments_sfdr", "min_si"],
    "min_taxonomy_aligned": ["minimum_or_planned_investments_taxonomy", "taxonomy_aligned", "taxonomy aligned", "environmentally_sustainable_investments_taxonomy"],
    "considers_pai": ["consider_pai", "considers_pai", "pai_considered", "financial_instrument_considers_pai", "consideration_of_pai"],
    "pai_ghg_total": ["ghg_emissions_total", "ghg emissions total", "scope_1_2_3", "pai_1"],
    "pai_carbon_footprint": ["carbon_footprint"],
    "pai_ghg_intensity": ["ghg_intensity", "ghg intensity"],
    "pai_fossil_fuel": ["fossil_fuel", "fossil fuel", "exposure_to_companies_active_in_the_fossil_fuel_sector"],
    "pai_controversial_weapons": ["controversial_weapons", "controversial weapons"],
    "pai_ungc": ["ungc", "global_compact", "oecd"],
    "pai_board_diversity": ["board_gender_diversity", "board gender diversity"],
    "pai_gender_pay_gap": ["gender_pay_gap", "gender pay gap"],
    "esma_naming_threshold": ["80", "minimum_investments_esg_name", "esma_fund_name", "name_guidelines"],
    "pab_ctb_exclusions": ["pab", "ctb", "paris_aligned", "climate_transition_benchmark", "exclusion"],
    "fund_name": ["financial_instrument_name", "instrument name", "product name", "name"],
    "isin": ["financial_instrument_identifying_data", "isin"],
}


def load_eet(data: bytes, name: str) -> tuple[dict, dict, list[str]]:
    """Return (values for first instrument row, column match table, warnings)."""
    raw = read_table(data, name)
    warnings: list[str] = []
    if raw.empty:
        raise ValueError("EET file has no rows.")
    cols = {c: str(c).strip().lower() for c in raw.columns}
    matched: dict[str, str] = {}
    for key, kws in EET_KEYWORDS.items():
        for col, low in cols.items():
            if any(kw in low for kw in kws):
                matched[key] = col
                break
    row = raw.iloc[0]
    values: dict = {}
    for key, col in matched.items():
        val = row[col]
        if pd.isna(val):
            continue
        values[key] = val
    if len(raw) > 1:
        warnings.append(f"EET has {len(raw)} rows; only the first instrument is audited. Filter the file to one ISIN for a precise result.")
    if not matched:
        warnings.append("No EET columns recognised. Column names are matched by keyword; check the header row is the first row.")
    return values, matched, warnings


def eet_article(values: dict) -> Optional[str]:
    v = str(values.get("sfdr_product_type", "")).strip()
    if not v:
        return None
    m = re.search(r"\b(6|8|9)\b", v)
    return m.group(1) if m else None
