import contextlib
import http.client
import json
import os
import signal
import socket
import stat
import subprocess
import sys
import threading
import time
import unittest

from helpers import DAY, MB, NasCase, ROOT, START
import scanner
import spacetrend

SIGNED_IN = {"Cookie": "other=1; TMSESSNAME=session; X-Csrf-Token=tok%2Ben", "X-Csrf-Token": "tok%2Ben"}


def request(path, method, url, headers=None, body=None, connection=None):
    client = connection or http.client.HTTPConnection("localhost", timeout=10)
    if client.sock is None:
        client.sock = socket.socket(socket.AF_UNIX)
        client.sock.settimeout(10)
        try:
            client.sock.connect(path)
        except OSError:
            client.close()
            raise
    client.request(method, url, body, headers or {})
    reply = client.getresponse()
    content = reply.read()
    if connection is None:
        client.close()
    try:
        content = json.loads(content)
    except ValueError:
        pass
    return reply.status, content, reply


class HttpCase(NasCase):
    def setUp(self):
        super().setUp()
        self.app = spacetrend.App("dev-spacetrend", "1.2.3", str(self.nas), str(self.data),
                                  str(ROOT / "webui"), lambda: self.now, self.statvfs)
        self.socket = str(self.folder / "api/x.sock")
        self.server = spacetrend.Server(self.socket, self.app)
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def get(self, name, headers=SIGNED_IN):
        return request(self.socket, "GET", f"/v2/proxy/dev-spacetrend/{name}", headers)[:2]

    def post(self, name, data, headers=SIGNED_IN, kind="application/json"):
        return request(self.socket, "POST", f"/v2/proxy/dev-spacetrend/{name}",
                       {**headers, "Content-Type": kind}, json.dumps(data))[:2]


class AccessTest(HttpCase):
    def test_socket_is_not_open_to_everyone(self):
        mode = os.lstat(self.socket).st_mode
        self.assertTrue(stat.S_ISSOCK(mode))
        self.assertEqual(stat.S_IMODE(mode), 0o660)

    def test_data_routes_need_session_cookie_token_cookie_and_equal_header(self):
        bad = [
            {},
            {"Cookie": SIGNED_IN["Cookie"]},                                    # cookie only
            {"X-Csrf-Token": "tok%2Ben"},                                       # header only
            {"Cookie": "TMSESSNAME=session", "X-Csrf-Token": "tok%2Ben"},
            {"Cookie": "X-Csrf-Token=tok%2Ben", "X-Csrf-Token": "tok%2Ben"},    # no session
            {"Cookie": "TMSESSNAME=; X-Csrf-Token=a", "X-Csrf-Token": "a"},
            {"Cookie": "TMSESSNAME=session; X-Csrf-Token=", "X-Csrf-Token": ""},
            {**SIGNED_IN, "X-Csrf-Token": "other"},
            {**SIGNED_IN, "X-Csrf-Token": "t\xf6k"},
        ]
        for name in ("status", "growth?days=1", "volumes", "settings", "unknown"):
            for headers in bad:
                with self.subTest(name=name, headers=headers):
                    self.assertEqual(self.get(name, headers), (401, {"error": "not_signed_in"}))
        for name in ("scan", "settings"):
            self.assertEqual(self.post(name, {"warn_days": 5}, {})[0], 401)
        self.assertFalse(self.app.scan_requested)
        self.assertEqual(self.app.store.settings()["warn_days"], 30)

    def test_every_prefix_the_proxy_may_use(self):
        for prefix in ("/v2/proxy/dev-spacetrend/", "/dev-spacetrend/", "/"):
            self.assertEqual(request(self.socket, "GET", prefix + "status", SIGNED_IN)[0], 200)
            self.assertEqual(request(self.socket, "GET", prefix + "status")[0], 401)

    def test_page_and_health_are_public_but_nothing_else_on_disk_is(self):
        status, page, reply = request(self.socket, "GET", "/dev-spacetrend/")
        self.assertEqual((status, reply.headers["Cache-Control"]), (200, "no-cache"))
        self.assertIn(b"<title>SpaceTrend", page)
        self.assertEqual(request(self.socket, "GET", "/app.js?v=1")[0], 200)
        self.assertEqual(request(self.socket, "GET", "/health")[1], {"status": "ok", "version": "1.2.3"})
        for path in ("/../src/store.py", "/%2e%2e/build.py", "/data/spacetrend.db", "/config.ini"):
            self.assertEqual(request(self.socket, "GET", path)[0], 401)
            self.assertEqual(request(self.socket, "GET", path, SIGNED_IN)[0], 404)

    def test_state_changes_need_post_with_json(self):
        self.assertEqual(self.get("scan")[0], 405)
        self.assertEqual(self.post("scan", {}, kind="text/plain")[0], 415)
        self.assertEqual(self.post("scan", {}, kind="application/x-www-form-urlencoded")[0], 415)
        self.assertFalse(self.app.scan_requested)
        self.assertEqual(self.post("scan", {})[0], 202)
        self.assertEqual(self.post("scan", {}), (409, {"error": "already_running"}))

    def test_other_methods_and_large_bodies(self):
        status, _, reply = request(self.socket, "OPTIONS", "/v2/proxy/dev-spacetrend/status",
                                   {"Origin": "https://evil.example"})
        self.assertEqual(status, 204)
        self.assertIn("X-Csrf-Token", reply.headers["Access-Control-Allow-Headers"])
        self.assertIsNone(reply.headers["Access-Control-Allow-Origin"])
        for origin, allowed in (("http://nas:8181", "http://nas:8181"), ("http://nas", None),
                                ("http://nas:8181.evil.example", None), ("null", None)):
            reply = request(self.socket, "OPTIONS", "/status", {"Origin": origin, "Host": "nas:8181"})[2]
            self.assertEqual(reply.headers["Access-Control-Allow-Origin"], allowed)
        headers = {**SIGNED_IN, "Content-Type": "application/json"}
        self.assertEqual(request(self.socket, "DELETE", "/settings", headers)[0], 405)
        self.assertEqual(request(self.socket, "POST", "/settings",
                                 {**headers, "Content-Length": "70000"})[0], 413)
        self.assertEqual(request(self.socket, "POST", "/settings", headers, "{oops")[0], 400)

    def test_keep_alive_and_a_hundred_connections(self):
        clients = [http.client.HTTPConnection("localhost", timeout=10) for _ in range(100)]
        for _ in range(2):              # the second round reuses every connection
            for client in clients:
                self.assertEqual(request(self.socket, "GET", "/status", SIGNED_IN,
                                         connection=client)[0], 200)
        for client in clients:
            client.close()


