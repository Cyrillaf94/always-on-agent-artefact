import json
from types import SimpleNamespace as NS

from ops_agent.compliance import RULES, check_contract, write_compliance_reports


class FakeClient:
    def __init__(self, payload):
        self.calls = []
        self.messages = self
        self.payload = payload

    def create(self, **kw):
        self.calls.append(kw)
        return NS(content=[NS(type="tool_use", name="submit_compliance", input=self.payload)])


def payload():
    return {
        "contract": "x",
        "vendor": "Acme",
        "findings": [
            {"rule": "data_residency", "status": "violation", "evidence": "US", "explanation": "e"},
            {"rule": "audit_rights", "status": "compliant", "evidence": "60d", "explanation": "ok"},
        ],
        "overall": "non_compliant",
        "risk_score": 6,
    }


def test_check_contract_forced_tool_and_backfill():
    c = FakeClient(payload())
    r = check_contract(c, "acme.md", "text", "policy")
    assert c.calls[0]["tools"][0]["name"] == "submit_compliance"
    assert r["contract"] == "acme.md"
    assert [f["rule"] for f in r["findings"]] == RULES
    miss = [f for f in r["findings"] if f["rule"] == "governing_law"][0]
    assert miss["status"] == "needs_review" and miss["explanation"] == "not assessed"


def test_write_reports(tmp_path):
    c = FakeClient(payload())
    r = check_contract(c, "acme.md", "t", "p")
    p = write_compliance_reports([r], tmp_path)
    assert p == tmp_path / "compliance_summary.md"
    data = json.loads((tmp_path / "compliance" / "acme.json").read_text())
    assert data["contract"] == "acme.md"
    md = p.read_text()
    assert "❌" in md and "✅" in md and "⚠️" in md
    assert "data_residency" in md and "risk_score" in md and "6/10" in md
