import json
import pathlib

RULES = [
    "data_residency",
    "audit_rights",
    "termination",
    "liability_cap",
    "subprocessors",
    "breach_notification",
    "governing_law",
]


def _decode_json_strings(d: dict) -> dict:
    for k, v in list(d.items()):
        if isinstance(v, str) and v.strip()[:1] in "[{":
            try:
                d[k] = json.loads(v)
            except ValueError:
                pass
    return d


TOOL = {
    "name": "submit_compliance",
    "description": "Submit the compliance assessment of a vendor contract against the policy.",
    "input_schema": {
        "type": "object",
        "properties": {
            "contract": {"type": "string"},
            "vendor": {"type": "string"},
            "findings": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "rule": {"type": "string", "enum": RULES},
                        "status": {"type": "string", "enum": ["compliant", "violation", "needs_review"]},
                        "evidence": {"type": "string", "description": "Short quote from the contract"},
                        "explanation": {"type": "string"},
                    },
                    "required": ["rule", "status", "evidence", "explanation"],
                },
            },
            "overall": {"type": "string", "enum": ["compliant", "non_compliant"]},
            "risk_score": {"type": "integer", "minimum": 0, "maximum": 10},
        },
        "required": ["contract", "vendor", "findings", "overall", "risk_score"],
    },
}


def check_contract(client, name, contract_text, policy_text, model="claude-sonnet-5-5"):
    prompt = (
        "Check the vendor contract against EACH of these 7 policy rules: "
        + ", ".join(RULES)
        + ". Return exactly one finding per rule, with a short verbatim evidence quote.\n\n"
        f"<policy>\n{policy_text}\n</policy>\n\n"
        f"<contract name=\"{name}\">\n{contract_text}\n</contract>"
    )
    data = None
    for _ in range(2):
        resp = client.messages.create(
            model=model,
            max_tokens=4000,
            tools=[TOOL],
            tool_choice={"type": "auto"},
            system="You are a contract compliance reviewer. Always answer by calling the submit_compliance tool exactly once.",
            messages=[{"role": "user", "content": prompt}],
        )
        for block in resp.content:
            if getattr(block, "type", None) == "tool_use" and block.name == "submit_compliance":
                data = _decode_json_strings(dict(block.input))
                break
        if data and data.get("findings"):
            break
    if not data or not data.get("findings"):
        raise RuntimeError(f"No compliance assessment returned for {name}")
    data["contract"] = name
    data.setdefault("vendor", name)
    data.setdefault("overall", "non_compliant")
    data.setdefault("risk_score", 0)
    seen = {}
    for f in data.get("findings") or []:
        if f.get("rule") in RULES and f["rule"] not in seen:
            seen[f["rule"]] = f
    data["findings"] = [
        seen.get(r, {"rule": r, "status": "needs_review", "evidence": "", "explanation": "not assessed"})
        for r in RULES
    ]
    return data


ICONS = {"compliant": "✅", "violation": "❌", "needs_review": "⚠️"}


def write_compliance_reports(results, out_dir):
    out_dir = pathlib.Path(out_dir)
    cdir = out_dir / "compliance"
    cdir.mkdir(parents=True, exist_ok=True)
    for r in results:
        stem = pathlib.Path(r["contract"]).stem
        (cdir / f"{stem}.json").write_text(json.dumps(r, indent=2, ensure_ascii=False))
    names = [pathlib.Path(r["contract"]).stem for r in results]
    lines = ["# Compliance Summary", "", "| Rule | " + " | ".join(names) + " |",
             "|---|" + "---|" * len(names)]
    for rule in RULES:
        cells = []
        for r in results:
            st = next((f["status"] for f in r["findings"] if f["rule"] == rule), "needs_review")
            cells.append(ICONS.get(st, "⚠️"))
        lines.append(f"| {rule} | " + " | ".join(cells) + " |")
    lines.append("| **risk_score** | " + " | ".join(f"{r.get('risk_score', 0)}/10" for r in results) + " |")
    lines += ["", "## Violations", ""]
    any_v = False
    for r, n in zip(results, names):
        for f in r["findings"]:
            if f["status"] == "violation":
                any_v = True
                lines.append(f"- **{n}** / {f['rule']}: {f.get('explanation', '')} (\"{f.get('evidence', '')}\")")
    if not any_v:
        lines.append("- None")
    path = out_dir / "compliance_summary.md"
    path.write_text("\n".join(lines) + "\n")
    return path
