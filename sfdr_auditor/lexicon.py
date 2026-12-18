"""Term lexicons used by the rule engine.

Term families follow the structure of the ESMA Guidelines on funds' names using
ESG or sustainability-related terms (ESMA34-1592494965-657, applicable from
21 November 2024; existing funds from 21 May 2025). ESMA gives examples rather
than an exhaustive list, so the lists below are a reasoned interpretation and
can be extended in a fork.
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# ESMA naming-guideline term families
# ---------------------------------------------------------------------------
NAME_TERM_FAMILIES: dict[str, list[str]] = {
    # ESMA examples: "green", "environmental", "climate", plus abbreviations "ESG" and "SRI" (para. 16).
    "environmental": [
        "green", "environment", "environmental", "climate", "carbon", "low carbon",
        "low-carbon", "net zero", "net-zero", "clean energy", "clean", "renewable", "renewables",
        "eco", "ecology", "ecological", "biodiversity", "nature", "planet", "ocean",
        "circular", "decarbonisation", "decarbonization", "energy transition", "esg", "sri",
        "responsible", "solar", "wind", "hydrogen",
    ],
    # ESMA examples: "social", "equality" (para. 18). "Equity" is deliberately excluded: it is an asset class.
    "social": [
        "social", "equality", "inclusion", "inclusive", "diversity", "gender",
        "community", "human rights", "wellbeing", "well-being", "affordable housing",
    ],
    # ESMA examples: "governance", "controversies" (para. 18).
    "governance": ["governance", "stewardship", "controversies"],
    # ESMA: terms derived from "sustainable" (para. 17).
    "sustainability": ["sustainable", "sustainability", "sustainably", "sdg", "sustainable development"],
    # ESMA examples: "transition", "transitioning", "improving", "progress", "evolution", "transformation" (para. 19 and 21).
    "transition": ["transition", "transitioning", "transitional", "improving", "progress", "evolution", "transformation", "net zero pathway"],
    # ESMA examples: "impact", "impact investing" (para. 21).
    "impact": ["impact", "impact investing", "impact-driven"],
}

# Exclusion regime each family triggers under the ESMA Guidelines (para. 16 to 21).
FAMILY_REQUIREMENTS: dict[str, dict] = {
    "environmental": {"exclusions": "PAB", "extra": None},
    "impact": {"exclusions": "PAB", "extra": "investments made with the objective to generate a positive, measurable social or environmental impact alongside a financial return"},
    "sustainability": {"exclusions": "PAB", "extra": "commit to invest meaningfully in sustainable investments (Art. 2(17) SFDR)"},
    "transition": {"exclusions": "CTB", "extra": "investments on a clear and measurable path to social or environmental transition"},
    "social": {"exclusions": "CTB", "extra": None},
    "governance": {"exclusions": "CTB", "extra": None},
}

# ---------------------------------------------------------------------------
# Claim language
# ---------------------------------------------------------------------------
# Absolute or unqualified claims: these are the phrases supervisors single out
# (see ESMA Final Report on Greenwashing, June 2024, and the ESAs' May 2023
# progress reports) because they are rarely substantiable in full.
ABSOLUTE_CLAIM_PATTERNS: list[tuple[str, str]] = [
    (r"\b100\s?%\s+(sustainable|green|esg|responsible|ethical|clean)", "absolute_percentage"),
    (r"\b(fully|entirely|completely|wholly|purely)\s+(sustainable|green|esg[- ]aligned|responsible|ethical|clean|climate[- ]neutral)", "absolute_adverb"),
    (r"\b(all|every)\s+(of\s+)?(our\s+|the\s+)?(investments?|holdings?|companies|portfolio)\s+(are|is)\s+(sustainable|green|esg[- ]aligned|responsible|ethical|clean)", "absolute_scope"),
    (r"\bzero\s+(negative\s+)?(impact|harm|emissions|carbon)", "zero_claim"),
    (r"\bno\s+(negative|adverse)\s+(impact|effect)s?", "no_harm_claim"),
    (r"\b(does|do)\s+not\s+(cause|do)\s+(any\s+)?(significant\s+)?harm\b", "no_harm_claim"),
    (r"\b(carbon|climate)[- ]?(neutral|positive)\b", "neutrality_claim"),
    (r"\bnet[- ]zero\b(?![^.]{0,80}\b(20[2-9]\d|2100|target|pathway|trajectory|by)\b)", "net_zero_without_target"),
    (r"\b(guarantee[ds]?|guaranteeing|assured?)\s+[^.]{0,50}(impact|sustainab|return|outcome|transition|climate|green|planet)", "guarantee_claim"),
    (r"\b(fossil[- ]fuel[- ]free|fossil[- ]free|free\s+(of|from)\s+fossil)", "fossil_free_claim"),
    (r"\b(the\s+)?(most|greenest|cleanest|leading|best)\s+(sustainable|green|esg|responsible)\s+(fund|strategy|portfolio|choice|option)", "superlative_claim"),
    (r"\b(esg|sustainability)\s+leader\b", "superlative_claim"),
    (r"\bsaves?\s+the\s+planet\b|\bchang(e|ing)\s+the\s+world\b", "hyperbole"),
]

# Vague terms that need a binding element, metric or percentage nearby.
VAGUE_TERMS: list[str] = [
    "sustainable", "green", "responsible", "ethical", "esg-friendly", "esg friendly",
    "environmentally friendly", "eco-friendly", "positive impact", "makes a difference",
    "better world", "future-proof", "climate-friendly", "planet-friendly", "conscious",
    "purpose-driven", "values-based", "clean", "sustainability-focused",
]

# Words that count as substantiation when they appear in the same sentence.
SUBSTANTIATION_PATTERNS = re.compile(
    r"(\d+(\.\d+)?\s?%|\bpercent\b|\bminimum\b|\bat least\b|\bbinding\b|\bthreshold\b|"
    r"\bindicator\b|\bmetric\b|\bmeasured?\b|\bscope\s?[123]\b|\btco2|\bgco2|\bkwh\b|"
    r"\bexclu(de|sion)s?\b|\bscreen(ed|ing)\b|\btaxonomy\b|\bpai\b|\bprincipal adverse\b|"
    r"\bsustainable investments? as defined\b|\barticle\s+2\(17\)|\bsbti\b|\bscience[- ]based\b)",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# SFDR status detection
# ---------------------------------------------------------------------------
ARTICLE_PATTERNS: dict[str, list[str]] = {
    "9": [
        r"\barticle\s*9\b", r"\bart\.?\s*9\b",
        r"has\s+(a\s+)?sustainable\s+investment\s+as\s+(its\s+)?objective",
        r"sustainable\s+investment\s+objective",
    ],
    "8": [
        r"\barticle\s*8\b", r"\bart\.?\s*8\b",
        r"promotes?\s+(environmental|social)(\s+(and|or|and/or)\s+(environmental|social))?\s+characteristics",
        r"promotes?\s+e/?s\s+characteristics",
    ],
    "6": [r"\barticle\s*6\b", r"\bart\.?\s*6\b", r"does\s+not\s+promote\s+environmental\s+or\s+social\s+characteristics"],
}

# Mandatory template headings (Annex II / III pre-contractual, Annex IV / V periodic
# of Commission Delegated Regulation (EU) 2022/1288). Presence is a proxy for a
# compliant disclosure structure; absence in a prospectus annex is a gap.
TEMPLATE_QUESTIONS: dict[str, list[str]] = {
    "annex_precontractual": [
        r"does this financial product have a sustainable investment objective",
        r"what environmental and/or social characteristics are promoted",
        r"what sustainability indicators are used",
        r"does this financial product consider principal adverse impacts",
        r"what investment strategy does this financial product follow",
        r"what is the asset allocation planned",
        r"how do(es)? the sustainable investments? .{0,40}not cause significant harm",
        r"what is the policy to assess good governance",
        r"minimum (extent|proportion) .{0,60}(taxonomy|sustainable investments)",
    ],
    "annex_periodic": [
        r"to what extent (was|were) the sustainable investment objective .{0,40}met",
        r"to what extent were the environmental and/or social characteristics .{0,40}met",
        r"how did the sustainability indicators perform",
        r"what were the top investments",
        r"what was the proportion of sustainability-related investments",
        r"how did this financial product consider principal adverse impacts",
    ],
}

# DNSH and good governance evidence patterns
DNSH_PATTERNS: dict[str, str] = {
    "dnsh_statement": r"do(es)? not (cause )?significant(ly)? harm|dnsh|do no significant harm",
    "pai_indicators_in_dnsh": r"(indicators? for )?adverse impacts? .{0,80}(taken into account|considered|used)|annex i .{0,40}(table|indicator)",
    "minimum_safeguards": r"oecd guidelines for multinational enterprises|un guiding principles|ungp|ilo .{0,20}(convention|declaration)|international bill of human rights",
    "good_governance": r"good governance|sound management structures?|employee relations|remuneration of staff|tax compliance",
    "taxonomy_alignment": r"taxonomy[- ]aligned|taxonomy alignment|regulation \(eu\) 2020/852|eu taxonomy",
    "engagement_policy": r"engagement policy|stewardship|proxy voting|voting policy",
    "exclusion_policy": r"exclusion (list|policy|criteria)|excluded sectors?|negative screening|we exclude|are excluded",
}

PAI_PATTERNS: dict[str, str] = {
    "considers_pai_yes": r"(consider|take[sn]? into account)s? (the )?principal adverse impacts?|pai indicators? (are|is) (considered|used)|\bconsiders? pai\b",
    "considers_pai_no": r"(does|do) not (currently )?consider (the )?principal adverse impacts?|no consideration of (the )?principal adverse|not consider(ed)? pai",
    "ghg": r"\bghg\b|greenhouse gas|scope\s?[123]|tco2e?",
    "carbon_footprint": r"carbon footprint",
    "ghg_intensity": r"ghg intensity|carbon intensity|emissions intensity",
    "fossil_exposure": r"fossil fuel (sector|exposure|companies|involvement)|exposure to (companies active in )?(the )?fossil fuel",
    "biodiversity": r"biodiversity[- ]sensitive|negatively affecting biodiversity",
    "water": r"emissions to water",
    "hazardous_waste": r"hazardous waste",
    "ungc": r"un global compact|ungc|oecd guidelines",
    "gender_pay_gap": r"gender pay gap",
    "board_diversity": r"board gender diversity|gender diversity on boards?",
    "controversial_weapons": r"controversial weapons|anti-personnel mines|cluster munitions|biological weapons|chemical weapons",
}

# The 14 mandatory corporate PAI indicators of Annex I, Table 1 (Delegated Regulation 2022/1288).
PAI_TABLE1 = [
    "1. GHG emissions (Scope 1, 2, 3, total)", "2. Carbon footprint", "3. GHG intensity of investee companies",
    "4. Exposure to companies active in the fossil fuel sector", "5. Share of non-renewable energy consumption and production",
    "6. Energy consumption intensity per high impact climate sector", "7. Activities negatively affecting biodiversity-sensitive areas",
    "8. Emissions to water", "9. Hazardous waste and radioactive waste ratio",
    "10. Violations of UN Global Compact principles and OECD Guidelines", "11. Lack of processes to monitor compliance with UNGC/OECD",
    "12. Unadjusted gender pay gap", "13. Board gender diversity", "14. Exposure to controversial weapons",
]

# Paris-aligned Benchmark exclusions, Art. 12(1) Delegated Regulation (EU) 2020/1818.
PAB_EXCLUSIONS = {
    "controversial_weapons": {"label": "Controversial weapons", "threshold": None},
    "tobacco": {"label": "Tobacco cultivation and production", "threshold": None},
    "ungc_violation": {"label": "UNGC / OECD Guidelines violations", "threshold": None},
    "revenue_coal_pct": {"label": "Revenue from hard coal and lignite", "threshold": 1.0},
    "revenue_oil_pct": {"label": "Revenue from oil fuels", "threshold": 10.0},
    "revenue_gas_pct": {"label": "Revenue from gaseous fuels", "threshold": 50.0},
    "revenue_power_pct": {"label": "Revenue from electricity generation with GHG intensity >100 gCO2e/kWh", "threshold": 50.0},
}
# Climate Transition Benchmark exclusions are Art. 12(1)(a) to (c) only.
CTB_EXCLUSIONS = ["controversial_weapons", "tobacco", "ungc_violation"]
