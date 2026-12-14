# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

import contextlib
import base64
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from importlib import util
from unittest.mock import patch


@contextlib.contextmanager
def fixture(root, version="fixture-a"):
    base = root / version
    base.mkdir()
    path = base / "analytics.sqlite"
    with contextlib.closing(sqlite3.connect(path)) as db:
        db.executescript("""
          CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);
          CREATE TABLE certifications(id INTEGER PRIMARY KEY,source TEXT,cert_id TEXT,cert_date TEXT,
              manufacturer_name TEXT, model_name TEXT, product TEXT, status TEXT,evidence_json TEXT);
          CREATE TABLE certification_events(event_id TEXT PRIMARY KEY,source TEXT,certification_id TEXT,
              application_id TEXT,event_date TEXT,source_url TEXT);
        """)
        db.executemany("INSERT INTO metadata VALUES(?,?)", [(k, json.dumps(v)) for k,v in {
            "dataVersion":version, "fccDateMin":"2026-01-01","fccDateMax":"2026-07-21",
            "kcDateMin":"2026-01-01","kcDateMax":"2026-07-21","fccUniqueRows":987,"kcRows":654,
        }.items()])
        db.executemany("INSERT INTO certifications VALUES(?,?,?,?,?,?,?,?,?)", [
            (1,"FCC","2TEST-A","2026-11-20","예시기술","M1","Phone","Granted",'{}'),
            (2,"FCC","2TEST-B","2026-11-23","예시전자","M2","RF","Granted",'{}'),
            (3,"KC","R-R-TEST-1","2026-11-20","예시전자","M3","Radio","Active",'{}'),
            (4,"KC","R-R-TEST-2","2026-11-24","예시전자","M4","Radio","Active",'{}'),
        ])
        db.executemany("INSERT INTO certification_events VALUES(?,?,?,?,?,?)", [
            ("a","FCC","2TEST-A","App+/==","2026-11-20","https://apps.fcc.gov/tcb/GetTcb731Report.do?applicationId=App%2B%2F%3D%3D&fcc_id=2TEST-A"),
            ("b","FCC","2TEST-A","app2","2026-11-20","https://apps.fcc.gov/tcb/GetTcb731Report.do?applicationId=app2"),
            ("c","FCC","2TEST-A","application-form-legacy","2026-11-19",None),
            ("d","FCC","2TEST-A","invalid","2026-11-19","https://apps.fcc.gov/tcb/GetTcb731Report.do?applicationId=another"),
        ])
        db.commit()
    yield base


