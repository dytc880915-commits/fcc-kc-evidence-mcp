# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

"""Local inputs, lossless corrections, and failed promotions."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from cert_pipeline.fields import FCC, KC
from cert_pipeline.normalize import read_file
from cert_pipeline.store import build, current
from cert_pipeline.summary import summarize
from extension_server.query import Reader
from extension_server.snapshot import sha256_file

EX = Path(__file__).resolve().parents[1] / "examples"


def rows(name):
    return list(read_file("KC" if name == "kc" else "FCC", EX / (name + ".csv")))


class Pipeline(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.pointer = self.root / "snapshot.json"
        self.fcc, self.kc = rows("fcc"), rows("kc")

    def seed(self):
        build(self.root, "v1", [("FCC", self.fcc), ("KC", self.kc)],
              partial={"KC": ["2026-11-24"]})
        return current(self.root)

    def test_full_fields_and_identity(self):
        self.assertEqual((len(FCC), len(KC)), (36, 9))
        self.assertEqual(tuple(self.fcc[0]), FCC)
        self.assertEqual(tuple(self.kc[0]), KC)
        snap = self.seed()
        self.assertEqual((snap.metadata["fccRows"], snap.metadata["kcRows"]), (1, 2))
        result = Reader(snap).lookup_certification("FCC", "2TEST-A")
        self.assertEqual([r["applicationId"] for r in result["linkedFccApplications"]], ["app2", "App+/=="])
        self.assertIsNone(result["verifiedGrantCount"])
        result = Reader(snap).query_records("KC", "2026-11-01", "2026-11-30", manufacturer="예시전자")
        self.assertEqual(result["recordCount"], 2)

    def test_correction_keeps_other_application_and_previous_copy(self):
        snap = self.seed()
        before = sha256_file(snap.path)
        changes = rows("fcc-correction")
        out = build(self.root, "v2", [("FCC", changes * 2), ("KC", self.kc)], base="v1")
        self.assertEqual(out["inputs"]["FCC"], {"new":0, "corrected":1, "duplicates":1, "unchanged":0})
        self.assertEqual(out["inputs"]["KC"]["unchanged"], 2)
        self.assertEqual(sha256_file(snap.path), before)
        for v, lab in [(snap,"West"), (current(self.root),"South")]:
            stats = summarize(v, "FCC", "2026-11-01", "2026-11-30", ["month","lab"])
            self.assertEqual(stats["groups"], [{"month":"2026-11","lab":"Demo Lab "+lab,"count":1}])
            self.assertEqual(v.known_non_final_dates["KC"], ("2026-11-24",))
            self.assertEqual(Reader(v).lookup_certification("FCC","2TEST-A")["linkedFccApplicationCount"],2)

    def test_unavailable_blank_and_contact_exclusion(self):
        a, b = self.fcc
        del a["시험기관 국가"]
        a["제조사 담당자 이름"] = "DO_NOT_STORE"
        self.seed()
        with current(self.root).connect() as db:
            payloads = dict(db.execute("SELECT app,body FROM payloads WHERE source='FCC'"))
        self.assertNotIn("시험기관 국가", json.loads(payloads["App+/=="]))
        self.assertEqual(json.loads(payloads["app2"])["시험기관 국가"], "")
        self.assertNotIn("DO_NOT_STORE",str(payloads))

    def test_older_backfill_and_same_day_tie_are_order_independent(self):
        a, b = self.fcc
        a[FCC[3]] = b[FCC[3]]
        for root, batch in [(self.root / "one", [a,b]), (self.root / "two", [b,a])]:
            build(root, "v1", [("FCC",batch)])
            old = {**a, FCC[3]:"2025-01-01", FCC[1]:a[FCC[1]].replace("App%2B%2F%3D%3D","old")}
            build(root, "v2", [("FCC",[old])], base="v1")
            with current(root).connect() as db:
                self.assertEqual(db.execute("SELECT lab FROM certifications").fetchone()[0],"Demo Lab East")
                self.assertEqual(db.execute("SELECT count(*) FROM certification_events").fetchone()[0],3)

    def test_stale_base_concurrent_writer_and_bad_seal(self):
        snap = self.seed()
        with self.assertRaisesRegex(ValueError, "wrong_or_missing_base"):
            build(self.root, "v2", [("KC",self.kc)], base="old")
        from cert_pipeline.store import writer
        with writer(self.root), self.assertRaises(FileExistsError):
            build(self.root, "v2", [("KC",self.kc)], base="v1")
        with snap.path.open("ab") as stream:
            stream.write(b"synthetic damage")
        with self.assertRaisesRegex(ValueError, "snapshot_seal"):
            build(self.root, "v2", [("KC",self.kc)], base="v1")

    def test_invalid_batches_do_not_activate(self):
        self.seed()
        before = self.pointer.read_bytes()
        a = self.fcc[0]
        for invalid in ([], [a,{**a,FCC[4]:"conflict"}], [{**a,FCC[0]:"WRONG"}],
                        [{**a,FCC[3]:"2026-02-30"}], [{**a,FCC[1]:""}], [{**a,"extra":"x"}]):
            with self.assertRaises(ValueError):
                build(self.root,"bad",[("KC",self.kc),("FCC",invalid)],base="v1")
            self.assertEqual(self.pointer.read_bytes(), before)
            self.assertFalse((self.root / "bad").exists())
        with patch("cert_pipeline.store.os.replace",side_effect=OSError), self.assertRaises(OSError):
            build(self.root,"interrupt",[("KC",self.kc)],base="v1")
        self.assertEqual(current(self.root).version,"v1")
        self.assertFalse((self.root/".building").exists())

    def test_kc_new_correction_and_unknown_group(self):
        self.seed()
        change = {**self.kc[0],KC[2]:"Revision"}
        new = {**self.kc[1],KC[6]:"R-R-TEST-3",KC[7]:""}
        report = build(self.root,"v2",[("KC",[change,new])],base="v1")
        self.assertEqual(report["current"]["kcRows"],3)
        self.assertEqual(report["inputs"]["KC"]["corrected"],1)
        snap = current(self.root)
        self.assertEqual(Reader(snap).lookup_certification("KC","R-R-TEST-1")["records"][0]["model"],"Revision")
        stats = summarize(snap,"KC","20261120","20261124",["manufacturer"])
        self.assertEqual(stats["total"],3)
        self.assertEqual(stats["groups"][-1],{"manufacturer":None,"count":1})
        with self.assertRaises(ValueError):
            summarize(snap,"KC","20261120","20261124",["lab"])

    def test_jsonl_duplicate_keys_rejected(self):
        path = self.root / "records.jsonl"
        path.write_text('{"FCC ID":"a","FCC ID":"b"}',encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"duplicate_column"):
            list(read_file("FCC",path))

    def test_independent_restore_and_reselect_prior_snapshot(self):
        first = self.seed()
        build(self.root, "v2", [("FCC", rows("fcc-correction"))], base="v1")
        original = self.pointer.read_bytes()
        backup = self.root / "restored"
        for version in ("v2", "v1"):
            dest = shutil.copytree(self.root / version, backup / version)
            shutil.copyfile(dest / "snapshot.json", backup / "snapshot.json")
            restored = current(backup)
            self.assertEqual(restored.version, version)
            self.assertEqual(Reader(restored).lookup_certification(
                "FCC", "2TEST-A")["linkedFccApplicationCount"], 2)
            expected = "Demo Lab South" if version == "v2" else "Demo Lab West"
            result = summarize(restored, "FCC", "2026-11-01", "2026-11-30", ["lab"])
            self.assertEqual(result["groups"][0]["lab"], expected)
        self.assertNotEqual(restored.path, first.path)
        self.assertFalse(restored.path.samefile(first.path))
        self.assertEqual(original, self.pointer.read_bytes())

    def test_ambiguous_or_extra_pointer_fields_stop_reader_and_writer(self):
        self.seed()
        pointer = self.pointer.read_text(encoding="utf-8")
        for value in ('"version":"other"', '"extra":0', '"knownNonFinalDates":{}'):
            self.pointer.write_text("{" + value + "," + pointer[1:], encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "invalid_snapshot_pointer"):
                current(self.root)
            with self.assertRaisesRegex(ValueError, "invalid_snapshot_pointer"):
                build(self.root, "v2", [("KC", self.kc)], base="v1")
            self.assertFalse((self.root / "v2").exists())