class ApiTest(HttpCase):
    def test_settings_are_checked(self):
        good = {"shares": [str(self.photos)], "scan_time": "23:45", "large_mb": 5, "warn_days": 60}
        self.assertEqual(self.post("settings", good), (200, {"settings": good}))
        for bad in ({"shares": ["/etc"]}, {"shares": [str(self.photos) + "/.."]}, {"shares": "x"},
                    {"shares": [1]}, {"scan_time": "24:00"}, {"scan_time": "3:00"}, {"scan_time": 3},
                    {"large_mb": 0}, {"large_mb": True}, {"warn_days": "9"}, {"warn_days": 9999},
                    {"other": 1}, {}, [], None):
            with self.subTest(bad=bad):
                self.assertEqual(self.post("settings", bad), (400, {"error": "bad_settings"}))
        self.assertEqual(self.app.store.settings(), good)

    def test_growth_volumes_and_warning(self):
        self.assertEqual(self.get("growth?days=5")[0], 400)
        self.assertEqual(self.get("growth?days=1")[1]["status"], "no_scan")
        self.post("settings", {"shares": [str(self.photos)], "large_mb": 1})
        for day in range(20):
            self.now += DAY
            self.write(self.photos / f"{day}.bin", 1)
            self.used = (500 + 20 * day) * MB       # 120 MB left at the end: 6 days
            self.app.scan()
        status, growth = self.get("growth?days=7")
        self.assertEqual((status, growth["grew"][0]["change"]), (200, 7 * MB))
        volume = self.get("volumes")[1]["volumes"][0]
        self.assertAlmostEqual(volume["forecast"]["days"], 6, places=3)
        self.assertTrue(volume["warning"])
        self.post("settings", {"warn_days": 5})
        self.assertFalse(self.get("volumes")[1]["volumes"][0]["warning"])
        self.assertEqual(self.get("status")[1]["scanned"][0]["status"], "ok")

    def test_schedule(self):
        clock = lambda *t: time.mktime((*t, 0, 0, 0, -1))
        self.now = clock(2026, 12, 20, 10, 0)
        self.assertTrue(self.app.due())         # never scanned: catch up now
        self.app.tick()
        self.assertFalse(self.app.due())
        self.assertEqual(self.app.next_scan(), clock(2026, 12, 21, 3, 0))
        self.now = clock(2026, 12, 21, 2, 59)
        self.assertFalse(self.app.due())
        self.now = clock(2026, 12, 21, 3, 0)
        self.assertTrue(self.app.due())
        self.now = clock(2026, 12, 25, 18, 0)   # switched off for days: one scan, not four
        self.app.tick()
        self.assertFalse(self.app.due())
        self.assertEqual(len(self.app.store.rows("SELECT 1 FROM scans")), 2)

    def test_scans_longer_than_a_day_leave_a_pause(self):
        starts = []

        def slow(store, *_):
            starts.append(self.now)
            scan = store.begin_scan(self.now, 1)
            self.now += 26 * 3600
            scan.commit(self.now)
            return "done"
        self.addCleanup(setattr, scanner, "run_scan", scanner.run_scan)
        scanner.run_scan = slow
        self.now = time.mktime((2026, 12, 20, 3, 0, 0, 0, 0, -1))
        for _ in range(5 * 24):
            self.app.tick()
            self.now += 3600
        self.assertEqual({later - earlier for earlier, later in zip(starts, starts[1:])}, {2 * DAY})

    def test_one_scan_with_a_clock_in_the_future(self):
        for day in (0, 1, 3650, 2):
            self.now = START + day * DAY
            self.assertTrue(self.app.due())
            self.app.tick()
        self.assertEqual(self.app.store.last_scan()["started"], START + 2 * DAY)
        self.assertEqual(len(self.app.store.rows("SELECT 1 FROM scans")), 4)    # none was pruned
        volume = self.get("volumes")[1]["volumes"][0]
        self.assertEqual((volume["ts"], len(volume["history"])), (START + 2 * DAY, 3))
        self.assertEqual(self.get("growth?days=1")[1]["from"], START + DAY)

    def test_failing_and_interrupted_scans_are_shown(self):
        self.write(self.photos / "a.bin", 1)
        self.app.store.save_settings({"shares": [str(self.photos)]})
        for day in range(31):
            self.now = START + day * DAY
            self.used = (500 + 10 * day) * MB
            self.app.scan()
        self.assertEqual(self.get("status")[1]["last_attempt"], {"started": self.now, "status": "done"})
        self.addCleanup(setattr, scanner, "run_scan", scanner.run_scan)
        original, scanner.run_scan = scanner.run_scan, None     # fails before anything is stored
        self.now += 25 * DAY
        self.app.tick()
        self.assertEqual(self.get("status")[1]["last_attempt"], {"started": self.now, "status": "failed"})
        volume = self.get("volumes")[1]["volumes"][0]
        self.assertEqual((volume["forecast"]["status"], volume["forecast"]["age_days"]), ("stale", 25))
        self.assertTrue(volume["warning"])

        scanner.run_scan = original
        self.app.stop.set()                                     # switched off during every scan
        for _ in range(2):
            self.now += DAY
            self.app.scan()
        self.app.last_attempt = None                            # as after a restart
        self.assertEqual(self.get("status")[1]["last_attempt"]["status"], "interrupted")
        volume = self.get("volumes")[1]["volumes"][0]
        self.assertEqual((volume["ts"], volume["forecast"]["age_days"]), (self.now, 0))

    def test_failed_scan_is_not_repeated_in_a_loop(self):
        def broken(_):
            raise RuntimeError("simulated")
        self.app.statvfs = broken
        self.app.tick()
        self.assertEqual(self.app.store.rows("SELECT status FROM scans"), [{"status": "failed"}])
        self.assertFalse(self.app.due())
        self.assertEqual(self.get("status")[0], 200)

    @unittest.skipIf(os.geteuid() == 0, "root can write everywhere")
    def test_unwritable_data_folder_is_reported(self):
        locked = self.folder / "locked"
        locked.mkdir(mode=0o500)
        self.server.app = spacetrend.App("dev-spacetrend", "1", str(self.nas), str(locked),
                                         str(ROOT / "webui"))
        self.assertEqual(self.get("status"), (503, {"error": "database_unavailable"}))
        self.assertEqual(self.get("health")[1]["status"], "database_unavailable")
        locked.chmod(0o700)
        self.server.app.tick()                  # recovers without a restart
        self.assertEqual(self.get("status")[0], 200)


