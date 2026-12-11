import json
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def parse_ts(s):
    dt = datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def load_issues(root=REPO_ROOT):
    issues = [json.loads(p.read_text()) for p in Path(root, "issues").glob("*.json")]
    return sorted(issues, key=lambda i: i["id"])


def load_deploys(root=REPO_ROOT):
    return json.loads(Path(root, "deploys", "recent.json").read_text())["deploys"]


def _load_md(folder):
    return {p.name: p.read_text() for p in sorted(folder.glob("*.md"))}


def load_runbooks(root=REPO_ROOT):
    return _load_md(Path(root, "runbooks"))


def load_contracts(root=REPO_ROOT):
    return _load_md(Path(root, "contracts"))


def load_policy(root=REPO_ROOT):
    return Path(root, "compliance-policy.md").read_text()
