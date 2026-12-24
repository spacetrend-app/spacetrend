#!/usr/bin/env python3
"""Local demo: runs the packaged app against a throwaway sample folder.

It unpacks the freshly built .deb, creates small real files day by day, scans
them with a simulated clock and simulated volume sizes, then serves the page
through a small stand-in for the TOS proxy. ALL DATA SHOWN IS SIMULATED.

  python3 tools/demo.py [--port 8765] [--folder DIR]

Open /demo/expired, /demo/legacy, /demo/denied or /demo/ok to change how the
stand-in treats the session.
"""
from __future__ import annotations

import argparse
import bz2
import http.client
import os
import random
import shutil
import signal
import socket
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build  # noqa: E402

MB = 2 ** 20
DAY = 86400
HISTORY_DAYS = 45


def unpack(folder: Path) -> tuple:
    """Install the package content below `folder`, as dpkg and postinst would."""
    app = build.load_app()
    members = dict(build.read_ar(build.build(app, "x86_64")))
    data = build.read_tar(build.lzma.decompress(members["data.tar.xz"]))
    base = folder / "usr/local" / app["id"]
    web = build.read_tar(bz2.decompress(data[f"usr/local/{app['id']}/webui.bz2"][1]))
    files = {folder / name: item for name, item in data.items()}
    files.update({base / name: item for name, item in web.items()})
    for path, (info, content) in files.items():
        if info.isfile():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            path.chmod(info.mode)
    (base / "data").mkdir(exist_ok=True)
    return app, base


def write(path: Path, megabytes: float, when: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(os.urandom(int(megabytes * MB)))
    os.utime(path, (when, when))


class Simulation:
    """A NAS with three volumes whose free space follows the sample files."""

    def __init__(self, root: Path):
        self.root = root
        self.hidden = 0         # bytes that no scanned folder explains
        self.now = 0.0
        self.random = random.Random(7)

    def clock(self) -> float:
        return self.now or time.time()

    def statvfs(self, volume: str):
        size = {"Volume1": 400, "Volume2": 900, "Volume3": 300}[os.path.basename(volume)] * MB
        used = sum(os.lstat(os.path.join(folder, name)).st_blocks * 512
                   for folder, _, names in os.walk(volume) for name in names)
        used += self.hidden if volume.endswith("Volume1") else 0
        free = (size - used) // 4096
        return SimpleNamespace(f_frsize=4096, f_blocks=size // 4096, f_bfree=free, f_bavail=free)

    def day(self, number: int, when: float) -> None:
        one, two = self.root / "Volume1", self.root / "Volume2"
        if number == 0:
            write(one / "documents/contracts/archive.zip", 6, when)
            write(one / "backups/laptop/weekly/disk.img", 12, when)
            write(one / "photos/2025/december/old.mov", 8, when)
            write(two / "media/films/first.mkv", 30, when)
            write(one / "private/diary.txt", 0.1, when)
        write(one / f"photos/2026/{number // 30 + 1:02}/clip-{number:02}.mov",
              self.random.choice((0.2, 0.8, 1.5, 3, 4, 9)), when - 3600)
        write(one / f"documents/invoices/{number:02}.pdf", 0.05, when - 3600)
        write(one / "backups/laptop/weekly/disk.img", 12 + number * 0.6, when - 3600)
        if number % 7 == 0:
            write(two / "media/podcasts/latest.mp3", 5 + number % 2, when - 3600)
        if number == HISTORY_DAYS - 3:
            write(one / "backups/old-nas/archive-2019.tar", 25, when - 900 * DAY)
            (one / "photos/2025/december/old.mov").rename(one / "documents/contracts/old.mov")
        if number == HISTORY_DAYS - 1:
            (two / "media/films/first.mkv").unlink()
        if number == HISTORY_DAYS - 6:
            write(self.root / "Volume3/scratch/new.bin", 20, when)
        self.hidden = int(number * 0.3 * MB)


def prepare(folder: Path):
    """Unpack the app, simulate the history and return the running-ready App."""
    app, base = unpack(folder)
    sys.path.insert(0, str(base / "bin"))
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("spacetrend_main", str(base / "bin/spacetrend"))
    main = importlib.util.module_from_spec(importlib.util.spec_from_loader("spacetrend_main", loader))
    loader.exec_module(main)

    nas = folder / "nas"
    nas.mkdir()
    simulation = Simulation(nas)
    service = main.App(app["id"], app["version"], str(nas), str(base / "data"), str(base),
                       simulation.clock, simulation.statvfs)
    watched = [str(nas / "Volume1" / n) for n in ("backups", "documents", "photos")]
    service.store.save_settings({"shares": watched, "large_mb": 1})
    t = time.localtime()
    last = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 3, 0, 0, 0, 0, -1))
    if last > time.time():
        last -= DAY
    for number in range(HISTORY_DAYS):
        simulation.now = last - (HISTORY_DAYS - 1 - number) * DAY
        simulation.day(number, simulation.now)
        if number == HISTORY_DAYS - 4:
            service.store.save_settings({"shares": watched + [str(nas / "Volume2/media")]})
        service.scan()
    simulation.now = 0.0
    (nas / "Volume1/private").chmod(0)
    return main, service, base


