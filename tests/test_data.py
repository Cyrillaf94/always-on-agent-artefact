from datetime import timezone

from ops_agent.data import (
    load_contracts, load_deploys, load_issues, load_policy, load_runbooks, parse_ts,
)


def test_loaders():
    issues = load_issues()
    assert [i["id"] for i in issues] == sorted(i["id"] for i in issues)
    assert len(issues) == 5
    assert {d["service"] for d in load_deploys()} >= {"payment-service", "signing-service"}
    assert "auth-502-windows.md" in load_runbooks()
    assert load_contracts()
    assert load_policy()


def test_parse_ts():
    a = parse_ts("2026-05-20T07:33:09Z")
    assert a.tzinfo is not None and a.utcoffset().total_seconds() == 0
    assert parse_ts("2026-05-20T07:33:09+00:00") == a
    assert parse_ts("2026-05-20T09:33:09+02:00") == a
    assert parse_ts("2026-05-20T07:33:09").tzinfo == timezone.utc
