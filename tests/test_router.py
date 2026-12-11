from types import SimpleNamespace as NS

from ops_agent.router import MODELS, heuristic_route, route


class FakeClient:
    def __init__(self, content=None, boom=False):
        self.content, self.boom, self.messages = content, boom, self

    def create(self, **kw):
        if self.boom:
            raise RuntimeError("api down")
        return NS(content=self.content)


def test_route_uses_model_choice():
    c = FakeClient([NS(type="tool_use", name="route_ticket", input={"tier": "opus", "reason": "revenue path"})])
    r = route(c, {"id": "X", "title": "checkout down"}, [])
    assert r["model"] == MODELS["opus"] and r["router"] == MODELS["haiku"]


def test_route_falls_back_to_heuristic():
    r = route(FakeClient(boom=True), {"title": "Add support for parallel batch jobs", "body": "proposing a setting"}, [])
    assert r["tier"] == "haiku" and r["router"] == "heuristic"


def test_heuristic_opus_on_checkout():
    assert heuristic_route({"title": "NullPointerException at checkout", "body": ""}, [])["tier"] == "opus"