class Proxy(BaseHTTPRequestHandler):
    """Stand-in for the TOS web server: static page plus /v2/proxy/<appid>/."""
    protocol_version = "HTTP/1.1"
    session = "ok"

    def log_message(self, *args):
        pass

    def answer(self, status, content, kind, headers=()):
        self.send_response(status)
        for name, value in [("Content-Type", kind), ("Content-Length", str(len(content))), *headers]:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(content)

    def handle_request(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        path, app_id = self.path.split("?")[0], self.server.app_id
        if path.startswith("/demo/"):
            Proxy.session = path[6:]
            return self.answer(200, f"session: {Proxy.session}\n".encode(), "text/plain")
        if path.startswith(f"/v2/proxy/{app_id}/"):
            if Proxy.session == "legacy":       # what TOS 7.0.1422 was reported to send
                return self.answer(200, b'{"code_num":117,"is_login":false}', "application/json")
            if Proxy.session == "denied":
                return self.answer(200, b'{"code_num":97}', "application/json")
            if Proxy.session == "expired":
                return self.answer(302, b"", "text/plain", [("Location", "/")])
            connection = http.client.HTTPConnection("localhost")
            connection.sock = socket.socket(socket.AF_UNIX)
            connection.sock.connect(self.server.backend)
            connection.request(self.command, self.path, body or None, dict(self.headers))
            reply = connection.getresponse()
            content = reply.read()
            connection.close()
            return self.answer(reply.status, content, reply.headers["Content-Type"])
        if path.startswith(f"/{app_id}/"):
            file = self.server.web / (path[len(app_id) + 2:] or "index.html")
            if file.name in build.WEB_FILES and file.is_file():
                kind = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}[file.suffix]
                return self.answer(200, file.read_bytes(), kind + "; charset=utf-8",
                                   [("Set-Cookie", "TMSESSNAME=demo-session; Path=/; HttpOnly"),
                                    ("Set-Cookie", "X-Csrf-Token=demo-token; Path=/")])
        self.answer(404, b"not found", "text/plain")

    do_GET = do_POST = handle_request


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--folder", help="parent for the throwaway folder")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, signal.default_int_handler)     # clean up on kill as well
    signal.signal(signal.SIGINT, signal.default_int_handler)
    folder = Path(tempfile.mkdtemp(prefix="st-demo-", dir=args.folder))
    try:
        print("Simulating history ...", flush=True)
        service_main, service, base = prepare(folder)
        backend = service_main.Server(str(folder / "app.sock"), service)
        threading.Thread(target=backend.serve_forever, daemon=True).start()
        threading.Thread(target=service.run_scheduler, daemon=True).start()
        proxy = ThreadingHTTPServer(("127.0.0.1", args.port), Proxy)
        proxy.app_id, proxy.web, proxy.backend = service.app_id, base, str(folder / "app.sock")
        print(f"http://127.0.0.1:{args.port}/{service.app_id}/  (simulated data, Ctrl+C to stop)", flush=True)
        proxy.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        private = folder / "nas/Volume1/private"
        if private.exists():
            private.chmod(0o700)
        shutil.rmtree(folder)


if __name__ == "__main__":
    main()
