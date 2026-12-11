from types import SimpleNamespace

from ops_agent.client import make_client
from ops_agent.triage import render_triage_markdown, triage_issue

RESULT = {
    "issue_id": "PROD-4487",
    "category": "incident",
    "severity": "P1",
    "suspected_deploys": [
        {"service": "payment-service", "version": "v4.8.2", "confidence": 0.9,
         "rationale": "NPE in PaymentService.java:142 changed by guest checkout"},
    ],
    "runbook": "payment-service-degraded.md",
    "root_cause": "Guest checkout path NPE enabled by tenant flag",
    "recommended_fix": ["Disable flag for Acme", "Roll back to v4.8.1"],
    "rollback_recommended": True,
    "notify": ["#payments-oncall", "CSM"],
    "summary": "Acme checkout broken by v4.8.2.",
}


class FakeMessages:
    def __init__(self):
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        block = SimpleNamespace(type="tool_use", name="submit_triage", input=dict(RESULT))
        return SimpleNamespace(content=[SimpleNamespace(type="text", text="hi"), block])


def test_triage_issue_uses_submit_tool():
    client = SimpleNamespace(messages=FakeMessages())
    issue = {"id": "PROD-4487", "title": "checkout broken"}
    cands = [{"service": "payment-service", "version": "v4.8.2", "score": 8, "reasons": ["file match"]}]
    runbooks = {"payment-service-degraded.md": "RUNBOOK TEXT"}
    out = triage_issue(client, issue, cands, [("payment-service-degraded.md", 3)], runbooks)
    assert out == RESULT
    kw = client.messages.kwargs
    assert kw["tools"][0]["name"] == "submit_triage"
    assert kw["tools"][0]["name"] == "submit_triage"
    assert "RUNBOOK TEXT" in kw["messages"][0]["content"]


def test_render_markdown():
    md = render_triage_markdown([RESULT])
    assert "| PROD-4487 | incident | P1 | payment-service v4.8.2 (0.90)" in md
    assert "## PROD-4487" in md
    assert "1. Disable flag for Acme" in md
    assert "#payments-oncall" in md


def test_make_client_prefers_dotenv(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "shell-key")
    env = tmp_path / ".env"
    env.write_text("ANTHROPIC_API_KEY=sk-ant-fake-dotenv\n")
    client = make_client(env_path=env)
    assert client.api_key == "sk-ant-fake-dotenv"


def test_make_client_ignores_shell_key(tmp_path, monkeypatch):
    import pytest
    from ops_agent.client import make_client
    monkeypatch.setenv("ANTHROPIC_API_KEY", "shell-key")
    env = tmp_path / ".env"
    env.write_text("OTHER=1\n")
    with pytest.raises(RuntimeError):
        make_client(env_path=env)
