from __future__ import annotations

import json

from .client import MODEL

TRIAGE_TOOL = {
    "name": "submit_triage",
    "description": "Submit the structured triage for one ops issue.",
    "input_schema": {
        "type": "object",
        "properties": {
            "issue_id": {"type": "string"},
            "category": {"type": "string", "enum": ["incident", "feature_request"]},
            "severity": {"type": "string", "enum": ["P0", "P1", "P2", "P3"]},
            "suspected_deploys": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "service": {"type": "string"},
                        "version": {"type": "string"},
                        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                        "rationale": {"type": "string"},
                    },
                    "required": ["service", "version", "confidence", "rationale"],
                },
            },
            "runbook": {"type": ["string", "null"]},
            "root_cause": {"type": "string"},
            "recommended_fix": {"type": "array", "items": {"type": "string"}},
            "rollback_recommended": {"type": "boolean"},
            "notify": {"type": "array", "items": {"type": "string"}},
            "summary": {"type": "string"},
        },
        "required": [
            "issue_id", "category", "severity", "suspected_deploys", "runbook",
            "root_cause", "recommended_fix", "rollback_recommended", "notify", "summary",
        ],
    },
}


def _decode_json_strings(d: dict) -> dict:
    for k, v in list(d.items()):
        if isinstance(v, str) and v.strip()[:1] in "[{":
            try:
                d[k] = json.loads(v)
            except ValueError:
                pass
    return d


SYSTEM = (
    "You are an always-on SRE triage agent. Correlate the issue with recent deploys "
    "and runbooks. Consider config/feature-flag deploys that may activate code paths for "
    "specific tenants. Be precise, cite evidence, and only blame deploys supported by the data. "
    "Set severity from the runbook's severity guide using the scope stated in THIS issue: "
    "do not downgrade an issue because you suspect it is linked to another ticket. "
    "Production errors spanning multiple regions on a revenue path are P0 unless the issue itself says one tenant. "
    "Always answer by calling submit_triage."
)


def _deploy_brief(d: dict) -> dict:
    keys = ("service", "version", "deployed_at", "summary", "files_changed",
            "rollback_available", "last_known_good", "score", "reasons")
    return {k: d[k] for k in keys if k in d}


def build_prompt(issue, candidates, runbook_matches, runbooks, related=None) -> str:
    parts = [
        "## Other open issues (link any that share the same root cause)\n```json\n" + json.dumps(related or [], indent=2) + "\n```",
        "## Issue\n```json\n" + json.dumps(issue, indent=2) + "\n```",
        "## Candidate deploys (pre-ranked by heuristics)\n```json\n"
        + json.dumps([_deploy_brief(c) for c in candidates], indent=2) + "\n```",
    ]
    for name, score in list(runbook_matches)[:2]:
        if name in runbooks:
            parts.append(f"## Runbook: {name} (match score {score})\n{runbooks[name]}")
    parts.append("Produce the triage via submit_triage. Use the runbook filename (or null).")
    return "\n\n".join(parts)


def triage_issue(client, issue, candidates, runbook_matches, runbooks, model=MODEL, attempts=2, related=None) -> dict:
    required = TRIAGE_TOOL["input_schema"]["required"]
    result = None
    for _ in range(attempts):
        resp = client.messages.create(
            model=model,
            max_tokens=4000,
            system=SYSTEM,
            tools=[TRIAGE_TOOL],
            tool_choice={"type": "auto"},
            messages=[{"role": "user", "content": build_prompt(issue, candidates, runbook_matches, runbooks, related)}],
        )
        for block in resp.content:
            if getattr(block, "type", None) == "tool_use" and block.name == "submit_triage":
                result = _decode_json_strings(dict(block.input))
                result.setdefault("issue_id", issue.get("id"))
                break
        if result and all(k in result for k in required):
            return result
    if result:
        return result
    raise RuntimeError(f"No submit_triage tool call returned for {issue.get('id')}")


def stub_triage(issue, candidates, runbook_matches) -> dict:
    top = candidates[:3]
    rb = runbook_matches[0][0] if runbook_matches else None
    return {
        "issue_id": issue.get("id"),
        "category": "incident",
        "severity": "P2",
        "suspected_deploys": [
            {"service": c.get("service"), "version": c.get("version"),
             "confidence": round(min(1.0, float(c.get("score", 0)) / 10), 2),
             "rationale": "; ".join(map(str, c.get("reasons", [])))}
            for c in top
        ],
        "runbook": rb,
        "root_cause": "(dry-run) not analysed",
        "recommended_fix": [f"Follow runbook {rb}"] if rb else [],
        "rollback_recommended": False,
        "notify": [],
        "summary": f"(dry-run) {issue.get('title', '')}",
    }


def _top_deploy(r: dict) -> str:
    ds = r.get("suspected_deploys") or []
    if not ds:
        return "-"
    d = max(ds, key=lambda x: x.get("confidence", 0))
    return f"{d.get('service')} {d.get('version')} ({d.get('confidence', 0):.2f})"


def render_triage_markdown(results: list[dict]) -> str:
    lines = [
        "# Triage summary", "",
        "| Issue | Category | Severity | Top suspected deploy | Runbook | Rollback |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r.get('issue_id')} | {r.get('category')} | {r.get('severity')} | "
            f"{_top_deploy(r)} | {r.get('runbook') or '-'} | "
            f"{'yes' if r.get('rollback_recommended') else 'no'} |"
        )
    for r in results:
        lines += ["", f"## {r.get('issue_id')} — {r.get('severity')} ({r.get('category')})", "",
                  r.get("summary", ""), "", f"**Root cause:** {r.get('root_cause', '')}", ""]
        if r.get("suspected_deploys"):
            lines.append("**Suspected deploys:**")
            for d in r["suspected_deploys"]:
                lines.append(f"- {d.get('service')} {d.get('version')} "
                             f"(confidence {d.get('confidence', 0):.2f}): {d.get('rationale', '')}")
            lines.append("")
        if r.get("recommended_fix"):
            lines.append("**Recommended fix:**")
            lines += [f"{i}. {s}" for i, s in enumerate(r["recommended_fix"], 1)]
            lines.append("")
        lines.append(f"**Runbook:** {r.get('runbook') or '-'}  ")
        lines.append(f"**Rollback recommended:** {'yes' if r.get('rollback_recommended') else 'no'}  ")
        lines.append(f"**Notify:** {', '.join(r.get('notify') or []) or '-'}")
    return "\n".join(lines) + "\n"
