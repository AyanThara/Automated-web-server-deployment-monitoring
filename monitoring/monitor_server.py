#!/usr/bin/env python3
"""Lightweight local monitoring server for the INT333 DevOps project.

Monitors the Nginx master process and live HTTP endpoints for both the
Ansible-managed site (http://localhost:8080/) and Puppet-managed site
(http://127.0.0.1:8081/), serving a local dashboard on 127.0.0.1:8090.

Only the Python 3 standard library is used. Check history (up to 20 entries)
is kept in memory and resets when this monitoring process restarts.
"""
import argparse
import json
import os
import signal
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

MAX_HISTORY = 20
DEFAULT_PID_FILE = "/opt/homebrew/var/run/nginx.pid"
ANSIBLE_HOME_URL = "http://localhost:8080/"
ANSIBLE_HEALTH_URL = "http://localhost:8080/health"
PUPPET_HOME_URL = "http://127.0.0.1:8081/"
PUPPET_HEALTH_URL = "http://127.0.0.1:8081/health"
ALLOWED_STATIC_PATHS = {"/", "/index.html", "/dashboard.css", "/dashboard.js"}


class LocalHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


def check_nginx_process(pid_file_path):
    """Read Nginx master PID file and verify live process status."""
    path = Path(pid_file_path)
    if not path.exists():
        return {
            "status": "stopped",
            "running": False,
            "pid": None,
            "pid_file": str(path),
            "detail": "PID file not found",
        }

    try:
        raw_pid = path.read_text(encoding="utf-8").strip()
        pid = int(raw_pid)
        if pid <= 0:
            raise ValueError("PID must be positive")
    except Exception as err:
        return {
            "status": "error",
            "running": False,
            "pid": None,
            "pid_file": str(path),
            "detail": f"Invalid PID file: {err}",
        }

    try:
        os.kill(pid, 0)
        return {
            "status": "running",
            "running": True,
            "pid": pid,
            "pid_file": str(path),
            "detail": "Master process alive",
        }
    except ProcessLookupError:
        return {
            "status": "stopped",
            "running": False,
            "pid": pid,
            "pid_file": str(path),
            "detail": "Stale PID file (process not running)",
        }
    except PermissionError:
        return {
            "status": "running",
            "running": True,
            "pid": pid,
            "pid_file": str(path),
            "detail": "Process running (signal permission restricted)",
        }
    except OSError as err:
        return {
            "status": "error",
            "running": False,
            "pid": pid,
            "pid_file": str(path),
            "detail": str(err),
        }


def probe_http(url, timeout, expected_body=None):
    """Probe a single HTTP endpoint and classify online / error / offline."""
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            code = response.status
            body_text = response.read(4096).decode("utf-8", errors="replace").strip()
            elapsed_ms = round((time.perf_counter() - start) * 1000, 1)

            if not (200 <= code < 300):
                return {
                    "url": url,
                    "status": "error",
                    "code": code,
                    "ms": elapsed_ms,
                    "body": body_text if expected_body is not None else None,
                    "error": f"Unexpected HTTP {code}",
                }

            if expected_body is not None and body_text != expected_body:
                return {
                    "url": url,
                    "status": "error",
                    "code": code,
                    "ms": elapsed_ms,
                    "body": body_text,
                    "error": f"Expected '{expected_body}', got '{body_text}'",
                }

            return {
                "url": url,
                "status": "online",
                "code": code,
                "ms": elapsed_ms,
                "body": body_text if expected_body is not None else None,
                "error": None,
            }
    except urllib.error.HTTPError as err:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
        return {
            "url": url,
            "status": "error",
            "code": err.code,
            "ms": elapsed_ms,
            "body": None,
            "error": f"HTTP {err.code}",
        }
    except Exception as err:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
        reason = getattr(err, "reason", err)
        return {
            "url": url,
            "status": "offline",
            "code": None,
            "ms": elapsed_ms,
            "body": None,
            "error": str(reason),
        }


def check_site(name, manager, home_url, health_url, timeout):
    """Probe both homepage and /health endpoint for a managed site."""
    home = probe_http(home_url, timeout=timeout, expected_body=None)
    health = probe_http(health_url, timeout=timeout, expected_body="OK")

    if home["status"] == "online" and health["status"] == "online":
        status = "online"
        detail = "Homepage 200 and /health OK"
    elif home["status"] == "offline" and health["status"] == "offline":
        status = "offline"
        detail = health["error"] or home["error"] or "Connection failed"
    else:
        status = "error"
        issues = [p["error"] for p in (home, health) if p["error"]]
        detail = "; ".join(issues) if issues else "Endpoint check failed"

    return {
        "name": name,
        "manager": manager,
        "status": status,
        "detail": detail,
        "total_ms": round(home["ms"] + health["ms"], 1),
        "home": home,
        "health": health,
    }