class EraseTest(HttpCase):
    def test_erase_needs_a_session_and_a_confirmation(self):
        self.app.store.save_settings({"warn_days": 5})
        self.assertEqual(self.post("erase", {"confirm": "erase"}, {})[0], 401)
        self.assertEqual(self.post("erase", {})[0], 400)
        self.assertEqual(self.app.store.settings()["warn_days"], 5)

    def test_erase_deletes_everything_and_stops_scanning(self):
        folder = self.nas / "Volume1/photos-secretname"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "holiday-secretname.bin").write_bytes(b"x" * 3 * MB)
        self.assertEqual(self.post("settings", {"shares": [str(folder)], "large_mb": 1})[0], 200)
        self.app.scan()
        self.assertTrue(self.app.store.last_scan())
        self.assertEqual(self.post("erase", {"confirm": "erase"}), (200, {"erased": True}))
        self.assertEqual(self.app.store.settings()["shares"], [])
        status = self.get("status")[1]
        self.assertIsNone(status["last_scan"])
        self.assertIsNone(status["last_attempt"])
        for path in self.data.iterdir():        # also not in the free pages of the database
            self.assertNotIn(b"secretname", path.read_bytes(), path.name)

    def test_erase_waits_for_a_running_scan(self):
        with self.app.scan_lock:
            self.assertEqual(self.post("erase", {"confirm": "erase"})[0], 409)


