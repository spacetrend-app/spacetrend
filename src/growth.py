"""Compares two scans: which folders grew, and which large files caused it."""
from __future__ import annotations

import os

DAY = 86400
SLACK = 2 * 3600        # daily scans do not start at exactly the same second
MAX_ROWS = 50
MAX_EVENTS = 12
MAX_FOLDERS = 60_000    # changed folders held in memory during one comparison

# Rows that differ between scan :base and now: as they were then, and as they are now.
OLD_ROWS = "first_scan<=:base AND end_scan>:base"
NEW_ROWS = "first_scan>:base AND end_scan IS NULL"


def why_excluded(old, new) -> str:
    """Empty when a share can be compared between two scans, else the reason."""
    if new["status"] != "ok":
        return new["status"]
    if old is None:
        return "new_share"
    if old["status"] != "ok" or old["signature"] != new["signature"]:
        return "access_changed"
    return ""


def parents(path: str, top: str):
    """path, its parent, ... up to and including the share."""
    while True:
        yield path
        if path == top:
            return
        path = os.path.dirname(path)


def share_finder(shares):
    """A function path -> the share it lies in, or None. All shares are equally deep."""
    parts = next(iter(shares)).count("/") + 1 if shares else 0

    def share_of(path):
        share = "/".join(path.split("/", parts)[:parts])
        return share if share in shares else None
    return share_of


def folder_changes(db, base: int, shares, depth: int) -> dict:
    """{share: {folder: [disk change, file-count change, size now or None, is new]}}

    If very many folders changed, the deepest level is dropped: the totals of the
    level above include it, so the sums stay exact and only detail is lost.
    """
    trees = {share: {} for share in shares}
    share_of = share_finder(trees)
    count = 0

    def level(path, share):
        return path.count("/") - share.count("/")

    for sign, where in ((-1, OLD_ROWS), (1, NEW_ROWS)):
        for path, disk, files in db.execute(
                f"SELECT path,disk,files FROM folder_sizes WHERE {where}", {"base": base}):
            share = share_of(path)
            if share is None or level(path, share) > depth:
                continue
            tree = trees[share]
            count += path not in tree
            item = tree.setdefault(path, [0, 0, None, sign > 0])
            item[0] += sign * disk
            item[1] += sign * files
            if sign > 0:
                item[2] = disk
            while count > MAX_FOLDERS and depth > 0:
                depth -= 1
                for name, tree in trees.items():
                    trees[name] = {p: i for p, i in tree.items() if level(p, name) <= depth}
                count = sum(map(len, trees.values()))
    for share, tree in trees.items():       # unchanged folders above a changed one
        for path in list(tree):
            for parent in parents(path, share):
                tree.setdefault(parent, [0, 0, None, False])
    return trees


def explain(tree: dict, share: str) -> list:
    """Split a share's change into non-overlapping folders.

    Follow the subfolders where most of the movement happened; whatever is left
    becomes a "rest" row, so the rows always add up to the change of the share.
    """
    children = {}
    for path in tree:
        if path != share:
            children.setdefault(os.path.dirname(path), []).append(path)
    activity = {}
    for path in sorted(tree, key=lambda p: -p.count("/")):
        kids = children.get(path, [])
        own = tree[path][0] - sum(tree[k][0] for k in kids)
        activity[path] = abs(own) + sum(activity[k] for k in kids)

    rows = []

    def visit(path):
        change, files, now, is_new = tree[path]
        big = [k for k in children.get(path, []) if activity[k] >= 0.2 * activity[path] > 0]
        if big and sum(activity[k] for k in big) >= 0.8 * activity[path]:
            for kid in big:
                visit(kid)
            change -= sum(tree[k][0] for k in big)
            files -= sum(tree[k][1] for k in big)
            if change:
                rows.append({"path": path, "change": change, "files": files, "now": now,
                             "new": False, "rest": True})
        elif change:
            rows.append({"path": path, "change": change, "files": files, "now": now,
                         "new": is_new, "rest": False})

    if share in tree:
        visit(share)
    return rows


