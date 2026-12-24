import contextlib
import os
import sys
import threading
import time
import unittest

from helpers import MB, NasCase
import scanner
import store as store_module

audit = {"root": None, "events": []}


def record(event, args):
    # O_DIRECTORY: the system refuses to open anything but a folder
    listing = event == "os.scandir" or event == "open" and args[2] & os.O_DIRECTORY
    if audit["root"] and not listing:
        for arg in args:
            if isinstance(arg, (str, bytes)) and audit["root"] in os.fsdecode(arg):
                audit["events"].append((event, arg))
        if event.startswith(("socket.", "subprocess.", "os.system")):
            audit["events"].append((event, args))


sys.addaudithook(record)


class ScanTest(NasCase):
    def test_totals_include_deep_folders(self):
        self.write(self.photos / "a.jpg", 1)
        self.write(self.photos / "1/2/3/4/5/deep.jpg", 2)
        self.open_store()
        self.assertEqual(self.scan(), "done")
        folders = self.folders()
        self.assertEqual(folders["photos"]["size"], 3 * MB)
        self.assertEqual(folders["photos"]["files"], 2)
        self.assertEqual(folders["photos/1/2/3"]["size"], 2 * MB)
        self.assertNotIn("photos/1/2/3/4", folders)         # recorded three levels down
        self.assertEqual(folders["photos"]["disk"], self.disk(self.photos / "a.jpg")
                         + self.disk(self.photos / "1/2/3/4/5/deep.jpg"))

    def test_scan_only_lists_and_never_opens_or_connects(self):
        self.write(self.photos / "a.jpg", 1)
        self.open_store()
        audit.update(root=str(self.nas), events=[])
        try:
            self.scan()
        finally:
            audit["root"] = None
        self.assertEqual(audit["events"], [])

    def test_symbolic_links_are_not_followed(self):
        outside = self.write(self.folder / "outside/big.bin", 3)
        (self.photos / "file-link").symlink_to(outside)
        (self.photos / "folder-link").symlink_to(outside.parent)
        (self.photos / "loop").symlink_to(self.photos)
        (self.nas / "Volume1/linked-share").symlink_to(outside.parent)
        self.open_store()
        self.scan()
        self.assertEqual(self.folders()["photos"]["files"], 0)
        self.assertEqual(self.folders()["photos"]["size"], 0)
        self.assertNotIn(str(self.nas / "Volume1/linked-share"),
                         [s["path"] for s in scanner.find_shares(str(self.nas))])

    def test_a_folder_replaced_by_a_link_during_the_scan_is_not_followed(self):
        self.write(self.docs / "private/secret.bin", 4)
        self.write(self.photos / "z/own.bin", 1)
        (self.photos / "a").mkdir()
        self.open_store(self.photos)
        original = store_module.ScanWriter.folder
        self.addCleanup(setattr, store_module.ScanWriter, "folder", original)

        def folder(writer, path, depth, totals):
            if path.endswith("/a"):             # z is known by now, but not yet listed
                (self.photos / "z").rename(self.folder / "elsewhere")
                (self.photos / "z").symlink_to(self.docs / "private")
            original(writer, path, depth, totals)
        store_module.ScanWriter.folder = folder
        self.assertEqual(self.scan(), "done")
        self.assertEqual(self.store.rows("SELECT path FROM large_files"), [])
        self.assertEqual(self.folders()["photos"]["size"], 0)

    def test_hard_links_are_counted_once_per_share(self):
        original = self.write(self.docs / "a.bin", 2)
        os.link(original, self.docs / "b.bin")
        (self.photos / "sub").mkdir()
        os.link(original, self.photos / "sub/c.bin")
        self.open_store()
        self.scan()
        folders = self.folders()
        for share in ("docs", "photos"):
            self.assertEqual((folders[share]["size"], folders[share]["files"]), (2 * MB, 1))

    @unittest.skipIf(os.geteuid() == 0, "root can read everything")
    def test_unreadable_folder_is_reported_and_the_rest_is_scanned(self):
        self.write(self.photos / "secret/x.jpg", 1)
        self.write(self.photos / "open/y.jpg", 1)
        (self.photos / "secret").chmod(0)
        self.open_store()
        self.assertEqual(self.scan(), "done")
        share = self.store.shares_of(1)[str(self.photos)]
        self.assertEqual((share["status"], share["problems"]), ("ok", 1))
        self.assertEqual(self.folders()["photos"]["size"], MB)

    @unittest.skipIf(os.geteuid() == 0, "root can read everything")
    def test_unreadable_and_missing_shares(self):
        self.docs.chmod(0)
        self.open_store(self.photos, self.docs, self.nas / "Volume1/gone")
        self.scan()
        status = {p.rsplit("/", 1)[1]: s["status"] for p, s in self.store.shares_of(1).items()}
        self.assertEqual(status, {"photos": "ok", "docs": "no_access", "gone": "missing"})
        listed = {s["path"]: s["readable"] for s in scanner.find_shares(str(self.nas))}
        self.assertEqual(listed, {str(self.docs): False, str(self.photos): True})

    def test_system_folders_and_unticked_shares_are_skipped(self):
        for name in ("@apps", ".hidden", "#recycle", "DockerAppData", "lost+found"):
            (self.nas / "Volume1" / name).mkdir()
        (self.nas / "Volumes").mkdir()
        self.write(self.photos / "#recycle/old.jpg", 1)
        self.write(self.photos / "@tmp/cache", 1)
        self.write(self.photos / ".cache/x", 2)     # skipped on a volume, not in a share
        self.write(self.docs / "a.txt", 1)
        self.assertEqual([s["path"] for s in scanner.find_shares(str(self.nas))],
                         [str(self.docs), str(self.photos)])
        self.open_store(self.photos)
        self.scan()
        self.assertEqual(self.folders()["photos"]["size"], 2 * MB)
        self.assertNotIn("docs", self.folders())

    @unittest.skipIf(sys.platform == "darwin", "macOS file systems refuse such names")
    def test_names_that_are_not_utf8(self):
        with open(os.fsencode(self.photos) + b"/bad\xff.bin", "wb") as file:
            file.write(os.urandom(MB))
        self.open_store()
        self.assertEqual(self.scan(), "done")

    def test_clean_makes_undecodable_names_storable(self):
        self.assertEqual(scanner.clean(b"/a\xff/\xe5\xb9\xb4".decode("utf-8", "surrogateescape")),
                         "/a\\xff/\u5e74")

    def test_stopped_scan_keeps_the_volume_reading_but_no_folders(self):
        self.write(self.photos / "a.jpg", 1)
        self.open_store()
        self.scan(day=0)
        self.write(self.photos / "b.jpg", 1)
        stop = threading.Event()
        stop.set()
        self.assertEqual(self.scan(day=1, stop=stop), "interrupted")
        self.assertEqual(self.folders()["photos"]["size"], MB)
        self.assertEqual(self.store.last_scan()["id"], 1)
        self.assertEqual(self.store.last_attempt()["status"], "interrupted")
        self.assertEqual(len(self.store.samples(str(self.nas / "Volume1"), self.now)), 2)

    def test_settings_can_be_saved_while_a_slow_folder_is_listed(self):
        for number in range(30):
            self.write(self.photos / f"1/2/3/4/{number}", 0)
        self.open_store()
        deep, listing = str(self.photos / "1/2/3/4"), threading.Event()
        original = scanner.ShareScan._entries
        self.addCleanup(setattr, scanner.ShareScan, "_entries", original)

        @contextlib.contextmanager
        def slow(walk, path, inode):
            with original(walk, path, inode) as entries:
                yield entries if path != deep else self.slowly(entries, listing)
        scanner.ShareScan._entries = slow
        thread = threading.Thread(target=self.scan)
        thread.start()
        self.assertTrue(listing.wait(10))
        begun = time.monotonic()
        self.store.save_settings({"warn_days": 20})
        waited, still_running = time.monotonic() - begun, thread.is_alive()
        thread.join()
        self.assertTrue(still_running)
        self.assertLess(waited, 2.5)

    @staticmethod
    def slowly(entries, listing):
        for entry in entries:
            listing.set()
            time.sleep(0.1)
            yield entry

    def test_detail_is_reduced_when_one_scan_gets_too_big(self):
        for number in range(30):
            self.write(self.photos / f"{number:02}/x/y/f.bin", 0.01)
        self.addCleanup(setattr, store_module, "MAX_STAGING_BYTES", store_module.MAX_STAGING_BYTES)
        store_module.MAX_STAGING_BYTES = 15000
        self.open_store()
        self.scan()
        self.assertLess(self.store.last_scan()["depth"], 3)
        self.assertEqual(self.folders()["photos"]["files"], 30)     # the totals stay exact
        self.assertNotIn("photos/00/x/y", self.folders())


if __name__ == "__main__":
    unittest.main()
