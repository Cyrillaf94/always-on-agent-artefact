import pytest

from ops_agent.correlate import candidate_deploys, match_runbooks
from ops_agent.data import load_deploys, load_issues, load_runbooks


@pytest.fixture(scope="module")
def issues():
    return {i["id"]: i for i in load_issues()}


def _names(issue, n=None):
    c = candidate_deploys(issue, load_deploys())
    return [f"{d['service']} {d['version']}" for d in c][:n]


def test_4521_top_is_payment(issues):
    assert _names(issues["PROD-4521"])[0] == "payment-service v4.8.2"


def test_4487_top2(issues):
    assert set(_names(issues["PROD-4487"], 2)) == {
        "tenant-config-service v3.2.1", "payment-service v4.8.2"}


def test_4519_signing(issues):
    assert "signing-service v2.1.4" in _names(issues["PROD-4519"])


def test_4498_empty(issues):
    assert candidate_deploys(issues["PROD-4498"], load_deploys()) == []


def test_candidate_shape(issues):
    c = candidate_deploys(issues["PROD-4521"], load_deploys())
    assert all("score" in d and isinstance(d["reasons"], list) for d in c)
    assert [d["score"] for d in c] == sorted((d["score"] for d in c), reverse=True)
    assert all("score" not in d for d in load_deploys())


@pytest.mark.parametrize("iid,expected", [
    ("PROD-4521", "payment-service-degraded.md"),
    ("PROD-4487", "payment-service-degraded.md"),
    ("PROD-4498", "auth-502-windows.md"),
    ("PROD-4519", "cdn-upload-latency.md"),
])
def test_runbooks(issues, iid, expected):
    r = match_runbooks(issues[iid], load_runbooks())
    assert r[0][0] == expected
    assert all(s > 0 for _, s in r)