class ExtensionData(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.base = self.enterContext(fixture(self.root))

    def components(self):
        self.assertIsNotNone(util.find_spec("extension_server"),"independent reader not implemented yet")
        from extension_server.snapshot import Snapshot
        from extension_server.query import Reader
        return Snapshot, Reader

    def reader(self):
        Snapshot, Reader = self.components()
        return Reader(Snapshot.load(self.root,self.base.name))

    def test_information_uses_actual_snapshot_and_disclaims_completeness(self):
        d=self.reader().get_dataset_info()
        self.assertEqual(d["sourceDataVersion"],"fixture-a")
        self.assertEqual(d["sources"]["FCC"]["latestStoredDate"],"2026-11-23")
        self.assertEqual(d["sources"]["KC"]["latestStoredDate"],"2026-11-24")
        self.assertEqual(d["sources"]["FCC"]["storedRecordCount"],2)
        self.assertEqual(d["sources"]["KC"]["storedRecordCount"],2)
        self.assertFalse(d["sources"]["KC"]["sourceCoverageComplete"])

    def test_fcc_current_key_and_multiple_linked_forms_are_separate(self):
        r=self.reader().lookup_certification("FCC","2test-a")
        self.assertEqual(r["recordCount"],1)
        self.assertEqual([x["applicationId"] for x in r["linkedFccApplications"]],["App+/==","app2"])
        self.assertEqual(r["linkedFccApplications"][0]["storedEventDate"],"2026-11-20")
        self.assertNotIn("finalActionDate", r["linkedFccApplications"][0])
        self.assertFalse(r["sourceCoverageComplete"])
        self.assertIsNone(r["verifiedGrantCount"])

    def test_kc_lookup_preserves_data_grain_and_known_empty_result(self):
        q=self.reader()
        r=q.lookup_certification("KC","r-r-test-2")
        self.assertEqual(r["records"][0]["certificationDate"],"2026-11-24")
        self.assertEqual(r["recordGrain"],"stored_kc_registration_record")
        self.assertEqual(q.lookup_certification("KC","NO-SUCH-ID")["recordCount"],0)
        self.assertFalse(q.lookup_certification("KC","NO-SUCH-ID")["sourceCoverageComplete"])

    def test_filters_inclusive_and_pages_exact_query_only(self):
        q=self.reader()
        r=q.query_records("KC","2026-11-20","2026-11-24",manufacturer="예시전자",limit=1)
        self.assertEqual(r["recordCount"],2)
        self.assertEqual(r["records"][0]["certificationId"],"R-R-TEST-2")
        r2=q.query_records("KC","2026-11-20","2026-11-24",manufacturer="예시전자",limit=1,cursor=r["nextCursor"])
        self.assertEqual([x["certificationId"] for x in r2["records"]],["R-R-TEST-1"])
        self.assertFalse(r2["hasMore"])
        with self.assertRaises(ValueError):
            q.query_records("KC","2026-11-20","2026-11-24",cursor=r["nextCursor"])
        new=self.enterContext(fixture(self.root,"fixture-b"))
        Snapshot,Reader=self.components()
        with self.assertRaises(ValueError):
            Reader(Snapshot.load(self.root,new.name)).query_records("KC","2026-11-20","2026-11-24",manufacturer="예시전자",cursor=r["nextCursor"])

    def test_rejects_bad_ranges_source_and_oversized_queries(self):
        q=self.reader()
        for params in (("KC","2026-11-31","2026-12-01"),("KC","2026-11-24","2026-11-23"),
                       ("KC","2020-01-01","2026-11-20"),("ANY","2026-11-20","2026-11-24")):
            with self.subTest(params=params), self.assertRaises(ValueError):
                q.query_records(*params)
        with self.assertRaises(ValueError):
            q.query_records("FCC","2026-11-20","2026-11-24",limit=100)

    def test_database_never_writable_or_opened_outside_db_root(self):
        Snapshot,_=self.components()
        snap=Snapshot.load(self.root,self.base.name)
        with snap.connect() as db, self.assertRaises(sqlite3.OperationalError):
            db.execute("DELETE FROM certifications")
        for version in ("../fixture-a","missing",".."):
            with self.assertRaises((OSError,ValueError)):
                Snapshot.load(self.root,version)
        (self.base/"analytics.sqlite-wal").write_bytes(b"")
        with self.assertRaises(ValueError):
            Snapshot.load(self.root,self.base.name)

    def test_wrong_snapshot_seal_fails_before_queries(self):
        Snapshot,_=self.components()
        with self.assertRaises(ValueError):
            Snapshot.load(self.root,self.base.name,expected_sha256="a"*64)

    def test_replacement_between_check_and_open_cannot_serve_wrong_version(self):
        Snapshot,Reader=self.components()
        snap=Snapshot.load(self.root,self.base.name)
        newer=self.enterContext(fixture(self.root,"fixture-b"))
        real_connect=sqlite3.connect
        def replace_then_connect(*a,**kw):
            (newer/"analytics.sqlite").replace(snap.path)
            return real_connect(*a,**kw)
        with patch("extension_server.snapshot.sqlite3.connect",side_effect=replace_then_connect):
            with self.assertRaisesRegex(ValueError,"snapshot_changed"):
                Reader(snap).lookup_certification("FCC","2TEST-A")

    def test_cursor_does_not_encode_raw_filter(self):
        q=self.reader()
        manufacturer="example@example.invalid"
        with contextlib.closing(sqlite3.connect(self.base/"analytics.sqlite")) as db:
            db.execute("UPDATE certifications SET manufacturer_name=? WHERE source='KC'",(manufacturer,))
            db.commit()
        q=self.reader()
        result=q.query_records("KC","2026-11-20","2026-11-24",manufacturer=manufacturer,limit=1)
        token=result["nextCursor"]
        self.assertEqual(result["exactFilters"]["manufacturer"],"[redacted]")
        self.assertNotIn(manufacturer.encode(),base64.urlsafe_b64decode(token+"="*(-len(token)%4)))

    def test_known_non_final_date_is_distinct_from_unknown_coverage(self):
        Snapshot,Reader=self.components()
        q=Reader(Snapshot.load(self.root,self.base.name,known_non_final_dates={"KC":["2026-11-24"]}))
        self.assertEqual(q.get_dataset_info()["sources"]["KC"]["knownNonFinalDates"],["2026-11-24"])
        same=q.query_records("KC","2026-11-24","2026-11-24")
        older=q.query_records("KC","2026-11-20","2026-11-20")
        self.assertEqual(same["knownNonFinalDates"],["2026-11-24"])
        self.assertEqual(older["knownNonFinalDates"],[])
        self.assertFalse(older["sourceCoverageComplete"])


if __name__ == "__main__":
    unittest.main()
