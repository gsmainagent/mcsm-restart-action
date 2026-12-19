#!/usr/bin/env python3
"""MCSM restart action.

One job only: ask an existing MCSM instance to restart. The
docker-deploy-code image pulls code on container start, so a restart is
the whole deploy -- no artifact upload, versioning, idempotency, health
check, rollback or callback here.

Credentials come from MCSM_API_KEY, or from a key file (MCSM_KEY_FILE /
--key-file, key name MCSM_KEY_NAME / --key-name, default MCSM_API_KEY).
The key is never printed.

By default a stopped instance is started too, because MCSM restart means
stop (errors ignored) then start. --require-running (or
MCSM_REQUIRE_RUNNING=true) checks the instance status first and exits 3
without touching it when the status is not 3 (running).
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_KEY_FILE = os.environ.get("MCSM_KEY_FILE") or os.path.expanduser("~/.config/mcsm-restart/api-key.env")
DEFAULT_KEY_NAME = os.environ.get("MCSM_KEY_NAME", "MCSM_API_KEY")
RUNNING = 3
TRUE_VALUES = {"1", "true", "yes", "on"}


def die(msg):
    print("ERROR: " + msg, file=sys.stderr)
    raise SystemExit(2)


def load_key(path, key_name):
    env = os.environ.get("MCSM_API_KEY", "").strip()
    if env:
        return env
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line.startswith(key_name + "="):
                    value = line.split("=", 1)[1].strip()
                    if value:
                        return value
    die(f"no API key: MCSM_API_KEY unset and {key_name} not found in {path}")


def http_get(url, timeout):
    req = urllib.request.Request(url, headers={
        "X-Requested-With": "XMLHttpRequest",
        "Content-Type": "application/json; charset=utf-8",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
    except Exception as exc:  # network / TLS / timeout
        raise RuntimeError(f"{type(exc).__name__}: {exc}") from exc


def read_json(code, body):
    try:
        return json.loads(body)
    except ValueError:
        return None


def main():
    ap = argparse.ArgumentParser(description="Restart an MCSM instance (docker-deploy-code pulls on start)")
    ap.add_argument("--panel-url", default=os.environ.get("MCSM_PANEL_URL"))
    ap.add_argument("--daemon-id", default=os.environ.get("MCSM_DAEMON_ID"))
    ap.add_argument("--instance-id", default=os.environ.get("MCSM_INSTANCE_ID"))
    ap.add_argument("--action", choices=["restart", "open"], default="restart",
                    help="restart (default) or open for a stopped instance")
    ap.add_argument("--require-running", action="store_true",
                    default=os.environ.get("MCSM_REQUIRE_RUNNING", "").strip().lower() in TRUE_VALUES,
                    help="exit 3 unless the instance is running (status 3)")
    ap.add_argument("--key-file", default=DEFAULT_KEY_FILE)
    ap.add_argument("--key-name", default=DEFAULT_KEY_NAME)
    ap.add_argument("--timeout", type=float, default=30.0)
    ap.add_argument("--dry-run", action="store_true", help="print the redacted request and exit")
    args = ap.parse_args()

    missing = [n for n, v in (("panel-url", args.panel_url),
                              ("daemon-id", args.daemon_id),
                              ("instance-id", args.instance_id)) if not v]
    if missing:
        ap.error("missing " + ", ".join(missing))

    key = "REDACTED" if args.dry_run else load_key(args.key_file, args.key_name)
    base = args.panel_url.rstrip("/")
    params = {"daemonId": args.daemon_id, "uuid": args.instance_id, "apikey": key}
    status_url = f"{base}/api/instance?{urllib.parse.urlencode(params)}"
    action_url = f"{base}/api/protected_instance/{args.action}?{urllib.parse.urlencode(params)}"

    if args.dry_run:
        if args.require_running:
            print("DRY-RUN GET " + status_url)
        print("DRY-RUN GET " + action_url)
        return 0

    if args.require_running:
        try:
            code, body = http_get(status_url, args.timeout)
        except RuntimeError as exc:
            die(f"status check failed: {exc}")
        payload = read_json(code, body)
        if code != 200 or not payload or payload.get("status") != 200:
            data = payload.get("data") if payload else body[:300]
            print(f"FAIL status-check http={code} data={str(data)[:300]}")
            return 2
        state = (payload.get("data") or {}).get("status")
        if state != RUNNING:
            print(f"SKIP not running: status={state}")
            return 3

    try:
        code, body = http_get(action_url, args.timeout)
    except RuntimeError as exc:
        die(f"request failed: {exc}")

    payload = read_json(code, body)
    if payload is None:
        print(f"FAIL http={code} non-json body={body[:300]}")
        return 1

    status = payload.get("status")
    if code == 200 and status == 200:
        uuid = (payload.get("data") or {}).get("instanceUuid", args.instance_id)
        print(f"OK {args.action} accepted: {uuid}")
        return 0

    print(f"FAIL http={code} status={status} data={str(payload.get('data'))[:300]}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