def file_events(db, base: int, base_started: float, threshold: int):
    """Yields what happened to large files: new, arrived, grew, shrank, removed, moved.

    Rows are read one at a time and only row numbers are remembered, because after a
    big rename there can be hundreds of thousands of them.
    """
    def rows(where):
        return db.execute(f"SELECT rowid,* FROM large_files WHERE {where}", {"base": base})

    def event(kind, path, change, row, **more):
        return {"kind": kind, "path": path, "change": change,
                "size": row["disk"], "mtime": row["mtime"], **more}

    # A rename keeps inode, size and modified time. The inode alone is not enough:
    # on Btrfs every subvolume has its own inode numbers.
    def identity(row):
        return hash((row["volume"], row["ino"], row["size"], row["mtime"]))

    stayed, gone = set(), {}
    for old in rows(OLD_ROWS):
        new = db.execute("SELECT rowid,* FROM large_files WHERE path=? AND end_scan IS NULL",
                         (old["path"],)).fetchone()
        if new is None:
            gone[identity(old)] = old["rowid"]
            continue
        stayed.add(new["rowid"])
        change = new["disk"] - old["disk"]
        if change and max(old["disk"], new["disk"]) >= threshold:
            yield event("grew" if change > 0 else "shrank", new["path"], change, new)

    moved = set()
    for new in rows(NEW_ROWS):
        if new["rowid"] in stayed:
            continue
        source = gone.pop(identity(new), None)
        if source is not None:
            moved.add(source)
        if new["disk"] < threshold:
            continue
        if source is None:
            # The content is as old as the earlier scan, so it was big then: it came from
            # elsewhere. Otherwise it is new, or it was too small to be remembered.
            kind = "new" if new["mtime"] >= base_started else "arrived"
            yield event(kind, new["path"], new["disk"], new)
        else:
            old = db.execute("SELECT * FROM large_files WHERE rowid=?", (source,)).fetchone()
            yield event("moved", new["path"], new["disk"], new, source=old["path"])
            yield event("moved_out", old["path"], -old["disk"], old, target=new["path"])

    for old in rows(OLD_ROWS):
        if old["disk"] >= threshold and old["rowid"] not in moved and not db.execute(
                "SELECT 1 FROM large_files WHERE path=? AND end_scan IS NULL",
                (old["path"],)).fetchone():
            yield event("removed", old["path"], -old["disk"], old)


def attach_events(rows: list, events, shares) -> None:
    """Give every event to the deepest listed folder that contains it. All are counted,
    but only the largest are kept."""
    share_of = share_finder(shares)
    owner = {row["path"]: row for row in rows}
    for row in rows:
        row["events"], row["causes"], row["small"] = [], {}, row["change"]
    for event in events:
        share = share_of(event["path"])
        if share is None:
            continue
        for folder in parents(os.path.dirname(event["path"]), share):
            if folder in owner:
                row = owner[folder]
                cause = row["causes"].setdefault(event["kind"], {"count": 0, "change": 0})
                cause["count"] += 1
                cause["change"] += event["change"]
                row["small"] -= event["change"]
                row["events"].append(event)
                if len(row["events"]) > 4 * MAX_EVENTS:
                    keep_largest(row)
                break
    for row in rows:
        keep_largest(row)


def keep_largest(row: dict) -> None:
    row["events"] = sorted(row["events"], key=lambda e: -abs(e["change"]))[:MAX_EVENTS]


def compare(store, days: int, large_bytes: int) -> dict:
    last = store.last_scan()
    if last is None:
        return {"status": "no_scan", "days": days}
    base = store.scan_before(last["started"] - days * DAY + SLACK, last["id"])
    if base is None:
        first = store.rows("SELECT MIN(started) AS t FROM scans WHERE status='done'")[0]["t"]
        return {"status": "insufficient", "days": days, "first_scan": first,
                "ready_after": first + days * DAY}

    now, then = store.shares_of(last["id"]), store.shares_of(base["id"])
    excluded, shares = [], {}
    for path, share in now.items():
        reason = why_excluded(then.get(path), share)
        if reason:
            excluded.append({"path": path, "reason": reason})
        else:
            shares[path] = share

    # Never compare finer detail than both scans recorded.
    threshold = max(large_bytes, last["floor"], base["floor"])
    rows, totals = [], {}
    with store.db() as db:
        db.execute("BEGIN")         # one consistent view, even if a scan finishes meanwhile
        trees = folder_changes(db, base["id"], shares, min(last["depth"], base["depth"]))
        for share in shares:
            part = explain(trees.pop(share), share)
            for row in part:
                row["share"] = share
                row["partial"] = shares[share]["problems"] > 0
            rows += part
            totals[share] = sum(row["change"] for row in part)
        attach_events(rows, file_events(db, base["id"], base["started"], threshold), shares)

    before, after = store.samples_of(base["id"]), store.samples_of(last["id"])
    volumes = []
    for volume in sorted(before.keys() & after.keys()):
        change = after[volume]["used"] - before[volume]["used"]
        known = sum(v for s, v in totals.items() if os.path.dirname(s) == volume)
        volumes.append({"volume": volume, "change": change, "folders": known,
                        "unexplained": change - known,
                        "capacity_changed": before[volume]["total"] != after[volume]["total"]})

    rows.sort(key=lambda r: -r["change"])
    grew = [r for r in rows if r["change"] > 0]
    shrank = [r for r in reversed(rows) if r["change"] < 0]
    return {"status": "ok", "days": days, "from": base["started"], "to": last["started"],
            "actual_days": round((last["started"] - base["started"]) / DAY, 1),
            "threshold": threshold, "grew": grew[:MAX_ROWS], "shrank": shrank[:MAX_ROWS],
            "volumes": volumes, "shares": totals, "excluded": excluded}
