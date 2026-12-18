# SFDR Greenwashing & Claim Consistency Auditor

**The second pair of eyes before a sustainability claim goes live.**

A rule-based scanner that ingests what an investor sees about a fund (prospectus or pre-contractual annex, periodic report, website disclosure, marketing copy) and what the fund actually holds (holdings table, FinDatEx EET), and flags where the two diverge under the EU Sustainable Finance Disclosure Regulation.

Built for asset-manager compliance teams, distributors and LP due-diligence analysts who need a fast, traceable first pass. Every finding cites the regulatory provision it rests on, quotes the evidence, and states what would close the gap.

> **Live app:** deployed on Streamlit Community Cloud (link in the repository sidebar).
> Switch on *Load the worked sample* to see every rule fire on a synthetic Article 8 fund.

---

## What it checks

| Family | Tests | Basis |
|---|---|---|
| **Claim language** | Absolute claims ("100% sustainable", "fully ESG-aligned"), zero-harm and neutrality claims, net-zero without a dated target, guarantees, superlatives, "fossil-free", and vague terms used without a metric, threshold or binding element in the same sentence | SFDR Art. 13(1); UCITS Dir. Art. 77, AIFMD Art. 23, MiFID II Art. 24(3); ESMA Final Report on Greenwashing (ESMA36-287652198-2699, June 2024) |
| **Status consistency** | Article 8 product using objective or impact language; Article 9 product below 100% sustainable investments or disregarding PAI; Article 6 product with ESG terms in its name or marketing | SFDR Art. 6, 8, 9; ESAs consolidated Q&A JC 2023 18 |
| **Fund name** | ESMA term families (environmental, social, governance, sustainability, transition, impact), the 80% minimum, PAB vs CTB exclusions, "meaningful" sustainable investments for sustainability terms, measurable impact and transition paths, strictest-regime rule for combined terms | ESMA Guidelines on funds' names using ESG or sustainability-related terms (ESMA34-1592494965-657), applicable 21 Nov 2024 (new funds) and 21 May 2025 (existing funds) |
| **DNSH and governance** | DNSH answer quality, PAI indicators inside the DNSH test, OECD Guidelines / UNGP alignment, good-governance policy against the four statutory criteria, Annex II/III template completeness | SFDR Art. 2(17); Commission Delegated Regulation (EU) 2022/1288 Art. 14 to 19 and Annexes II to V |
| **Portfolio** | Sustainable-investment and Taxonomy shortfalls against commitments, fossil exposure against "fossil-free" and net-zero claims, PAB/CTB exclusion screen holding by holding, aligned share against the 80% (ESMA) and 70% (SFDR 2.0) thresholds | Delegated Regulation (EU) 2020/1818 Art. 12(1); 2022/1288 |
| **PAI** | "Considers PAI" without any indicator named, EET versus prospectus mismatches (product type, minimum SI, PAI consideration), fossil-free claim against PAI 4, GHG figures without scopes | SFDR Art. 7; 2022/1288 Annex I Table 1 |
| **SFDR 2.0 readiness** | Indicative future category, 70% threshold, ESG and impact terms reserved for categorised products, per-category exclusions and PAI sets | Provisional political agreement between Council and Parliament, 19 Nov 2026, on the Commission proposal of 20 Nov 2025 |

The template parser recognises the mandatory Annex II/III question headings and evaluates each **answer**, so a heading such as *"Does this financial product have a sustainable investment objective?"* is never mistaken for an Article 9 claim.

## Inputs

| Input | Format | Notes |
|---|---|---|
| Prospectus / pre-contractual annex | PDF, TXT | Text layer required (no OCR yet) |
| Periodic report annex | PDF, TXT | |
| Marketing, factsheet, website copy | PDF, TXT, pasted text, URL | URL fetch reads HTML and PDF |
| Holdings | CSV, XLSX | Needs a `weight` column. Optional: `esg_aligned`, `sustainable_investment`, `taxonomy_aligned_pct`, `revenue_coal_pct`, `revenue_oil_pct`, `revenue_gas_pct`, `revenue_power_pct`, `controversial_weapons`, `tobacco`, `ungc_violation`, `ghg_intensity`, `sector` |
| EET (European ESG Template) | CSV, XLSX | Columns matched by keyword, so files from EET v1.1.1 to v1.1.3 load without a fixed schema. Filter to one ISIN. The app shows the match table; confirm it against your file |

