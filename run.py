#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"


def cmd_triage(args) -> int:
    from ops_agent.client import MODEL, make_client
    from ops_agent.correlate import candidate_deploys, match_runbooks
    from ops_agent.data import load_deploys, load_issues, load_runbooks
    from ops_agent.triage import render_triage_markdown, stub_triage, triage_issue

    issues = load_issues(ROOT)
    if args.only:
        issues = [i for i in issues if i.get("id") == args.only]
        if not issues:
            print(f"No issue {args.only}", file=sys.stderr)
            return 1
    deploys = load_deploys(ROOT)
    runbooks = load_runbooks(ROOT)
    client = None if args.dry_run else make_client()

    def work(issue):
        cands = candidate_deploys(issue, deploys)
        rbs = match_runbooks(issue, runbooks)
        if args.dry_run:
            return {**stub_triage(issue, cands, rbs), "status": "dry_run"}
        related = [{"id": o["id"], "title": o["title"], "opened_at": o["opened_at"]} for o in issues if o["id"] != issue["id"]]
        try:
            r = triage_issue(client, issue, cands, rbs, runbooks, model=args.model or MODEL, related=related)
            return {**r, "status": "ok"}
        except Exception as e:
            r = stub_triage(issue, cands, rbs)
            r["root_cause"] = f"(triage failed: {type(e).__name__}: {e})"
            return {**r, "status": "failed"}

    for issue in issues:
        cands = candidate_deploys(issue, deploys)
        rbs = match_runbooks(issue, runbooks)
        c = ", ".join(f"{d['service']} {d['version']}" for d in cands[:2]) or "none"
        print(f"  {issue['id']}  {issue['title'][:60]}", flush=True)
        print(f"      correlation -> deploys: {c} | runbook: {rbs[0][0] if rbs else 'none'}", flush=True)
    print(f"\nAsking Claude to triage {len(issues)} issues in parallel...\n", flush=True)

    out = REPORTS / "triage"
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    results = []
    with ThreadPoolExecutor(max_workers=5) as ex:
        for fut in as_completed([ex.submit(work, i) for i in issues]):
            r = fut.result()
            results.append(r)
            (out / f"{r['issue_id']}.json").write_text(json.dumps(r, indent=2))
            ds = [d for d in (r.get("suspected_deploys") or []) if isinstance(d, dict)]
            top = max(ds, key=lambda d: d.get("confidence", 0)) if ds else None
            top_s = f"{top['service']} {top['version']} ({top.get('confidence', 0):.2f})" if top else "-"
            mark = "FAILED" if r.get("status") == "failed" else "done"
            print(f"  [{time.time() - t0:5.1f}s] {mark}  {r['issue_id']}  {r.get('severity')}  suspect: {top_s}", flush=True)
            print(f"           {str(r.get('summary') or r.get('root_cause'))[:150]}", flush=True)
    results.sort(key=lambda r: r["issue_id"])
    summary = REPORTS / "triage_summary.md"
    summary.write_text(render_triage_markdown(results))
    print(f"Wrote {summary}")
    failed = [r["issue_id"] for r in results if r.get("status") == "failed"]
    if failed:
        print(f"FAILED: {', '.join(failed)}")
        return 1
    return 0


def cmd_compliance(args) -> int:
    from ops_agent.data import load_contracts, load_policy

    contracts = load_contracts(ROOT)
    if args.dry_run:
        for name in contracts:
            print(name)
        return 0
    from ops_agent.client import MODEL, make_client
    from ops_agent.compliance import check_contract, write_compliance_reports

    policy = load_policy(ROOT)
    client = make_client()
    print(f"Asking Claude to check {len(contracts)} contracts against the policy...\n", flush=True)
    t0 = time.time()
    results = []
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = [ex.submit(check_contract, client, n, txt, policy, model=args.model or MODEL) for n, txt in contracts.items()]
        for fut in as_completed(futs):
            r = fut.result()
            results.append(r)
            v = [f["rule"] for f in r["findings"] if f["status"] == "violation"]
            print(f"  [{time.time() - t0:5.1f}s] {r['contract']:<24} risk {r.get('risk_score')}/10  violations: {', '.join(v) or 'none'}", flush=True)
    results.sort(key=lambda r: r["contract"])
    path = write_compliance_reports(results, REPORTS)
    print(f"Wrote {path}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Always-On Ops Agent")
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("triage")
    t.add_argument("--only")
    t.add_argument("--dry-run", action="store_true")
    t.add_argument("--model")
    c = sub.add_parser("compliance")
    c.add_argument("--dry-run", action="store_true")
    c.add_argument("--model")
    sub.add_parser("dashboard")
    args = p.parse_args(argv)
    if args.cmd == "dashboard":
        from ops_agent.dashboard import build_dashboard
        print(build_dashboard(ROOT))
        return 0
    return cmd_triage(args) if args.cmd == "triage" else cmd_compliance(args)


if __name__ == "__main__":
    sys.exit(main())
