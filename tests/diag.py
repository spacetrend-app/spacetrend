import sys, sqlite3; sys.path.insert(0,'tests')
import test_growth as t
class D(t.HistoryTest):
    def runTest(self):
        for folders in (40, 400):
            if folders == 400: self.tearDown(); self.setUp()
            self.open_store()
            for day in range(12):
                for n in range(folders): self.write(self.photos/f"{n}/f.bin", 0.005*(1+(day+n)%3))
                self.scan(day=day)
            def show(label):
                with self.store.db() as db:
                    p=[db.execute(f"PRAGMA {x}").fetchone()[0] for x in ("page_count","freelist_count","auto_vacuum")]
                    print(folders,label,sqlite3.sqlite_version,"used",self.store.used_bytes(db),"pages/free/av",p,"rows",
                      [db.execute(f"SELECT COUNT(*) FROM {x}").fetchone()[0] for x in ("scans","folder_sizes","large_files")])
            show("before")
            with self.store.db() as db: size=self.store.used_bytes(db)
            self.store.prune(self.now, limit=size*2//3); show(f"after limit {size*2//3}")
            self.store.prune(self.now, limit=1); show("only newest")
import unittest; unittest.TextTestRunner().run(D())
