from __future__ import annotations

import json
import re

MODELS = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5"}
ROUTER_MODEL = MODELS["haiku"]

ROUTE_TOOL = {
    "name": "route_ticket",
    "description": "Pick which model should investigate this ticket.",
    "input_schema": {
        "type": "object",
        "properties": {
            "tier": {"type": "string", "enum": list(MODELS)},
            "reason": {"type": "string", "description": "One short sentence"},
            "signals": {"type": "array", "items": {"type": "string"}, "description": "2-4 short signals that drove the choice"},
        },
        "required": ["tier", "reason"],
    },
}

ROUTER_SYSTEM = (
    "You route production tickets to the right model for investigation, balancing cost, speed and accuracy. "
    "haiku: feature requests, questions, low-impact or clearly self-explanatory issues. "
    "sonnet: standard incidents with one clear symptom and a likely single cause. "
    "opus: customer-facing outages, revenue paths (checkout, payments, login), multi-region impact, "
    "stack traces, several plausible deploy causes, or tickets that may share a root cause with others. "
    "Always answer by calling route_ticket."
)

_OPUS = re.compile(r"checkout|payment|revenue|outage|all (users|customers)|exception|stack trace|p0|cannot|enterprise|multi-region|us-east|eu-west", re.I)
_HAIKU = re.compile(r"\b(add support|feature|proposal|proposing|would like|enhancement|question)\b", re.I)


def heuristic_route(issue: dict, candidates: list[dict]) -> dict:
    text = f"{issue.get('title', '')} {issue.get('body', '')}"
    if _HAIKU.search(text) and not _OPUS.search(text):
        tier, reason = "haiku", "Reads like a feature request or low-impact ask."
    elif _OPUS.search(text) or len([c for c in candidates if c.get("score", 0) > 2]) > 1:
        tier, reason = "opus", "Customer-facing or revenue-path symptoms, or several plausible causes."
    else:
        tier, reason = "sonnet", "Standard incident with a focused symptom."
    return {"tier": tier, "model": MODELS[tier], "reason": reason, "signals": [], "router": "heuristic"}


def route(client, issue: dict, candidates: list[dict]) -> dict:
    brief = {
        "ticket": {k: issue.get(k) for k in ("id", "title", "body", "reporter", "labels")},
        "candidate_deploys": [{"service": c.get("service"), "version": c.get("version"), "score": round(c.get("score", 0), 2)}
                              for c in candidates[:3]],
    }
    try:
        resp = client.messages.create(
            model=ROUTER_MODEL,
            max_tokens=300,
            system=ROUTER_SYSTEM,
            tools=[ROUTE_TOOL],
            tool_choice={"type": "auto"},
            messages=[{"role": "user", "content": json.dumps(brief)}],
        )
        for block in resp.content:
            if getattr(block, "type", None) == "tool_use" and block.name == "route_ticket":
                data = dict(block.input)
                tier = data.get("tier")
                if tier in MODELS:
                    signals = data.get("signals") or []
                    if isinstance(signals, str):
                        signals = [signals]
                    return {"tier": tier, "model": MODELS[tier], "reason": (str(data.get("reason") or "").strip() or f"Routed to {tier}.")[:200],
                            "signals": [str(s)[:60] for s in signals][:4], "router": ROUTER_MODEL}
    except Exception:
        pass
    return heuristic_route(issue, candidates)