class MonitorState:
    """Thread-safe container holding live probe results and 20-check history."""

    def __init__(self, pid_file, timeout, interval):
        self.pid_file = pid_file
        self.timeout = timeout
        self.interval = interval
        self.probe_lock = threading.Lock()
        self.state_lock = threading.Lock()
        self.latest = None
        self.history = []  # newest last, max MAX_HISTORY
        self.totals = {"checks": 0, "ansible_ok": 0, "puppet_ok": 0}

    def run_check_cycle(self):
        with self.probe_lock:
            checked_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            nginx = check_nginx_process(self.pid_file)
            ansible = check_site(
                name="Ansible Web Server",
                manager="Ansible",
                home_url=ANSIBLE_HOME_URL,
                health_url=ANSIBLE_HEALTH_URL,
                timeout=self.timeout,
            )
            puppet = check_site(
                name="Puppet Web Server",
                manager="Puppet",
                home_url=PUPPET_HOME_URL,
                health_url=PUPPET_HEALTH_URL,
                timeout=self.timeout,
            )

            statuses = [ansible["status"], puppet["status"]]
            if nginx["running"] and all(s == "online" for s in statuses):
                overall = "online"
            elif not nginx["running"] and all(s == "offline" for s in statuses):
                overall = "offline"
            else:
                overall = "error"

            with self.state_lock:
                self.totals["checks"] += 1
                if ansible["status"] == "online":
                    self.totals["ansible_ok"] += 1
                if puppet["status"] == "online":
                    self.totals["puppet_ok"] += 1

                history_entry = {
                    "time": checked_at,
                    "nginx_status": nginx["status"],
                    "nginx_pid": nginx["pid"],
                    "ansible_status": ansible["status"],
                    "ansible_ms": ansible["total_ms"],
                    "ansible_detail": ansible["detail"],
                    "puppet_status": puppet["status"],
                    "puppet_ms": puppet["total_ms"],
                    "puppet_detail": puppet["detail"],
                }
                self.history.append(history_entry)
                del self.history[:-MAX_HISTORY]

                self.latest = {
                    "checked_at": checked_at,
                    "interval_seconds": self.interval,
                    "max_history": MAX_HISTORY,
                    "overall_status": overall,
                    "nginx": nginx,
                    "ansible": {
                        **ansible,
                        "successful_checks": self.totals["ansible_ok"],
                        "total_checks": self.totals["checks"],
                    },
                    "puppet": {
                        **puppet,
                        "successful_checks": self.totals["puppet_ok"],
                        "total_checks": self.totals["checks"],
                    },
                    "history": list(reversed(self.history)),
                }
                return self.latest

    def get_snapshot(self, refresh=False):
        if refresh:
            return self.run_check_cycle()
        with self.state_lock:
            return self.latest


def monitor_loop(state, stop_event):
    while not stop_event.is_set():
        state.run_check_cycle()
        stop_event.wait(state.interval)


def make_handler(state, directory):
    class Handler(SimpleHTTPRequestHandler):
        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/api/status":
                params = urllib.parse.parse_qs(parsed.query)
                force_refresh = params.get("refresh", ["0"])[0] == "1"
                snapshot = state.get_snapshot(refresh=force_refresh)
                if snapshot is None:
                    snapshot = state.get_snapshot(refresh=True)

                data = json.dumps(snapshot).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            elif parsed.path in ALLOWED_STATIC_PATHS:
                super().do_GET()
            else:
                self.send_error(404, "Not Found")

        def log_message(self, fmt, *args):
            pass

    return partial(Handler, directory=str(directory))


def write_pid_file(pid_path):
    if pid_path:
        path = Path(pid_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{os.getpid()}\n", encoding="utf-8")


def remove_pid_file(pid_path):
    if pid_path:
        Path(pid_path).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--interval", type=float, default=10)
    parser.add_argument("--timeout", type=float, default=2)
    parser.add_argument("--pid-file", default="/tmp/devops-monitor-dashboard.pid")
    parser.add_argument("--nginx-pid-file", default=DEFAULT_PID_FILE)
    args = parser.parse_args()

    stop_event = threading.Event()

    def handle_signal(_signum, _frame):
        stop_event.set()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    state = MonitorState(
        pid_file=args.nginx_pid_file,
        timeout=args.timeout,
        interval=args.interval,
    )
    state.run_check_cycle()

    folder = Path(__file__).resolve().parent
    server = LocalHTTPServer((args.host, args.port), make_handler(state, folder))

    threading.Thread(target=monitor_loop, args=(state, stop_event), daemon=True).start()
    threading.Thread(target=server.serve_forever, daemon=True).start()

    write_pid_file(args.pid_file)
    print(f"Monitoring Dashboard: http://{args.host}:{args.port}", flush=True)

    try:
        while not stop_event.is_set():
            stop_event.wait(0.5)
    finally:
        server.shutdown()
        server.server_close()
        remove_pid_file(args.pid_file)


if __name__ == "__main__":
    main()

