#!/usr/bin/python3
"""SpaceTrend service: daily scan plus HTTP over a Unix socket for the TOS proxy."""
from __future__ import annotations

import argparse
import contextlib
import hmac
import json
import os
import re
import signal
import socketserver
import sqlite3
import stat
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlsplit

import forecast
import growth
import scanner
from store import Store

APP_ID, VERSION = "@APPID@", "@VERSION@"         # filled in by build.py
APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = {"": "index.html", "index.html": "index.html", "app.js": "app.js",
          "styles.css": "styles.css"}
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}
MAX_BODY = 64 * 1024
SOCKET_RETRY = 5        # seconds between two attempts to create the socket
RETRY = 3600            # seconds to wait after a failed scan


def log(level: str, component: str, message: str) -> None:
    """Never pass file or folder names here: logs are readable by others."""
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] [{level}] [{component}] {message}", flush=True)


class ApiError(Exception):
    def __init__(self, status: int, code: str):
        super().__init__(code)
        self.status, self.code = status, code


class App:
    def __init__(self, app_id: str, version: str, root: str, data: str, web: str,
                 clock=time.time, statvfs=os.statvfs):
        self.app_id, self.version, self.root, self.data, self.web = app_id, version, root, data, web
        self.clock, self.statvfs = clock, statvfs
        self.stop, self.wake = threading.Event(), threading.Event()
        self.scan_requested = False
        self.progress = None            # a dict while a scan is running
        self.retry_after = 0.0
        self.last_attempt = None        # {"started", "status"} of the last scan since the start
        self.scan_lock = threading.Lock()       # held while a scan runs or the history is deleted
        self.growth_lock, self.growth_cache = threading.Lock(), {}
        self.store = None
        self.open_store()

    def open_store(self) -> None:
        try:
            self.store = Store(self.data)
        except (sqlite3.Error, OSError) as error:
            log("ERROR", "store", f"cannot open the history database: {type(error).__name__}")

    # scheduler ------------------------------------------------------------------
    def scheduled(self, now: float, offset_days: int = 0) -> float:
        """Today's scan time (plus offset) in local time."""
        hour, minute = map(int, self.store.settings()["scan_time"].split(":"))
        t = time.localtime(now)
        return time.mktime((t.tm_year, t.tm_mon, t.tm_mday + offset_days, hour, minute, 0, 0, 0, -1))

    def due(self) -> bool:
        """True if no scan was attempted, or still running, since the most recent
        scheduled time."""
        now = self.clock()
        latest = self.scheduled(now)
        if latest > now:
            latest = self.scheduled(now, -1)
        waiting = 0 < self.retry_after - now <= RETRY       # longer: the clock was set back
        return not waiting and not self.store.attempted_since(latest, now)

    def next_scan(self) -> float:
        now = self.clock()
        today = self.scheduled(now)
        return today if today > now else self.scheduled(now, 1)

    def tick(self) -> None:
        if self.store is None:
            return self.open_store()
        if self.scan_requested or self.due():
            self.scan_requested = False
            with self.scan_lock:
                self.scan()

    def scan(self) -> None:
        started, status = self.clock(), "failed"
        self.progress = {"files": 0, "share": "", "started": started}
        log("INFO", "scan", "started")
        try:
            status = scanner.run_scan(self.store, self.root, self.stop, self.progress,
                                      self.clock, self.statvfs)
            log("INFO", "scan", f"{status}, {self.progress['files']} files")
        except Exception as error:      # a failed scan must not stop the service
            self.retry_after = self.clock() + RETRY
            log("ERROR", "scan", f"failed: {type(error).__name__}")
        finally:
            self.last_attempt = {"started": started, "status": status}
            self.progress = None

    def run_scheduler(self) -> None:
        if sys.platform == "linux":     # there this lowers the priority of this thread only
            with contextlib.suppress(OSError):
                os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
        while not self.stop.is_set():
            try:
                self.tick()
            except Exception as error:
                log("ERROR", "scheduler", type(error).__name__)
            self.wake.wait(20)
            self.wake.clear()

    def shutdown(self) -> None:
        self.stop.set()
        self.wake.set()

    # API ------------------------------------------------------------------------
    def api(self, method: str, name: str, query: dict, body):
        if name == "health":
            return 200, {"status": "ok" if self.store else "database_unavailable",
                         "version": self.version}
        routes = {("GET", "status"): self.api_status, ("GET", "growth"): self.api_growth,
                  ("GET", "volumes"): self.api_volumes, ("GET", "settings"): self.api_settings,
                  ("POST", "settings"): self.api_save, ("POST", "scan"): self.api_scan,
                  ("POST", "erase"): self.api_erase}
        if (method, name) not in routes:
            known = any(n == name for _, n in routes)
            raise ApiError(405 if known else 404, "method" if known else "not_found")
        if self.store is None:
            raise ApiError(503, "database_unavailable")
        return routes[method, name](query, body)

    def api_status(self, query, body):
        last = self.store.last_scan()
        progress = self.progress
        shares = []
        if last:
            shares = [{"path": s["path"], "status": s["status"], "problems": s["problems"]}
                      for s in self.store.shares_of(last["id"]).values()]
        return 200, {"version": self.version, "app_user": self.app_id, "now": self.clock(),
                     "running": dict(progress) if progress else None,
                     "last_scan": last,
                     "last_attempt": self.last_attempt or self.store.last_attempt(),
                     "next_scan": self.next_scan(), "scanned": shares}

    def api_growth(self, query, body):
        days = query.get("days", ["7"])[0]
        if days not in ("1", "7", "30"):
            raise ApiError(400, "bad_days")
        large = self.store.settings()["large_mb"] * 2 ** 20
        with self.growth_lock:          # one comparison at a time keeps memory bounded
            while True:
                last = self.store.last_scan()
                key = (last and last["id"], days, large)
                if key in self.growth_cache:
                    return 200, self.growth_cache[key]
                result = growth.compare(self.store, int(days), large)
                if self.store.last_scan() == last:      # else a scan finished meanwhile
                    if len(self.growth_cache) >= 6:
                        self.growth_cache.clear()
                    self.growth_cache[key] = result

    def api_volumes(self, query, body):
        now = self.clock()
        warn_days = self.store.settings()["warn_days"]
        volumes = []
        for name, sample in sorted(self.store.newest_samples(now).items()):
            history = forecast.daily(self.store.samples(name, now))[-180:]
            estimate = forecast.forecast(history, now)
            left = [d for d in (estimate.get("days"), estimate["recent_days"]) if d is not None]
            volumes.append({"volume": name, "ts": sample["ts"], "total": sample["total"],
                            "used": sample["used"], "avail": sample["avail"],
                            "forecast": estimate,
                            "warning": bool(left) and min(left) <= warn_days,
                            "history": history})
        return 200, {"volumes": volumes, "warn_days": warn_days}

    def api_settings(self, query, body):
        found = [{k: s[k] for k in ("path", "volume", "readable")}
                 for s in scanner.find_shares(self.root)]
        return 200, {"settings": self.store.settings(), "shares": found,
                     "volumes": scanner.find_volumes(self.root), "app_user": self.app_id}

    def api_save(self, query, body):
        self.store.save_settings(self.checked_settings(body))
        return 200, {"settings": self.store.settings()}

    def checked_settings(self, body) -> dict:
        if not isinstance(body, dict) or not body:
            raise ApiError(400, "bad_settings")
        saved = self.store.settings()
        for key, value in body.items():
            whole = isinstance(value, int) and not isinstance(value, bool)
            if key == "shares":
                allowed = {s["path"] for s in scanner.find_shares(self.root)} | set(saved["shares"])
                valid = isinstance(value, list) and all(
                    isinstance(p, str) and p in allowed for p in value)
                value = sorted(set(value)) if valid else value
            elif key == "scan_time":
                valid = isinstance(value, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value)
            elif key == "large_mb":
                valid = whole and 1 <= value <= 1_000_000
            elif key == "warn_days":
                valid = whole and 1 <= value <= 730
            else:
                valid = False
            if not valid:
                raise ApiError(400, "bad_settings")
            saved[key] = value
        return {key: saved[key] for key in body}

    def api_scan(self, query, body):
        if self.progress or self.scan_requested:
            raise ApiError(409, "already_running")
        self.scan_requested = True
        self.wake.set()
        return 202, {"started": True}

    def api_erase(self, query, body):
        """Deletes the history and the settings. Nothing is scanned until folders are ticked again."""
        if body != {"confirm": "erase"}:
            raise ApiError(400, "not_confirmed")
        if not self.scan_lock.acquire(blocking=False):
            raise ApiError(409, "already_running")
        try:
            self.store.erase()
            self.last_attempt = None
            with self.growth_lock:
                self.growth_cache.clear()
        finally:
            self.scan_lock.release()
        log("INFO", "store", "history and settings deleted on request")
        return 200, {"erased": True}


