"""Read-only scan of shared folders.

Folders are listed and entries are looked at with lstat. Files are never opened,
symbolic links are never followed, and the scan never leaves the file system the
share is on.
"""
from __future__ import annotations

import contextlib
import hashlib
import os
import re
import stat
import time

VOLUME_NAME = re.compile(r"Volume\d+$")
SKIP_NAMES = {"#recycle", "DockerAppData", "lost+found"}


class Stopped(Exception):
    """The service is shutting down."""


def clean(path: str) -> str:
    """Make a file name safe for SQLite and JSON (names may not be valid UTF-8)."""
    return path.encode("utf-8", "surrogateescape").decode("utf-8", "backslashreplace")


def skipped(name: str) -> bool:
    return name.startswith(("@", ".")) or name in SKIP_NAMES


def find_volumes(root: str) -> list:
    try:
        names = [e.name for e in os.scandir(root) if VOLUME_NAME.match(e.name) and e.is_dir()]
    except OSError:
        return []
    return [os.path.join(root, n) for n in sorted(names, key=lambda n: int(n[6:]))]


def can_list(path: str) -> bool:
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                entry.stat(follow_symlinks=False)   # listing needs r, lstat needs x
                break
        return True
    except FileNotFoundError:
        return os.path.isdir(path)      # the first entry vanished, the folder did not
    except OSError:
        return False


def find_shares(root: str) -> list:
    """Every shared folder on every volume: [{path, volume, readable}]."""
    shares = []
    for volume in find_volumes(root):
        try:
            names = sorted(e.name for e in os.scandir(volume)
                           if not skipped(e.name) and e.is_dir(follow_symlinks=False))
        except OSError:
            continue
        for name in names:
            path = os.path.join(volume, name)
            shares.append({"path": clean(path), "real": path, "volume": volume,
                           "readable": can_list(path)})
    return shares


class ShareScan:
    """Walks one share and hands folder totals and large files to `sink`.

    sink.folder(path, depth, totals), sink.file(path, volume, stat),
    sink.first_link(dev, ino) -> bool, sink.flush(), sink.max_depth

    A folder waiting to be listed is a pair (path, inode number).
    """

    def __init__(self, share: dict, floor: int, sink, stop, progress: dict):
        self.share, self.floor, self.sink = share, floor, sink
        self.stop, self.progress = stop, progress
        self.problems = 0
        self.signature = 0      # order-independent fingerprint of what was unreadable

    def run(self) -> None:
        try:
            st = os.lstat(self.share["real"])
        except OSError:
            return self._problem(self.share["real"])
        self.device = st.st_dev
        self._folder((self.share["real"], st.st_ino), 0)

    def _problem(self, path: str) -> None:
        self.problems += 1
        digest = hashlib.sha256(path.encode("utf-8", "surrogateescape")).digest()
        self.signature = (self.signature + int.from_bytes(digest[:7], "big")) % 2 ** 62

    def _folder(self, folder: tuple, depth: int) -> list:
        """Totals [size, disk, files] of a folder; recorded down to max_depth."""
        totals, subfolders = self._list(folder, top=depth == 0)
        for sub in subfolders:
            if depth < self.sink.max_depth:
                part = self._folder(sub, depth + 1)
            else:
                part = self._deep(sub)
            totals = [a + b for a, b in zip(totals, part)]
        self.sink.folder(clean(folder[0]), depth, totals)
        return totals

    def _deep(self, folder: tuple) -> list:
        totals, pending = [0, 0, 0], [folder]
        while pending:
            part, subfolders = self._list(pending.pop())
            totals = [a + b for a, b in zip(totals, part)]
            pending.extend(reversed(subfolders))
        return totals

    @contextlib.contextmanager
    def _entries(self, path: str, inode: int):
        """The entries of a folder. Some time may have passed since it was found: if
        another folder or a link has taken its place, it counts as deleted."""
        handle = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            st = os.fstat(handle)
            if (st.st_dev, st.st_ino) != (self.device, inode):
                raise FileNotFoundError(path)
            with os.scandir(handle) as entries:
                yield entries
        finally:
            os.close(handle)

    def _list(self, folder: tuple, top: bool = False):
        """Totals of the files directly in a folder, plus its subfolders."""
        path, inode = folder
        size = disk = files = 0
        subfolders = []
        try:
            with self._entries(path, inode) as entries:
                for entry in entries:
                    if self.stop.is_set():
                        raise Stopped()
                    self.sink.flush()
                    entry_path = os.path.join(path, entry.name)
                    if top and skipped(entry.name) and not entry.name.startswith("."):
                        continue
                    try:
                        st = entry.stat(follow_symlinks=False)
                    except FileNotFoundError:
                        continue                    # deleted while we were looking
                    except OSError:
                        self._problem(entry_path)
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        if st.st_dev == self.device:
                            subfolders.append((entry_path, st.st_ino))
                    elif stat.S_ISREG(st.st_mode):
                        if st.st_nlink > 1 and not self.sink.first_link(st.st_dev, st.st_ino):
                            continue                # another name of a counted file
                        used = st.st_blocks * 512
                        size, disk, files = size + st.st_size, disk + used, files + 1
                        if used >= self.floor:
                            self.sink.file(clean(entry_path), self.share["volume"], st)
        except (FileNotFoundError, NotADirectoryError):
            if top:
                self._problem(path)
        except OSError:
            self._problem(path)
        self.progress["files"] += files
        subfolders.sort()       # stable order: a hard link is always charged to the same folder
        return [size, disk, files], subfolders


def sample_volumes(root: str, statvfs=os.statvfs) -> list:
    samples = []
    for volume in find_volumes(root):
        try:
            st = statvfs(volume)
        except OSError:
            continue
        samples.append({"volume": volume, "total": st.f_blocks * st.f_frsize,
                        "used": (st.f_blocks - st.f_bfree) * st.f_frsize,
                        "avail": st.f_bavail * st.f_frsize})
    return samples


def run_scan(store, root: str, stop, progress: dict, clock=time.time, statvfs=os.statvfs) -> str:
    """One complete scan. Returns the final status: done, interrupted or failed."""
    settings = store.settings()
    floor = max(1, settings["large_mb"] * 2 ** 20 // 4)     # see README, "Large files"
    chosen = set(settings["shares"])
    scan = store.begin_scan(clock(), floor)
    try:
        scan.add_samples(sample_volumes(root, statvfs), clock())
        found = {s["path"]: s for s in find_shares(root)}
        for path in sorted(chosen):
            share = found.get(path)
            if share is None or not share["readable"]:
                scan.add_share(path, "no_access" if share else "missing", 0, 0)
                continue
            progress["share"] = path
            scan.begin_share()
            walk = ShareScan(share, scan.floor, scan, stop, progress)
            walk.run()
            status = "link_limit" if scan.links_full else "ok"
            scan.add_share(path, status, walk.problems, walk.signature)
        scan.commit(clock())
        return "done"
    except Stopped:
        scan.abort("interrupted", clock())
        return "interrupted"
    except Exception:
        scan.abort("failed", clock())
        raise
