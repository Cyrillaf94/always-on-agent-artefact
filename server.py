#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import queue
import random
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ops_agent.client import MODEL, make_client
from ops_agent.compliance import check_contract, write_compliance_reports
from ops_agent.correlate import candidate_deploys, match_runbooks
from ops_agent.dashboard import build_dashboard
from ops_agent.investigate import investigate
from ops_agent.router import route
from ops_agent.data import load_contracts, load_deploys, load_issues, load_policy, load_runbooks, parse_ts
from ops_agent.triage import render_triage_markdown, stub_triage

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"
ISSUES_DIR = ROOT / "issues"
PAGE = ROOT / "web" / "live.html"
MAX_BODY = 10_000


class Hub:
    def __init__(self):
        self.lock = threading.Lock()
        self.subs: list[queue.Queue] = []
        self.history: list[dict] = []

    def publish(self, ev: dict) -> None:
        ev = {**ev, "t": time.time()}
        with self.lock:
            self.history.append(ev)
            for q in self.subs:
                q.put(ev)

    def reset(self, ev: dict) -> None:
        with self.lock:
            self.history = []
        self.publish(ev)

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue()
        with self.lock:
            for ev in self.history:
                q.put(ev)
            self.subs.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self.lock:
            if q in self.subs:
                self.subs.remove(q)