def authorized(headers) -> bool:
    """The TOS rule: session cookie, CSRF cookie and an identical CSRF header.

    This is CSRF protection. Whether the session itself is valid, and whether the
    user may open this app, is decided by the TOS proxy in front of the socket.
    """
    cookies = {}
    for part in (headers.get("Cookie") or "").split(";"):
        name, _, value = part.strip().partition("=")
        cookies.setdefault(name, value)
    header, cookie = headers.get("X-Csrf-Token") or "", cookies.get("X-Csrf-Token", "")
    return bool(cookies.get("TMSESSNAME") and header and cookie
                and hmac.compare_digest(header.encode("latin-1", "replace"),
                                        cookie.encode("latin-1", "replace")))


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "SpaceTrend", ""
    timeout = 30

    def address_string(self) -> str:
        return "socket"

    def log_message(self, *args) -> None:
        pass

    def route(self):
        """Path without the prefixes that the proxy may or may not strip."""
        url = urlsplit(self.path)
        parts = [p for p in url.path.split("/") if p]
        app_id = self.server.app.app_id
        if parts[:3] == ["v2", "proxy", app_id]:
            parts = parts[3:]
        elif parts[:1] == [app_id]:
            parts = parts[1:]
        return "/".join(parts), parse_qs(url.query)

    def reply(self, status: int, content: bytes, kind: str, **headers) -> None:
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        if status != 204:
            self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-cache" if status == 200 and
                         kind != "application/json" else "no-store")
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(content)

    def send_json(self, status: int, data: dict) -> None:
        self.reply(status, json.dumps(data, ensure_ascii=False).encode("utf-8", "replace"),
                   "application/json")

    def read_body(self) -> bytes:
        """Always read it, even for a refused request: closing early would make the
        proxy report a broken connection instead of our answer."""
        length = self.headers.get("Content-Length") or "0"
        if self.headers.get("Transfer-Encoding") or not length.isdigit() or int(length) > MAX_BODY:
            self.close_connection = True
            raise ApiError(413, "too_large")
        return self.rfile.read(int(length))

    def parse_body(self, raw: bytes):
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() \
                != "application/json":
            raise ApiError(415, "json_only")
        try:
            return json.loads(raw or b"{}")
        except ValueError:
            raise ApiError(400, "bad_json") from None

    def handle_request(self) -> None:
        name, query = self.route()
        try:
            raw = self.read_body()
            if self.command in ("GET", "HEAD") and name in STATIC:
                return self.send_static(STATIC[name])
            if name != "health" and not authorized(self.headers):
                raise ApiError(401, "not_signed_in")
            body = None if self.command in ("GET", "HEAD") else self.parse_body(raw)
            status, data = self.server.app.api(self.command, name, query, body)
        except ApiError as error:
            status, data = error.status, {"error": error.code}
        except Exception as error:
            log("ERROR", "http", type(error).__name__)
            status, data = 500, {"error": "internal"}
        self.send_json(status, data)

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = handle_request

    def do_OPTIONS(self) -> None:
        """Preflight. Only the TOS web origin itself is allowed, never another site."""
        origin, host = self.headers.get("Origin") or "", self.headers.get("Host")
        same = host and origin in (f"http://{host}", f"https://{host}")
        self.reply(204, b"", "text/plain", Vary="Origin",
                   **({"Access_Control_Allow_Origin": origin} if same else {}),
                   Access_Control_Allow_Methods="GET, POST, PUT, DELETE, OPTIONS",
                   Access_Control_Allow_Headers="Content-Type, X-Csrf-Token, Cookie",
                   Access_Control_Allow_Credentials="true")

    def send_static(self, name: str) -> None:
        try:
            with open(os.path.join(self.server.app.web, name), "rb") as file:
                content = file.read()
        except OSError:
            return self.send_json(404, {"error": "not_found"})
        self.reply(200, content, TYPES[os.path.splitext(name)[1]])


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    block_on_close = False
    request_queue_size = 128

    def __init__(self, path: str, app: App):
        self.app = app
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path) and stat.S_ISSOCK(os.lstat(path).st_mode):
            os.unlink(path)
        super().__init__(path, Handler)
        os.chmod(path, 0o660)
        self.path, self.inode, self.closing = path, os.lstat(path).st_ino, False
        self.next_check = 0.0

    def is_own_socket(self) -> bool:
        try:
            return os.lstat(self.path).st_ino == self.inode
        except OSError:
            return False

    def service_actions(self) -> None:
        """Called about twice a second. Ends serve_forever() when the service stops, or when
        something emptied /tmp/api: then main() creates the socket again."""
        if self.closing or time.monotonic() < self.next_check:
            return
        self.next_check = time.monotonic() + 0.4
        if self.app.stop.is_set() or not self.is_own_socket():
            self.closing = True
            threading.Thread(target=self.shutdown).start()

    def server_close(self) -> None:
        super().server_close()
        if self.is_own_socket():
            with contextlib.suppress(OSError):
                os.unlink(self.path)

    def handle_error(self, request, client_address) -> None:
        pass        # a browser that closes the connection early is not an error