Start with public disclosures. Private holdings and EET files can be added later; nothing is stored server-side beyond the session.

## Model-assisted layer (optional, no-cost tier)

The deterministic engine never depends on a language model. If an API key is supplied, two extras switch on:

1. a **second opinion** per high/medium claim finding: the model is shown the passage the rule saw and asked to quote any substantiation present and rate how misleading the claim is to a retail reader;
2. a **120-word executive summary** written only from the rule findings.

The client speaks the plain `/v1/chat/completions` HTTP protocol and imports no vendor SDK, so any compatible endpoint works. It has been set up by default for a no-cost tier that requires no payment card (`https://api.groq.com/openai/v1`; create a key at console.groq.com and check the limits page for your organisation's current caps). Put the key in `.streamlit/secrets.toml` or the app sidebar. Model outputs are labelled *model-assisted, unverified* in the UI and the report.

## Run locally

```bash
git clone https://github.com/upasanasen/sfdr-claim-auditor
cd sfdr-claim-auditor
pip install -r requirements.txt
streamlit run app.py
pytest -q          # 8 tests, including a clean annex that must produce no high finding
```

## Deploy

Streamlit Community Cloud: new app → this repository → `app.py`. Paste the contents of `.streamlit/secrets.toml.example` (with your key) into the Secrets box if you want the model layer.

## Output

- On-screen findings grouped by **current regime** and **SFDR 2.0 readiness**, each with severity, evidence, location (page), regulatory basis and recommendation
- **Claim consistency score** (0 to 100; forward-looking items do not affect it)
- Portfolio tab: aligned share, sustainable-investment share, fossil exposure, PAB/CTB breach table, top 10
- **Markdown** and **JSON** export for audit trails

## Method notes and limits

- The term lists follow ESMA's examples; ESMA gives examples, not an exhaustive list, so edge cases will exist. Extend `sfdr_auditor/lexicon.py`.
- The 80% / 70% tests rely on the `esg_aligned` tag in the holdings file. The tool does not decide alignment for you.
- PAB revenue thresholds are applied as stated in Art. 12(1)(d) to (g) of Regulation 2020/1818 (1% coal and lignite, 10% oil, 50% gas, 50% power above 100 gCO2e/kWh). The "new fossil fuel project developers" exclusion in SFDR 2.0 needs a data field the tool does not yet read.
- Sample EET field codes in `samples/sample_eet_subset.csv` are illustrative; the parser matches on keywords, not codes.
- The SFDR 2.0 checks encode the provisional agreement as reported by the Council press release and law-firm analyses. Several points (Taxonomy safe-harbour levels, the exact phase-in, the 10% "central element" test) are unconfirmed in the agreed text and are labelled accordingly. The rules will be revised when the Official Journal text is published; application is two years after entry into force, so not before 2029.
- Scanned PDFs need OCR before upload.
- This is a screening tool, not legal advice. It does not establish compliance or non-compliance.

## Roadmap

- Periodic Annex IV/V parser: actual vs committed shares, indicator performance tables
- Article 10 website checker for the full product list of a manager
- OCR for scanned annexes
- UK SDR label rules alongside SFDR
- Batch mode across a fund range with a CSV summary

## Sources

- Regulation (EU) 2019/2088 (SFDR), Art. 2(17), 6 to 10, 13
- Commission Delegated Regulation (EU) 2022/1288 (SFDR RTS), Annexes I to V
- Commission Delegated Regulation (EU) 2020/1818 (Climate benchmark standards), Art. 12
- Regulation (EU) 2020/852 (Taxonomy), Art. 5 to 7
- ESMA, Guidelines on funds' names using ESG or sustainability-related terms, ESMA34-1592494965-657, 21 Aug 2024
- ESMA, Final Report on Greenwashing, ESMA36-287652198-2699, 4 June 2024
- ESMA, Report on the impact of the fund-naming guidelines, 17 Dec 2025
- ESAs, Consolidated questions and answers on the SFDR and the SFDR Delegated Regulation, JC 2023 18
- European Commission, Proposal for a Regulation amending SFDR, COM(2025) 20 Nov 2025
- Council of the EU, press release on the provisional agreement on the SFDR review, 19 Nov 2026
- FinDatEx, European ESG Template V1.1.3

## Author

Upasana Sen. Sustainability and ESG professional (MSc Environmental Studies & Sustainability Science, Lund University). This tool grows out of CSRD/ESRS claim-screening work on The Disclosure Desk.

MIT licence.
