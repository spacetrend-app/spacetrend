"""Shared pieces: a throwaway folder that looks like a NAS, and a settable clock."""
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
for folder in (ROOT, ROOT / "src"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import scanner  # noqa: E402
from store import Store  # noqa: E402

MB = 2 ** 20
DAY = 86400
START = 1_790_000_000.0


class NasCase(unittest.TestCase):
    """self.nas is the pretend "/" and contains Volume1/photos and Volume1/docs."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="st-"))
        self.addCleanup(self.remove)
        self.nas, self.data = self.folder / "nas", self.folder / "data"
        self.data.mkdir()
        self.photos, self.docs = self.nas / "Volume1/photos", self.nas / "Volume1/docs"
        self.photos.mkdir(parents=True)
        self.docs.mkdir()
        self.now = START
        self.used = 0
        self.total = 1000 * MB

    def remove(self):
        for folder, names, _ in os.walk(self.folder):
            for name in names:
                if not os.path.islink(os.path.join(folder, name)):
                    os.chmod(os.path.join(folder, name), 0o700)
        shutil.rmtree(self.folder)

    def write(self, path, megabytes, mtime=None):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(os.urandom(int(megabytes * MB)))
        when = self.now if mtime is None else mtime
        os.utime(path, (when, when))
        return path

    def disk(self, path):
        return os.lstat(path).st_blocks * 512

    def statvfs(self, volume):
        free = int(self.total - self.used)
        return SimpleNamespace(f_frsize=1, f_blocks=self.total, f_bfree=free, f_bavail=free)

    def open_store(self, *shares, **settings):
        self.store = Store(str(self.data))
        self.store.save_settings({"shares": [str(s) for s in shares or (self.photos, self.docs)],
                                  "large_mb": 1, **settings})
        return self.store

    def scan(self, day=None, stop=None):
        if day is not None:
            self.now = START + day * DAY
        return scanner.run_scan(self.store, str(self.nas), stop or threading.Event(),
                                {"files": 0, "share": ""}, lambda: self.now, self.statvfs)

    def folders(self):
        """{path below Volume1: row} as of the latest scan."""
        base = str(self.nas / "Volume1") + "/"
        return {r["path"][len(base):]: r for r in
                self.store.rows("SELECT * FROM folder_sizes WHERE end_scan IS NULL")}
