from __future__ import annotations

import json
from typing import Callable

from ops_agent.client import MODEL
from ops_agent.correlate import candidate_deploys, match_runbooks
from ops_agent.triage import SYSTEM, TRIAGE_TOOL, _decode_json_strings, _deploy_brief

AGENT_SYSTEM = SYSTEM + (
    " You are working as an autonomous investigator with tools. Investigate before concluding: "
    "look at deploys that happened before the issue opened, inspect the most suspicious ones, "
    "read the most relevant runbook, and check other open issues for a shared root cause. "
    "Call several tools in one turn when they are independent. Keep it to a few turns, then call submit_triage."
)

TOOLS = [
    {
        "name": "list_recent_deploys",
        "description": "List deploys made before a timestamp within a time window, ranked by heuristic relevance to the issue.",
        "input_schema": {
            "type": "object",
            "properties": {
                "before": {"type": "string", "description": "ISO timestamp, usually the issue's opened_at"},
                "window_hours": {"type": "number", "description": "Look-back window, default 72"},
            },
            "required": ["before"],
        },
    },
    {
        "name": "get_deploy",
        "description": "Full details of a deploy: summary, files changed, rollback availability, last known good version.",
        "input_schema": {
            "type": "object",
            "properties": {"service": {"type": "string"}, "version": {"type": "string"}},
            "required": ["service"],
        },
    },
    {
        "name": "search_runbooks",
        "description": "Rank runbooks by relevance to a free-text query (symptoms, service names, errors).",
        "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    },
    {
        "name": "read_runbook",
        "description": "Read the full text of a runbook by filename.",
        "input_schema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
    },
    {
        "name": "list_open_issues",
        "description": "List the other open issues (id, title, opened_at, body excerpt) to spot shared root causes.",
        "input_schema": {"type": "object", "properties": {}},
    },
    TRIAGE_TOOL,
]


class Toolbox:
    def __init__(self, issue: dict, deploys: list[dict], runbooks: dict[str, str], related: list[dict]):
        self.issue = issue
        self.deploys = deploys
        self.runbooks = runbooks
        self.related = related

    def run(self, name: str, args: dict) -> tuple[str, str]:
        if name == "list_recent_deploys":
            probe = {**self.issue, "opened_at": args.get("before") or self.issue.get("opened_at")}
            found = candidate_deploys(probe, self.deploys, window_hours=float(args.get("window_hours") or 72))
            names = ", ".join(f"{d['service']} {d['version']}" for d in found[:3]) or "none"
            return json.dumps([_deploy_brief(d) for d in found]), f"{len(found)} deploys in window: {names}"
        if name == "get_deploy":
            svc, ver = args.get("service"), args.get("version")
            match = [d for d in self.deploys if d["service"] == svc and (not ver or d["version"] == ver)]
            if not match:
                return json.dumps({"error": f"no deploy for {svc} {ver or ''}".strip()}), f"{svc}: not found"
            d = match[0]
            rb = "rollback available" if d.get("rollback_available") else "NO rollback"
            return json.dumps(d), f"{d['service']} {d['version']}: {len(d.get('files_changed', []))} files, {rb}"
        if name == "search_runbooks":
            ranked = match_runbooks({"title": args.get("query", ""), "body": ""}, self.runbooks)
            top = ranked[0][0] if ranked else "none"
            return json.dumps([{"name": n, "score": round(s, 2)} for n, s in ranked]), f"best match: {top}"
        if name == "read_runbook":
            rb = str(args.get("name", ""))
            text = self.runbooks.get(rb)
            if text is None:
                return json.dumps({"error": f"unknown runbook {rb}", "available": list(self.runbooks)}), f"{rb}: not found"
            return text, f"read {rb} ({len(text.splitlines())} lines)"
        if name == "list_open_issues":
            items = [{"id": o.get("id"), "title": o.get("title"), "opened_at": o.get("opened_at"),
                      "body": str(o.get("body", ""))[:300]} for o in self.related]
            return json.dumps(items), f"{len(items)} other open issues"
        return json.dumps({"error": f"unknown tool {name}"}), f"unknown tool {name}"


def _prompt(issue: dict) -> str:
    return (
        "A new production ticket just arrived. Investigate it with your tools, then call submit_triage.\n\n"
        "## Ticket\n```json\n" + json.dumps(issue, indent=2) + "\n```"
    )


def investigate(client, issue: dict, deploys: list[dict], runbooks: dict[str, str], related: list[dict] | None = None,
                on_event: Callable[[dict], None] | None = None, model: str = MODEL, max_turns: int = 8) -> dict:
    emit = on_event or (lambda e: None)
    box = Toolbox(issue, deploys, runbooks, related or [])
    messages: list[dict] = [{"role": "user", "content": _prompt(issue)}]
    steps: list[dict] = []
    for turn in range(max_turns):
        resp = client.messages.create(model=model, max_tokens=4000, system=AGENT_SYSTEM, tools=TOOLS, messages=messages)
        messages.append({"role": "assistant", "content": resp.content})
        results, final = [], None
        for block in resp.content:
            kind = getattr(block, "type", None)
            if kind == "text" and block.text.strip():
                emit({"kind": "thought", "text": block.text.strip()[:280], "turn": turn + 1})
            elif kind == "tool_use" and block.name == "submit_triage":
                final = _decode_json_strings(dict(block.input))
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": "recorded"})
            elif kind == "tool_use":
                args = dict(block.input)
                out, summary = box.run(block.name, args)
                step = {"tool": block.name, "input": args, "summary": summary, "turn": turn + 1}
                steps.append(step)
                emit({"kind": "tool", **step})
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": out})
        if final is not None:
            final.setdefault("issue_id", issue.get("id"))
            final["agent_steps"] = steps
            final["agent_turns"] = turn + 1
            return final
        if results:
            messages.append({"role": "user", "content": results})
        else:
            messages.append({"role": "user", "content": "Conclude now by calling submit_triage."})
    raise RuntimeError(f"Agent did not submit a triage for {issue.get('id')} within {max_turns} turns")