class SocketTest(NasCase):
    def test_the_socket_comes_back_after_somebody_deleted_it(self):
        app = spacetrend.App("dev-spacetrend", "1.2.3", str(self.nas), str(self.data), str(ROOT / "webui"),
                             lambda: self.now, self.statvfs)
        path = self.folder / "api/x.sock"
        thread = threading.Thread(target=spacetrend.serve, args=(app, str(path)))
        thread.start()
        try:
            for _ in range(2):
                for _ in range(100):
                    with contextlib.suppress(OSError):
                        self.assertEqual(request(str(path), "GET", "/health")[0], 200)
                        break
                    time.sleep(0.1)
                else:
                    self.fail("no answer")
                path.unlink()
        finally:
            app.shutdown()
            thread.join(10)
        self.assertFalse(thread.is_alive())


class ProcessTest(NasCase):
    """Runs the program exactly as it lies in the package."""

    @unittest.skipIf(os.geteuid() == 0, "refuses to run as root")
    def test_start_serve_and_stop(self):
        from tools import demo
        app, base = demo.unpack(self.folder)
        (base / "config.ini").unlink()          # TOS owns that file: the service must not need it
        path = self.folder / "s.sock"
        stale = socket.socket(socket.AF_UNIX)
        stale.bind(str(path))                   # left behind by a crash
        stale.close()
        process = subprocess.Popen(
            [sys.executable, str(base / "bin/spacetrend"), "--root", str(self.nas), "--socket", str(path)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"})
        try:
            for _ in range(100):
                try:
                    status, page, _ = request(str(path), "GET", f"/{app['id']}/")
                    break
                except OSError:
                    time.sleep(0.1)
            self.assertEqual(status, 200)
            self.assertIn(f'content="{app["id"]}"'.encode(), page)
            for _ in range(100):
                last = request(str(path), "GET", "/status", SIGNED_IN)[1]["last_scan"]
                if last:
                    break
                time.sleep(0.1)
            self.assertEqual(last["status"], "done")        # the catch-up scan ran by itself
        finally:
            process.send_signal(signal.SIGTERM)
            output, _ = process.communicate(timeout=10)
        self.assertEqual(process.returncode, 0, output)
        self.assertFalse(path.exists())
        self.assertRegex(output, r"^\[\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\] \[INFO\] \[\w+\] ")
        self.assertNotIn(str(self.nas), output)             # no folder names in the log
        self.assertEqual(stat.S_IMODE(os.stat(base / "data/spacetrend.db").st_mode), 0o600)
        # Apple's own SQLite keeps the -wal and -shm files; nothing else may appear.
        self.assertLessEqual({p.name for p in (base / "data").iterdir()},
                             {"spacetrend.db", "spacetrend.db-wal", "spacetrend.db-shm"})


if __name__ == "__main__":
    unittest.main()
