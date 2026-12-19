#!/usr/bin/env python3
import json, os, subprocess, sys, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "restart.py")
state = {"value": 3, "restart_hits": 0, "status_code": 200}

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/api/instance":
            code = state["status_code"]
            body = {"status": code, "data": {"status": state["value"]}} if code == 200 else {"status": code, "data": "denied"}
        elif u.path == "/api/protected_instance/restart":
            state["restart_hits"] += 1
            code = 200
            body = {"status": 200, "data": {"instanceUuid": "U"}}
        else:
            code = 404
            body = {"status": 404, "data": "not found"}
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()

def run(require, extra_env=None):
    state["restart_hits"] = 0
    cmd = [sys.executable, SCRIPT, "--panel-url", f"http://127.0.0.1:{port}",
           "--daemon-id", "D", "--instance-id", "U", "--timeout", "5"]
    if require:
        cmd.append("--require-running")
    env = dict(os.environ, MCSM_API_KEY="test")
    env.pop("MCSM_REQUIRE_RUNNING", None)
    if extra_env:
        env.update(extra_env)
    p = subprocess.run(cmd, capture_output=True, text=True, env=env)
    return p.returncode, p.stdout.strip(), state["restart_hits"]

cases = []
state["value"], state["status_code"] = 3, 200
cases.append(("running + require", run(True), (0, 1)))
state["value"], state["status_code"] = 0, 200
cases.append(("stopped + require", run(True), (3, 0)))
state["value"], state["status_code"] = 0, 200
cases.append(("stopped + default", run(False), (0, 1)))
state["value"], state["status_code"] = 0, 200
cases.append(("env require", run(False, {"MCSM_REQUIRE_RUNNING": "true"}), (3, 0)))
state["value"], state["status_code"] = 0, 403
cases.append(("status 403 + require", run(True), (2, 0)))

bad = 0
for name, result, expected in cases:
    code, out, hits = result
    ok = (code, hits) == expected
    bad += 0 if ok else 1
    print(("PASS" if ok else "FAIL"), name, "->", code, "hits", hits, "|", out)
print("bad", bad)
sys.exit(1 if bad else 0)
