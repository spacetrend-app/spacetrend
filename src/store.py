"""SQLite history.

Folder sizes and large files are stored as intervals: a row is valid from
`first_scan` until just before `end_scan` (NULL = still valid). An unchanged
folder therefore costs one row however many scans see it.
"""
from __future__ import annotations

import contextlib
import json
import os
import sqlite3
import time

KEEP_SCAN_DAYS = 180
KEEP_SAMPLE_DAYS = 800
MAX_DB_BYTES = 200 * 2 ** 20        # history is trimmed, oldest first, above this
MAX_STAGING_BYTES = 40 * 2 ** 20    # one scan's folder list / large-file list, each
MAX_LINKS = 3_000_000               # hard-linked files remembered during one scan
MAX_DEPTH = 3                       # folder levels recorded below the share

DEFAULTS = {"shares": [], "scan_time": "03:00", "large_mb": 100, "warn_days": 30}

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS scans(
  id INTEGER PRIMARY KEY AUTOINCREMENT, started REAL NOT NULL, finished REAL,
  status TEXT NOT NULL, floor INTEGER NOT NULL, depth INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS scan_shares(
  scan INTEGER NOT NULL, path TEXT NOT NULL, status TEXT NOT NULL,
  problems INTEGER NOT NULL, signature INTEGER NOT NULL, PRIMARY KEY(scan, path));
CREATE TABLE IF NOT EXISTS volume_samples(
  scan INTEGER NOT NULL, ts REAL NOT NULL, volume TEXT NOT NULL,
  total INTEGER NOT NULL, used INTEGER NOT NULL, avail INTEGER NOT NULL,
  PRIMARY KEY(volume, scan));
CREATE TABLE IF NOT EXISTS folder_sizes(
  path TEXT NOT NULL, size INTEGER NOT NULL, disk INTEGER NOT NULL,
  files INTEGER NOT NULL, first_scan INTEGER NOT NULL, end_scan INTEGER);
CREATE UNIQUE INDEX IF NOT EXISTS folder_now ON folder_sizes(path) WHERE end_scan IS NULL;
CREATE INDEX IF NOT EXISTS folder_first ON folder_sizes(first_scan);
CREATE INDEX IF NOT EXISTS folder_end ON folder_sizes(end_scan);
CREATE TABLE IF NOT EXISTS large_files(
  path TEXT NOT NULL, volume TEXT NOT NULL, ino INTEGER NOT NULL, size INTEGER NOT NULL,
  disk INTEGER NOT NULL, mtime REAL NOT NULL, first_scan INTEGER NOT NULL, end_scan INTEGER);
CREATE UNIQUE INDEX IF NOT EXISTS file_now ON large_files(path) WHERE end_scan IS NULL;
CREATE INDEX IF NOT EXISTS file_first ON large_files(first_scan);
CREATE INDEX IF NOT EXISTS file_end ON large_files(end_scan);
CREATE TABLE IF NOT EXISTS new_folders(
  path TEXT PRIMARY KEY, depth INTEGER, size INTEGER, disk INTEGER, files INTEGER);
CREATE TABLE IF NOT EXISTS new_files(
  path TEXT PRIMARY KEY, volume TEXT, ino INTEGER, size INTEGER, disk INTEGER, mtime REAL);
CREATE TABLE IF NOT EXISTS new_links(
  dev INTEGER, ino INTEGER, PRIMARY KEY(dev, ino)) WITHOUT ROWID;
"""
STAGING = ("new_folders", "new_files", "new_links")


def signed(number: int) -> int:
    """Device and inode numbers may use all 64 bits; SQLite integers are signed."""
    return number & (2 ** 63 - 1)


class Store:
    def __init__(self, folder: str):
        self.path = os.path.join(folder, "spacetrend.db")
        with self.db() as db:
            if db.execute("PRAGMA page_count").fetchone()[0] == 0:
                db.execute("PRAGMA auto_vacuum=INCREMENTAL")
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
            with db:
                db.execute("UPDATE scans SET status='interrupted' WHERE status='running'")
                for table in STAGING:
                    db.execute(f"DELETE FROM {table}")

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=20)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA synchronous=NORMAL")
        db.execute("PRAGMA temp_store=MEMORY")              # never use the system /tmp
        db.execute("PRAGMA journal_size_limit=16777216")
        return db

    @contextlib.contextmanager
    def db(self):
        db = self.connect()
        try:
            yield db
        finally:
            db.close()

    def rows(self, sql: str, *args) -> list:
        with self.db() as db:
            return [dict(r) for r in db.execute(sql, args)]

    # settings -----------------------------------------------------------------
    def settings(self) -> dict:
        saved = {r["key"]: json.loads(r["value"]) for r in self.rows("SELECT * FROM settings")}
        return {**DEFAULTS, **{k: v for k, v in saved.items() if k in DEFAULTS}}

    def save_settings(self, values: dict) -> None:
        with self.db() as db, db:
            db.executemany("INSERT OR REPLACE INTO settings VALUES(?,?)",
                           [(k, json.dumps(v)) for k, v in values.items()])

    def erase(self) -> None:
        """Deletes everything that was recorded, also from the free pages of the file."""
        with self.db() as db:
            with db:
                for table in ("scans", "scan_shares", "volume_samples", "folder_sizes",
                              "large_files", "settings", *STAGING):
                    db.execute(f"DELETE FROM {table}")
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
            db.execute("VACUUM")
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()

    # scans --------------------------------------------------------------------
    def begin_scan(self, started: float, floor: int) -> "ScanWriter":
        return ScanWriter(self, started, floor)

    def last_scan(self):
        rows = self.rows("SELECT * FROM scans WHERE status='done' ORDER BY id DESC LIMIT 1")
        return rows[0] if rows else None

    def last_attempt(self):
        rows = self.rows("SELECT started,status FROM scans WHERE status<>'running' "
                         "ORDER BY id DESC LIMIT 1")
        return rows[0] if rows else None

    def scan_before(self, moment: float, scan_id: int):
        """Newest completed scan started at or before `moment`, older than scan_id."""
        rows = self.rows("SELECT * FROM scans WHERE status='done' AND started<=? AND id<? "
                         "ORDER BY started DESC LIMIT 1", moment, scan_id)
        return rows[0] if rows else None

    def attempted_since(self, moment: float, now: float) -> bool:
        """A scan that ended after `moment` counts too: one that needs longer than a day
        is followed by a pause. A start in the future comes from a wrongly set clock."""
        return bool(self.rows("SELECT 1 FROM scans WHERE status IN ('done','failed','running') "
                              "AND COALESCE(finished,started)>=? AND started<=? LIMIT 1", moment, now))

    def shares_of(self, scan_id: int) -> dict:
        return {r["path"]: r for r in self.rows("SELECT * FROM scan_shares WHERE scan=?", scan_id)}

    def samples(self, volume: str, now: float) -> list:
        return self.rows("SELECT ts,total,used,avail FROM volume_samples "
                         "WHERE volume=? AND ts<=? ORDER BY ts", volume, now)

    def newest_samples(self, now: float) -> dict:
        """The latest reading of every volume, also if that scan was not completed."""
        scan = self.rows("SELECT MAX(scan) AS id FROM volume_samples WHERE ts<=?", now)[0]["id"]
        return self.samples_of(scan)

    def samples_of(self, scan_id: int) -> dict:
        return {r["volume"]: r for r in
                self.rows("SELECT * FROM volume_samples WHERE scan=?", scan_id)}

    # size limits ----------------------------------------------------------------
    def used_bytes(self, db) -> int:
        pages, free, size = (db.execute(f"PRAGMA {p}").fetchone()[0]
                             for p in ("page_count", "freelist_count", "page_size"))
        return (pages - free) * size

    def prune(self, now: float, limit: int = MAX_DB_BYTES) -> None:
        with self.db() as db:
            def drop(where, *args):
                with db:
                    db.execute(f"DELETE FROM scans WHERE {where}", args)
                    db.execute("DELETE FROM scan_shares WHERE scan NOT IN (SELECT id FROM scans)")
                    oldest = db.execute("SELECT MIN(id) FROM scans WHERE status='done'").fetchone()[0]
                    for table in ("folder_sizes", "large_files"):
                        db.execute(f"DELETE FROM {table} WHERE end_scan<=?", (oldest or 0,))

            done = db.execute("SELECT id,started FROM scans WHERE status='done' "
                              "ORDER BY id DESC LIMIT 2").fetchall()
            newest = done[0]["id"] if done else 0
            # One scan with a wrongly set clock must not make the whole history look old.
            now = min(now, done[-1]["started"]) if done else now
            drop("id<>? AND started<?", newest, now - KEEP_SCAN_DAYS * 86400)
            with db:
                db.execute("DELETE FROM volume_samples WHERE scan<>? AND ts<?",
                           (newest, now - KEEP_SAMPLE_DAYS * 86400))
            while self.used_bytes(db) > limit:
                ids = [r[0] for r in db.execute(
                    "SELECT id FROM scans WHERE id<>? ORDER BY id", (newest,))]
                if not ids:
                    break
                drop("id<=? AND id<>?", ids[len(ids) // 10], newest)
            db.execute("PRAGMA incremental_vacuum").fetchall()
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()


class ScanWriter:
    """Collects one scan in staging tables and merges it in one transaction.

    A scan that is interrupted leaves the folder history untouched.
    """

    def __init__(self, store: Store, started: float, floor: int):
        self.store, self.floor, self.max_depth = store, floor, MAX_DEPTH
        self.started, self.links, self.links_full = started, 0, False
        self.pending = 0
        self.db = store.connect()
        with self.db:
            for table in STAGING:
                self.db.execute(f"DELETE FROM {table}")
            self.id = self.db.execute(
                "INSERT INTO scans(started,status,floor,depth) VALUES(?,'running',?,?)",
                (started, floor, MAX_DEPTH)).lastrowid
        self.flushed = time.monotonic()

    def _tick(self) -> None:
        self.pending += 1
        if self.pending % 20000 == 0:
            self._trim()
        self.flush()

    def flush(self) -> None:
        """Commit about once a second so other writers can get in. The walk calls this for
        every entry, because a slow folder may have nothing to record for minutes."""
        if time.monotonic() - self.flushed > 1:
            self.db.commit()
            self.flushed = time.monotonic()

    def _bytes(self, table: str) -> int:
        return self.db.execute(
            f"SELECT TOTAL(2*LENGTH(CAST(path AS BLOB))+120) FROM {table}").fetchone()[0]

    def _trim(self) -> None:
        """Too much detail for the size limit: record fewer levels / only larger files."""
        while self.max_depth > 0 and self._bytes("new_folders") > MAX_STAGING_BYTES:
            self.max_depth -= 1
            self.db.execute("DELETE FROM new_folders WHERE depth>?", (self.max_depth,))
        while self._bytes("new_files") > MAX_STAGING_BYTES:
            middle = self.db.execute("SELECT disk FROM new_files ORDER BY disk LIMIT 1 OFFSET "
                                     "(SELECT COUNT(*)/2 FROM new_files)").fetchone()[0]
            self.floor = middle + 1
            self.db.execute("DELETE FROM new_files WHERE disk<?", (self.floor,))

    def folder(self, path: str, depth: int, totals: list) -> None:
        if depth <= self.max_depth:         # may have been lowered during this scan
            self.db.execute("INSERT OR REPLACE INTO new_folders VALUES(?,?,?,?,?)",
                            (path, depth, *totals))
            self._tick()

    def file(self, path: str, volume: str, st) -> None:
        if st.st_blocks * 512 >= self.floor:
            self.db.execute("INSERT OR REPLACE INTO new_files VALUES(?,?,?,?,?,?)",
                            (path, volume, signed(st.st_ino), st.st_size,
                             st.st_blocks * 512, st.st_mtime))
            self._tick()

    def begin_share(self) -> None:
        """Hard links are counted once per share. Counting them once overall would move
        a file from share to share whenever other shares are ticked or unticked."""
        with self.db:
            self.db.execute("DELETE FROM new_links")
        self.links, self.links_full = 0, False

    def first_link(self, dev: int, ino: int) -> bool:
        if self.links >= MAX_LINKS:
            self.links_full = True
            return True
        added = self.db.execute("INSERT OR IGNORE INTO new_links VALUES(?,?)",
                                (signed(dev), signed(ino))).rowcount
        self.links += added
        self._tick()
        return bool(added)

    def add_share(self, path: str, status: str, problems: int, signature: int) -> None:
        with self.db:
            self.db.execute("INSERT INTO scan_shares VALUES(?,?,?,?,?)",
                            (self.id, path, status, problems, signature))

    def add_samples(self, samples: list, ts: float) -> None:
        """Stored at once and kept even if the scan is not completed."""
        with self.db:
            self.db.executemany("INSERT INTO volume_samples VALUES(?,?,?,?,?,?)",
                                [(self.id, ts, s["volume"], s["total"], s["used"], s["avail"])
                                 for s in samples])

    def _merge(self, target: str, source: str, columns: str) -> None:
        same = " AND ".join(f"n.{c}=t.{c}" for c in columns.split(","))
        self.db.execute(f"UPDATE {target} AS t SET end_scan=? WHERE end_scan IS NULL "
                        f"AND NOT EXISTS (SELECT 1 FROM {source} n WHERE {same})", (self.id,))
        self.db.execute(f"INSERT INTO {target}({columns},first_scan) SELECT {columns},? "
                        f"FROM {source} n WHERE NOT EXISTS (SELECT 1 FROM {target} t "
                        f"WHERE t.path=n.path AND t.end_scan IS NULL)", (self.id,))

    def commit(self, finished: float) -> None:
        with self.db:
            self._trim()
            self._merge("folder_sizes", "new_folders", "path,size,disk,files")
            self._merge("large_files", "new_files", "path,volume,ino,size,disk,mtime")
            for table in STAGING:
                self.db.execute(f"DELETE FROM {table}")
            self.db.execute("UPDATE scans SET status='done',finished=?,floor=?,depth=? WHERE id=?",
                            (finished, self.floor, self.max_depth, self.id))
        self.db.close()
        self.store.prune(finished)

    def abort(self, status: str, finished: float) -> None:
        self.db.rollback()
        with self.db:
            for table in STAGING:
                self.db.execute(f"DELETE FROM {table}")
            self.db.execute("DELETE FROM scan_shares WHERE scan=?", (self.id,))
            self.db.execute("UPDATE scans SET status=?,finished=? WHERE id=?",
                            (status, finished, self.id))
        self.db.close()
