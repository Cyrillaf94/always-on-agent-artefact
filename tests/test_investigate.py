from types import SimpleNamespace as NS

from ops_agent.data import load_deploys, load_issues, load_runbooks
from ops_agent.investigate import investigate


class ScriptedClient:
    def __init__(self, turns):
        self.turns = list(turns)
        self.calls = []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        return NS(content=self.turns.pop(0), stop_reason="tool_use")


def tool(name, input, id):
    return NS(type="tool_use", name=name, input=input, id=id)


def test_agent_uses_tools_then_submits():
    issue = next(i for i in load_issues() if i["id"] == "PROD-4521")
    verdict = {"issue_id": "PROD-4521", "category": "incident", "severity": "P0", "summary": "s"}
    client = ScriptedClient([
        [NS(type="text", text="Checking deploys and the runbook."),
         tool("list_recent_deploys", {"before": issue["opened_at"]}, "t1"),
         tool("read_runbook", {"name": "payment-service-degraded.md"}, "t2")],
        [tool("get_deploy", {"service": "payment-service", "version": "v4.8.2"}, "t3")],
        [tool("submit_triage", verdict, "t4")],
    ])
    events = []
    r = investigate(client, issue, load_deploys(), load_runbooks(), [], on_event=events.append)

    assert r["severity"] == "P0"
    assert r["agent_turns"] == 3
    assert [s["tool"] for s in r["agent_steps"]] == ["list_recent_deploys", "read_runbook", "get_deploy"]
    assert "payment-service v4.8.2" in r["agent_steps"][0]["summary"]
    assert events[0]["kind"] == "thought"
    second_turn_results = client.calls[1]["messages"][2]["content"]
    assert {b["tool_use_id"] for b in second_turn_results} == {"t1", "t2"}
    assert "PaymentService.java:142" in second_turn_results[1]["content"]


def test_agent_unknown_runbook_reports_error():
    issue = next(i for i in load_issues() if i["id"] == "PROD-4498")
    client = ScriptedClient([
        [tool("read_runbook", {"name": "nope.md"}, "a")],
        [tool("submit_triage", {"severity": "P2"}, "b")],
    ])
    r = investigate(client, issue, load_deploys(), load_runbooks(), [])
    assert r["agent_steps"][0]["summary"] == "nope.md: not found"
    assert r["issue_id"] == "PROD-4498"
