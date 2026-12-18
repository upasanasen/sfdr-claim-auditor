"""Shared data structures."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}
SEVERITY_WEIGHT = {"high": 12, "medium": 6, "low": 2, "info": 0}


@dataclass
class Finding:
    rule_id: str
    category: str          # claims | naming | consistency | dnsh | portfolio | pai | sfdr2
    severity: str          # high | medium | low | info
    title: str
    detail: str
    evidence: str = ""     # verbatim excerpt or data point
    location: str = ""     # page / source / row
    basis: str = ""        # regulatory reference
    recommendation: str = ""
    forward_looking: bool = False   # True for SFDR 2.0 provisional-agreement checks

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Document:
    name: str
    kind: str              # prospectus | periodic | website | marketing | factsheet | other
    text: str
    pages: list[str] = field(default_factory=list)

    def locate(self, offset: int) -> str:
        """Return a human-readable location (page number) for a character offset."""
        if not self.pages:
            return self.name
        running = 0
        for i, p in enumerate(self.pages, start=1):
            running += len(p) + 1
            if offset < running:
                return f"{self.name}, p.{i}"
        return f"{self.name}, p.{len(self.pages)}"


@dataclass
class FundProfile:
    fund_name: str = ""
    declared_article: Optional[str] = None      # "6" | "8" | "9" | None
    min_sustainable_investment_pct: Optional[float] = None
    aligned_min_pct: Optional[float] = None             # '#1 Aligned with E/S characteristics' minimum
    min_taxonomy_aligned_pct: Optional[float] = None
    considers_pai: Optional[bool] = None
    claims_fossil_free: bool = False
    claims_impact: bool = False
    claims_net_zero: bool = False
    name_terms: dict = field(default_factory=dict)   # family -> [matched terms]


@dataclass
class AuditResult:
    profile: FundProfile
    findings: list[Finding]
    portfolio_summary: dict = field(default_factory=dict)
    pai_summary: dict = field(default_factory=dict)

    @property
    def score(self) -> int:
        """Claim consistency score, 100 = no issues found. Not a compliance verdict."""
        penalty = sum(SEVERITY_WEIGHT[f.severity] for f in self.findings if not f.forward_looking)
        return max(0, 100 - penalty)

    def sorted_findings(self) -> list[Finding]:
        return sorted(self.findings, key=lambda f: (f.forward_looking, SEVERITY_ORDER[f.severity], f.category))