class Agent:
    def __init__(self, hub: Hub, pace: float, min_gap: float, max_gap: float):
        self.hub = hub
        self.pace = pace
        self.min_gap = min_gap
        self.max_gap = max_gap
        self.deploys = load_deploys(ROOT)
        self.runbooks = load_runbooks(ROOT)
        self.contracts = load_contracts(ROOT)
        self.policy = load_policy(ROOT)
        self.client = make_client()
        self.pool = ThreadPoolExecutor(max_workers=8)
        self.lock = threading.Lock()
        self.gen = 0
        self.seen: dict[str, dict] = {}
        self.results: dict[str, dict] = {}
        self.feed_running = False
        self.compliance_running = False
        self.manual_count = 0
        self.known_files = {p.name for p in ISSUES_DIR.glob("*.json")}
        self.scenario_now = max(parse_ts(d["deployed_at"]) for d in self.deploys) + timedelta(hours=1)
        self.started = time.time()
        self.start_session()
        threading.Thread(target=self._watch_folder, daemon=True).start()

    def start_session(self) -> None:
        self.hub.reset({
            "type": "session_start",
            "model": "router → haiku · sonnet · opus",
            "contracts": list(self.contracts),
            "deploys": len(self.deploys),
            "runbooks": list(self.runbooks),
        })

    def reset(self) -> None:
        with self.lock:
            self.gen += 1
            self.seen.clear()
            self.results.clear()
            self.feed_running = False
            self.compliance_running = False
        self.start_session()

    def _emit(self, gen: int, ev: dict) -> None:
        if gen == self.gen:
            self.hub.publish(ev)

    def ingest(self, issue: dict, source: str) -> bool:
        with self.lock:
            if issue["id"] in self.seen:
                return False
            self.seen[issue["id"]] = issue
            gen = self.gen
        self._emit(gen, {"type": "ticket_arrived", "source": source, "issue": {
            k: issue.get(k) for k in ("id", "title", "body", "opened_at", "reporter", "labels")
        }})
        self.pool.submit(self._process, issue, source, gen)
        return True

    def _process(self, issue: dict, source: str, gen: int) -> None:
        time.sleep(self.pace)
        cands = candidate_deploys(issue, self.deploys)
        rbs = match_runbooks(issue, self.runbooks)
        self._emit(gen, {
            "type": "correlation",
            "issue_id": issue["id"],
            "deploys": [{"service": d["service"], "version": d["version"], "deployed_at": d["deployed_at"],
                         "score": round(d["score"], 2), "reasons": d.get("reasons", [])} for d in cands[:3]],
            "runbooks": [{"name": n, "score": round(s, 2)} for n, s in rbs[:2]],
        })
        self._emit(gen, {"type": "routing", "issue_id": issue["id"]})
        choice = route(self.client, issue, cands)
        self._emit(gen, {"type": "routed", "issue_id": issue["id"], **choice})
        time.sleep(self.pace)
        self._emit(gen, {"type": "triage_start", "issue_id": issue["id"], "model": choice["model"]})
        started = time.time()
        with self.lock:
            related = [o for o in self.seen.values() if o["id"] != issue["id"]]
        try:
            r = {**investigate(self.client, issue, self.deploys, self.runbooks, related, model=choice["model"],
                               on_event=lambda e: self._emit(gen, {"type": "agent_step", "issue_id": issue["id"], **e})),
                 "status": "ok", "model": choice["model"], "route": choice}
        except Exception as e:
            r = {**stub_triage(issue, cands, rbs), "status": "failed",
                 "root_cause": f"(triage failed: {type(e).__name__}: {str(e)[:200]})"}
        if gen != self.gen:
            return
        self._emit(gen, {"type": "triage_done", "issue_id": issue["id"], "result": r,
                         "elapsed": round(time.time() - started, 1)})
        if source != "manual":
            self._persist(r)

    def _persist(self, r: dict) -> None:
        with self.lock:
            self.results[r["issue_id"]] = r
            snapshot = sorted(self.results.values(), key=lambda x: x["issue_id"])
        try:
            out = REPORTS / "triage"
            out.mkdir(parents=True, exist_ok=True)
            (out / f"{r['issue_id']}.json").write_text(json.dumps(r, indent=2))
            (REPORTS / "triage_summary.md").write_text(render_triage_markdown(snapshot))
            build_dashboard(ROOT)
        except Exception:
            pass

    def start_feed(self) -> bool:
        with self.lock:
            if self.feed_running:
                return False
            self.feed_running = True
            gen = self.gen
        threading.Thread(target=self._feed, args=(gen,), daemon=True).start()
        return True

    def _feed(self, gen: int) -> None:
        issues = load_issues(ROOT)
        random.shuffle(issues)
        self._emit(gen, {"type": "feed_start", "count": len(issues)})
        delay = 2.0
        for issue in issues:
            end = time.time() + delay
            while time.time() < end:
                if gen != self.gen:
                    return
                time.sleep(0.2)
            self.ingest(issue, "feed")
            delay = random.uniform(self.min_gap, self.max_gap)
        with self.lock:
            if gen == self.gen:
                self.feed_running = False
        self._emit(gen, {"type": "feed_done"})

    def _watch_folder(self) -> None:
        while True:
            time.sleep(1.0)
            for p in sorted(ISSUES_DIR.glob("*.json")):
                if p.name in self.known_files:
                    continue
                try:
                    issue = json.loads(p.read_text())
                    if not isinstance(issue, dict) or not issue.get("id") or not issue.get("title"):
                        continue
                except (ValueError, OSError):
                    continue
                self.known_files.add(p.name)
                issue.setdefault("body", "")
                issue.setdefault("opened_at", self._scenario_ts())
                self.ingest(issue, "file")

    def _scenario_ts(self) -> str:
        t = self.scenario_now + timedelta(seconds=time.time() - self.started)
        return t.strftime("%Y-%m-%dT%H:%M:%SZ")

    def inject(self, title: str, body: str, reporter: str) -> str:
        with self.lock:
            self.manual_count += 1
            iid = f"LIVE-{self.manual_count:03d}"
        self.ingest({
            "id": iid, "title": title, "body": body, "reporter": reporter or "on-stage@demo",
            "opened_at": self._scenario_ts(), "labels": ["live"], "status": "open",
        }, "manual")
        return iid

    def start_compliance(self) -> bool:
        with self.lock:
            if self.compliance_running:
                return False
            self.compliance_running = True
            gen = self.gen
        threading.Thread(target=self._compliance, args=(gen,), daemon=True).start()
        return True

    def _compliance(self, gen: int) -> None:
        self._emit(gen, {"type": "compliance_scan_start", "contracts": list(self.contracts)})

        def check(name, text):
            self._emit(gen, {"type": "compliance_start", "contract": name})
            started = time.time()
            return check_contract(self.client, name, text, self.policy), time.time() - started

        results = []
        with ThreadPoolExecutor(max_workers=3) as ex:
            futs = {ex.submit(check, n, t): n for n, t in self.contracts.items()}
            for fut in as_completed(futs):
                try:
                    r, elapsed = fut.result()
                except Exception as e:
                    self._emit(gen, {"type": "compliance_failed", "contract": futs[fut], "message": type(e).__name__})
                    continue
                results.append(r)
                self._emit(gen, {"type": "compliance_done", "contract": r["contract"], "result": r,
                                 "elapsed": round(elapsed, 1)})
        if results and gen == self.gen:
            try:
                write_compliance_reports(sorted(results, key=lambda r: r["contract"]), REPORTS)
                build_dashboard(ROOT)
            except Exception:
                pass
        with self.lock:
            if gen == self.gen:
                self.compliance_running = False
        self._emit(gen, {"type": "compliance_scan_done"})