def serve(app: App, path: str) -> None:
    """Serves until the app stops. A missing socket folder is waited for, not fatal."""
    reported = False
    while not app.stop.is_set():
        try:
            server = Server(path, app)
        except OSError as error:
            if not reported:
                log("ERROR", "main", f"cannot create the platform socket yet: {type(error).__name__}")
            reported = True
            app.stop.wait(SOCKET_RETRY)
            continue
        reported = False
        log("INFO", "main", f"version {app.version} listening on the platform socket")
        try:
            server.serve_forever(poll_interval=0.5)
        finally:
            server.server_close()


def main() -> int:
    parser = argparse.ArgumentParser(description="SpaceTrend service")
    parser.add_argument("--root", default="/", help="folder that contains Volume1, Volume2, ...")
    parser.add_argument("--data", default=os.path.join(APP_DIR, "data"))
    parser.add_argument("--web", default=APP_DIR)
    parser.add_argument("--socket", default=f"/var/api/{APP_ID}.sock")
    args = parser.parse_args()
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        log("ERROR", "main", "refusing to run as root")
        return 1

    os.umask(0o077)
    app = App(APP_ID, VERSION, args.root, args.data, args.web)
    scheduler = threading.Thread(target=app.run_scheduler, name="scheduler")

    def stop(signum, frame):
        app.shutdown()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    scheduler.start()
    try:
        serve(app, args.socket)
    finally:
        app.shutdown()
        scheduler.join(8)
    log("INFO", "main", "stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
