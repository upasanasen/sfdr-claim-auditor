"""Optional model-assisted layer.

Talks to any chat-completions endpoint that follows the widely used
`/v1/chat/completions` JSON protocol, using plain HTTP. No vendor SDK is
imported. Configure base URL, model and key in Streamlit secrets or the
sidebar. The deterministic rule engine never depends on this module.

Tested against a no-cost tier that needs no payment card:
  base_url = https://api.groq.com/openai/v1   model = openai/gpt-oss-20b
Any other compatible endpoint works the same way.
"""
from __future__ import annotations

import json
from typing import Optional

import requests

from .model import Document, Finding

DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "openai/gpt-oss-20b"

SYSTEM = (
    "You are a second-line reviewer for EU fund sustainability disclosures (SFDR, ESMA fund-naming "
    "guidelines). You never invent facts. You answer only from the excerpt supplied. "
    "Return strict JSON."
)


class LLMClient:
    def __init__(self, api_key: str, base_url: str = DEFAULT_BASE_URL, model: str = DEFAULT_MODEL, timeout: int = 60):
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def chat(self, messages: list[dict], max_tokens: int = 700, temperature: float = 0.0) -> str:
        resp = requests.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            json={"model": self.model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature},
            timeout=self.timeout,
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"Endpoint returned {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        return data["choices"][0]["message"]["content"]

    def test(self) -> str:
        return self.chat([{"role": "user", "content": "Reply with the single word OK."}], max_tokens=5)


def _context_for(finding: Finding, docs: list[Document], width: int = 1500) -> str:
    """Pull the passage around the evidence so the model sees what the rule saw."""
    ev = finding.evidence.split("\n")[0].strip("• ").rstrip("…")[:80]
    for d in docs:
        i = d.text.find(ev) if ev else -1
        if i >= 0:
            return d.text[max(0, i - width // 2): i + width // 2]
    # fall back to the start of the first prospectus-type document
    for d in docs:
        if d.kind in ("prospectus", "periodic"):
            return d.text[:width]
    return docs[0].text[:width] if docs else ""


def second_opinion(client: LLMClient, finding: Finding, docs: list[Document]) -> Optional[dict]:
    ctx = _context_for(finding, docs)
    prompt = (
        f"Rule finding:\nTitle: {finding.title}\nDetail: {finding.detail}\nEvidence: {finding.evidence[:400]}\n\n"
        f"Document excerpt:\n\"\"\"\n{ctx}\n\"\"\"\n\n"
        "Task: 1) Does the excerpt contain wording that substantiates or qualifies the flagged claim "
        "(a percentage, metric, exclusion, threshold, dated target)? Quote it verbatim or write null. "
        "2) Rate how misleading the claim is to a retail reader on a 0 to 3 scale (0 none, 3 severe). "
        "3) One sentence of rationale.\n"
        "Return JSON: {\"substantiation\": string|null, \"misleading_score\": int, \"rationale\": string}"
    )
    try:
        raw = client.chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}], max_tokens=400)
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.strip("`")
            raw = raw[raw.find("{"):]
        return json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)[:200]}


def executive_summary(client: LLMClient, fund_name: str, article: str | None, findings: list[Finding]) -> str:
    bullets = "\n".join(f"- [{f.severity}] {f.title}" for f in findings[:15])
    prompt = (
        f"Fund: {fund_name}\nDeclared SFDR status: Article {article or 'unknown'}\n"
        f"Rule-engine findings (already verified against the documents):\n{bullets}\n\n"
        "Write a 120-word executive summary for a compliance officer: lead with the two most consequential "
        "inconsistencies, state what evidence would close each, and end with one line on SFDR 2.0 readiness. "
        "No new facts, no praise, no hedging phrases. Plain prose, no bullet points."
    )
    return client.chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}], max_tokens=350, temperature=0.2)