def make_handler(hub: Hub, agent: Agent, port: int):
    allowed_origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj: dict) -> None:
            self._send(code, json.dumps(obj).encode())

        def do_GET(self):
            self.path = self.path.split("?", 1)[0]
            if self.path in ("/", "/index.html"):
                self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/dashboard":
                p = REPORTS / "dashboard.html"
                if p.exists():
                    self._send(200, p.read_bytes(), "text/html; charset=utf-8")
                else:
                    self._send(404, b"No dashboard yet", "text/plain")
            elif self.path == "/events":
                self._stream()
            else:
                self._send(404, b"Not found", "text/plain")

        def do_POST(self):
            origin = self.headers.get("Origin")
            if origin and origin not in allowed_origins:
                self._send(403, b"Forbidden", "text/plain")
                return
            if self.path == "/feed/start":
                self._json(202 if agent.start_feed() else 409, {})
            elif self.path == "/compliance/start":
                self._json(202 if agent.start_compliance() else 409, {})
            elif self.path == "/reset":
                agent.reset()
                self._json(200, {})
            elif self.path == "/incident":
                self._incident()
            else:
                self._send(404, b"Not found", "text/plain")

        def _incident(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY:
                self._json(400, {"error": "bad size"})
                return
            try:
                data = json.loads(self.rfile.read(length))
            except ValueError:
                self._json(400, {"error": "bad json"})
                return
            title = str(data.get("title", "")).strip()[:200]
            body = str(data.get("body", "")).strip()[:4000]
            reporter = str(data.get("reporter", "")).strip()[:100]
            if not title:
                self._json(400, {"error": "title required"})
                return
            self._json(202, {"id": agent.inject(title, body, reporter)})

        def _stream(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            q = hub.subscribe()
            try:
                while True:
                    try:
                        ev = q.get(timeout=15)
                        self.wfile.write(f"data: {json.dumps(ev)}\n\n".encode())
                    except queue.Empty:
                        self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                hub.unsubscribe(q)

    return Handler


def main() -> None:
    p = argparse.ArgumentParser(description="Always-On Ops Agent - live demo server")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--pace", type=float, default=0.8, help="pause between pipeline steps, for readability")
    p.add_argument("--min-gap", type=float, default=4.0, help="min seconds between incoming tickets")
    p.add_argument("--max-gap", type=float, default=12.0, help="max seconds between incoming tickets")
    p.add_argument("--no-browser", action="store_true")
    args = p.parse_args()
    hub = Hub()
    agent = Agent(hub, args.pace, args.min_gap, args.max_gap)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(hub, agent, args.port))
    server.daemon_threads = True
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Always-On Ops Agent live on {url}  (Ctrl-C to stop)", flush=True)
    print(f"Drop a new incident JSON into {ISSUES_DIR}/ to see it picked up live.", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
