import os
import tracemalloc
import unittest
from types import SimpleNamespace

from helpers import DAY, MB, ROOT, START, NasCase
import growth


class GrowthTest(NasCase):
    def compare(self, days=1, large=MB):
        return growth.compare(self.store, days, large)

    def rows(self, result):
        """{path below Volume1: row}, growing and shrinking folders together."""
        base = str(self.nas / "Volume1") + "/"
        return {r["path"][len(base):] + (" (rest)" if r["rest"] else ""): r
                for r in result["grew"] + result["shrank"]}

    def test_no_history(self):
        self.open_store()
        self.assertEqual(self.compare()["status"], "no_scan")
        self.scan(day=0)
        result = self.compare(7)
        self.assertEqual(result["status"], "insufficient")
        self.assertEqual(result["ready_after"], START + 7 * DAY)
        self.scan(day=6)
        self.assertEqual(self.compare(7)["status"], "insufficient")

    def test_windows_use_the_nearest_earlier_scan(self):
        self.open_store()
        for day in (0, 1, 2, 9, 10):
            self.scan(day=day)
        self.assertEqual(self.compare(1)["from"], START + 9 * DAY)
        week = self.compare(7)                              # day 3 has no scan, day 2 has
        self.assertEqual((week["from"], week["actual_days"]), (START + 2 * DAY, 8))
        self.assertEqual(self.compare(30)["status"], "insufficient")

    def test_a_scan_that_started_a_little_late_still_counts_as_yesterday(self):
        self.open_store()
        self.scan(day=0)
        self.scan(day=1.001)
        self.scan(day=2)
        self.assertEqual(self.compare(1)["actual_days"], 1.0)

    def test_new_grown_removed_and_copied_files(self):
        self.write(self.photos / "a/grows.db", 2)
        self.write(self.photos / "b/leaves.mov", 3)
        self.open_store()
        self.scan(day=0)
        self.now += DAY
        self.write(self.photos / "a/grows.db", 5)
        self.write(self.photos / "a/fresh.mov", 2)
        self.write(self.docs / "restored.zip", 4, mtime=START - 500 * DAY)
        (self.photos / "b/leaves.mov").unlink()
        self.scan()
        rows = self.rows(self.compare())
        self.assertEqual({e["kind"]: e["change"] for e in rows["photos/a"]["events"]},
                         {"grew": 3 * MB, "new": 2 * MB})
        self.assertEqual(rows["photos/a"]["change"], 5 * MB)
        self.assertEqual(rows["photos/a"]["small"], 0)
        self.assertEqual(rows["docs"]["events"][0]["kind"], "arrived")
        self.assertEqual(rows["photos/b"]["change"], -3 * MB)
        self.assertEqual(rows["photos/b"]["events"][0]["kind"], "removed")

    def test_renamed_file_is_a_move_not_growth(self):
        self.write(self.photos / "in/film.mov", 3)
        self.open_store()
        self.scan(day=0)
        (self.docs / "keep").mkdir()
        (self.photos / "in/film.mov").rename(self.docs / "keep/film.mov")
        self.scan(day=1)
        result = self.compare()
        rows = self.rows(result)
        event = rows["docs"]["events"][0] if "docs" in rows else rows["docs/keep"]["events"][0]
        self.assertEqual((event["kind"], event["source"]),
                         ("moved", str(self.photos / "in/film.mov")))
        self.assertEqual(rows["photos/in"]["events"][0]["kind"], "moved_out")
        self.assertEqual(sum(result["shares"].values()), 0)

    def test_many_small_files_are_reported_as_a_remainder(self):
        self.write(self.photos / "a/one.jpg", 0.1)
        self.open_store()
        self.scan(day=0)
        for number in range(20):
            self.write(self.photos / f"a/{number}.jpg", 0.1)
        self.scan(day=1)
        row = self.rows(self.compare())["photos/a"]
        self.assertEqual((row["events"], row["files"]), ([], 20))
        self.assertEqual(row["small"], row["change"])

    def test_rows_never_overlap_and_add_up_to_the_share(self):
        for name in ("a/x", "a/y", "b", "c"):
            self.write(self.photos / name / "f.bin", 1)
        self.open_store()
        self.scan(day=0)
        self.write(self.photos / "a/x/g.bin", 6)
        self.write(self.photos / "a/y/g.bin", 5)
        self.write(self.photos / "c/g.bin", 1)
        (self.photos / "b/f.bin").unlink()
        before = self.folders()["photos"]["disk"]
        self.scan(day=1)
        result = self.compare()
        rows = self.rows(result)
        self.assertEqual(list(rows)[:2], ["photos/a/x", "photos/a/y"])
        total = self.folders()["photos"]["disk"] - before
        self.assertEqual(sum(r["change"] for r in rows.values()), total)
        self.assertEqual(result["shares"][str(self.photos)], total)

    def test_movement_inside_a_share_is_visible_although_the_share_did_not_change(self):
        self.write(self.photos / "a/f.bin", 4)
        self.write(self.photos / "b/f.bin", 1)
        self.open_store()
        self.scan(day=0)
        (self.photos / "a/f.bin").rename(self.photos / "b/g.bin")
        self.scan(day=1)
        rows = self.rows(self.compare())
        self.assertEqual((rows["photos/a"]["change"], rows["photos/b"]["change"]), (-4 * MB, 4 * MB))

    def test_a_newly_ticked_share_is_not_growth(self):
        self.write(self.docs / "big.zip", 5)
        self.open_store(self.photos)
        self.scan(day=0)
        self.store.save_settings({"shares": [str(self.photos), str(self.docs)]})
        self.scan(day=1)
        result = self.compare()
        self.assertEqual(result["grew"], [])
        self.assertEqual(result["excluded"], [{"path": str(self.docs), "reason": "new_share"}])

    @unittest.skipIf(os.geteuid() == 0, "root can read everything")
    def test_changed_access_is_not_growth_but_steady_partial_access_is_compared(self):
        self.write(self.photos / "secret/x.jpg", 3)
        (self.photos / "secret").chmod(0)
        self.open_store(self.photos)
        self.scan(day=0)
        self.write(self.photos / "y.jpg", 2)
        self.scan(day=1)
        steady = self.compare()
        self.assertEqual(steady["excluded"], [])
        self.assertTrue(steady["grew"][0]["partial"])
        (self.photos / "secret").chmod(0o700)
        self.scan(day=2)
        opened = self.compare()
        self.assertEqual(opened["grew"], [])
        self.assertEqual(opened["excluded"][0]["reason"], "access_changed")

    def test_ticking_a_share_with_hard_links_changes_nothing_in_another_share(self):
        os.link(self.write(self.photos / "x.bin", 8), self.docs / "x.bin")
        self.open_store(self.photos)
        self.scan(day=0)
        for day, shares in ((1, (self.photos, self.docs)), (2, (self.photos,))):
            self.store.save_settings({"shares": [str(s) for s in shares]})
            self.scan(day=day)
            result = self.compare()
            self.assertEqual(result["grew"] + result["shrank"], [])
            self.assertEqual(result["shares"], {str(self.photos): 0})

    def test_files_crossing_the_size_floor(self):
        self.write(self.photos / "log.db", 0.5)
        self.write(self.photos / "vm.img", 8)
        self.open_store(self.photos, large_mb=4)
        self.scan(day=0)
        self.now += DAY
        self.write(self.photos / "log.db", 9)
        self.write(self.photos / "vm.img", 0.5)
        self.scan()
        row = self.compare(large=4 * MB)["grew"][0]
        # Not distinguishable from new and removed files; the page and README say so.
        self.assertEqual({e["kind"] for e in row["events"]}, {"new", "removed"})
        page = (ROOT / "webui/app.js").read_text("utf-8")
        self.assertIn('kind_new: "New, or small before"', page)
        self.assertIn('kind_removed: "Removed, or small now"', page)

    def test_a_huge_rename_is_compared_in_little_memory(self):
        self.open_store(self.photos)
        share, count = str(self.photos), 30000
        for day, name in enumerate(("old", "new")):
            scan = self.store.begin_scan(START + day * DAY, 1)
            for number in range(count):
                folder = f"{share}/{name}/a long folder name for one trip {number:06}"
                scan.folder(folder, 2, [MB, MB, 1])
                scan.file(folder + "/IMG_0001.JPG", str(self.photos.parent), SimpleNamespace(
                    st_blocks=2048, st_ino=number + day * count, st_size=MB, st_mtime=START - DAY))
            scan.folder(f"{share}/{name}", 1, [count * MB, count * MB, count])
            scan.folder(share, 0, [count * MB, count * MB, count])
            scan.add_share(share, "ok", 0, 0)
            scan.commit(START + day * DAY)
        self.addCleanup(setattr, growth, "MAX_FOLDERS", growth.MAX_FOLDERS)
        growth.MAX_FOLDERS = 10000
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        result = self.compare()
        self.assertLess(tracemalloc.get_traced_memory()[1], 20 * MB)
        rows = self.rows(result)
        self.assertEqual({name: row["change"] for name, row in rows.items()},
                         {"photos/new": count * MB, "photos/old": -count * MB})
        self.assertEqual(rows["photos/new"]["causes"], {"arrived": {"count": count, "change": count * MB}})
        self.assertEqual(rows["photos/old"]["small"], 0)
        self.assertEqual(len(rows["photos/new"]["events"]), growth.MAX_EVENTS)

    def test_unexplained_growth_is_volume_minus_folders(self):
        self.write(self.photos / "a.bin", 1)
        self.open_store()
        self.scan(day=0)
        self.write(self.photos / "b.bin", 2)
        self.used = 10 * MB
        self.scan(day=1)
        volume = self.compare()["volumes"][0]
        self.assertEqual((volume["change"], volume["folders"], volume["unexplained"]),
                         (10 * MB, 2 * MB, 8 * MB))

    def test_similar_folder_names_are_kept_apart(self):
        other = self.nas / "Volume1/photos-old"
        other.mkdir()
        self.open_store(self.photos, other)
        self.scan(day=0)
        self.write(other / "x.bin", 2)
        self.scan(day=1)
        self.assertEqual(self.compare()["shares"], {str(self.photos): 0, str(other): 2 * MB})


