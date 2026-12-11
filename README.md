# Synthetic Enterprise Repo

This is the working environment for the Always-On Ops Agent. Fork or clone this into a GitHub repo on your own account, then point your routine at it.

## What's in here

- `issues/` — Open production incidents (JSON). Realistic but synthetic.
- `runbooks/` — Operational playbooks the agent can reference.
- `deploys/` — Recent deploy log (`recent.json`), used for correlating incidents with deploys.
- `contracts/` — Vendor contracts (for Card C — Compliance Drift).
- `compliance-policy.md` — The policy the compliance agent enforces.

All data is fictional. Companies, names, error messages, contract terms — none of it maps to real systems.

## How to use

```bash
# Clone (or fork) this into your own GitHub
gh repo create my-hackathon-repo --private --clone
cd my-hackathon-repo
cp -r ../partner-basecamp-hackathon/01-always-on-ops-agent/synthetic-repo/* .
git add . && git commit -m "Seed synthetic enterprise data" && git push

# Then point your routine at this repo via the Routines UI
```

## Ops Agent (implementation)

Python agent that triages incidents (correlation incident ↔ deploy ↔ runbook, then structured diagnosis by Claude) and checks vendor contracts against `compliance-policy.md` (Card C).

```bash
python3 -m venv .venv && .venv/bin/pip install anthropic python-dotenv pytest
echo "ANTHROPIC_API_KEY=..." > .env          # project-local key, gitignored

.venv/bin/python run.py triage --dry-run      # deterministic correlation only, no API
.venv/bin/python run.py triage                # full triage -> reports/triage/*.json, reports/triage_summary.md
.venv/bin/python run.py triage --only PROD-4487
.venv/bin/python run.py compliance            # -> reports/compliance/*.json, reports/compliance_summary.md
.venv/bin/python run.py dashboard             # -> reports/dashboard.html (static, open in a browser)
.venv/bin/python -m pytest -q
```

Structured output uses tool use with `tool_choice: auto` (the model rejects forced tool choice); string-encoded JSON fields are decoded before use.

### Live demo UI

```bash
./demo.sh                 # http://127.0.0.1:8765 — options: --min-gap 4 --max-gap 12 --pace 0.8 --port 8765
```

Each ticket is first routed by Claude Haiku to the right model (Haiku for low-impact asks, Sonnet for standard incidents, Opus for customer-facing or ambiguous ones), then investigated by a tool-using agent (`ops_agent/investigate.py`: list deploys, inspect a deploy, search and read runbooks, list open issues) that ends by submitting a structured triage. The CLI (`run.py`) still uses the single-call triage.

The agent runs continuously. Tickets arrive at random times from the incident feed, from any new JSON dropped into `issues/`, or from the "+ New incident" form. Each one is correlated and triaged by Claude live, streamed to the browser over SSE. "Compliance scan" runs Card C on the contracts. The server binds to localhost only.

- `ops_agent/data.py` — loaders for issues, deploys, runbooks, contracts, policy
- `ops_agent/correlate.py` — deterministic pre-filter: candidate deploys (time window + keyword score) and runbook ranking
- `ops_agent/client.py` — Anthropic client; the key is read only from the project `.env`; a shell-exported `ANTHROPIC_API_KEY` is ignored
- `ops_agent/triage.py` — single-call Claude triage via tool use (severity, suspected deploys, runbook, root cause, fix, rollback, who to notify)
- `ops_agent/router.py` — Haiku picks Haiku / Sonnet / Opus per ticket (heuristic fallback)
- `ops_agent/investigate.py` — tool-using investigator agent used by the live server
- `ops_agent/compliance.py` — per-rule contract assessment via tool use, plus a markdown compliance matrix