class HistoryTest(NasCase):
    def test_unchanged_folders_cost_no_extra_rows(self):
        self.write(self.photos / "a/b.bin", 2)
        self.open_store()
        for day in range(5):
            self.scan(day=day)
        count = self.store.rows("SELECT COUNT(*) AS n FROM folder_sizes")[0]["n"]
        self.assertEqual(count, 3)      # photos, photos/a, docs
        self.assertEqual(self.store.rows("SELECT COUNT(*) AS n FROM large_files")[0]["n"], 1)

    def test_old_scans_are_pruned_but_volume_samples_stay(self):
        self.write(self.photos / "a.bin", 1)
        self.open_store()
        self.scan(day=0)
        self.write(self.photos / "a.bin", 2)
        self.scan(day=1)
        self.scan(day=300)          # may be a wrongly set clock: nothing is deleted yet
        self.assertEqual(len(self.store.rows("SELECT id FROM scans")), 3)
        self.scan(day=301)
        self.assertEqual(self.store.rows("SELECT id FROM scans"), [{"id": 3}, {"id": 4}])
        self.assertEqual(len(self.store.samples(str(self.nas / "Volume1"), self.now)), 4)
        sizes = self.store.rows("SELECT size FROM folder_sizes WHERE path=?", str(self.photos))
        self.assertEqual(sizes, [{"size": 2 * MB}])

    def test_size_limit_drops_the_oldest_scans_first(self):
        self.open_store()
        for day in range(12):
            for number in range(150):       # enough rows to outweigh the fixed size of a database
                self.write(self.photos / f"{number}/f.bin", 0.005 * (1 + (day + number) % 3))
            self.scan(day=day)
        with self.store.db() as db:
            size = self.store.used_bytes(db)
        self.store.prune(self.now, limit=size * 2 // 3)
        with self.store.db() as db:
            self.assertLessEqual(self.store.used_bytes(db), size * 2 // 3)
        ids = [r["id"] for r in self.store.rows("SELECT id FROM scans ORDER BY id")]
        self.assertEqual(ids, list(range(ids[0], 13)))
        self.assertGreater(ids[0], 1)
        self.assertEqual(self.compare_status(), "ok")

    def compare_status(self):
        return growth.compare(self.store, 1, MB)["status"]

    def test_history_survives_a_restart_and_a_crashed_scan_is_marked(self):
        self.write(self.photos / "a.bin", 1)
        store = self.open_store()
        self.scan(day=0)
        store.begin_scan(self.now + DAY, 1).db.close()      # killed in the middle
        self.store = type(store)(str(self.data))
        self.assertEqual([r["status"] for r in self.store.rows("SELECT status FROM scans")],
                         ["done", "interrupted"])
        self.assertEqual(self.folders()["photos"]["size"], MB)


if __name__ == "__main__":
    unittest.main()
