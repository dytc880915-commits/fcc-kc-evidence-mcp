# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

"""A single writer prepares immutable, versioned databases for read-only clients."""
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile

from extension_server.snapshot import Snapshot, sha256_file
from .normalize import normalize

SCHEMA = """
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
INSERT INTO metadata VALUES('builder','evidence-v1');
CREATE TABLE payloads(
 source TEXT NOT NULL, cert TEXT NOT NULL, app TEXT NOT NULL, stamp TEXT NOT NULL,
 body TEXT NOT NULL, PRIMARY KEY(source,cert,app)) WITHOUT ROWID;
CREATE INDEX latest ON payloads(source,cert,stamp DESC,app);
CREATE TABLE certifications(
 id INTEGER PRIMARY KEY, source TEXT NOT NULL, cert_id TEXT NOT NULL COLLATE NOCASE,
 cert_date TEXT NOT NULL, manufacturer_name TEXT, model_name TEXT, product TEXT,
 status TEXT, lab TEXT, country TEXT, equipment_class TEXT, UNIQUE(source,cert_id));
CREATE INDEX ix_cert_date ON certifications(source,cert_date,id);
CREATE INDEX ix_cert_source_manufacturer_date
 ON certifications(source,manufacturer_name,cert_date,id);
CREATE TABLE certification_events(
 event_id INTEGER PRIMARY KEY,source TEXT NOT NULL,certification_id TEXT NOT NULL COLLATE NOCASE,
 application_id TEXT NOT NULL,event_date TEXT NOT NULL,source_url TEXT NOT NULL,
 UNIQUE(source,certification_id,application_id));
CREATE INDEX events ON certification_events(source,certification_id,event_date DESC,application_id);
"""


def apply_batches(db, batches):
    db.executescript("""
    CREATE TEMP TABLE seen(source,cert,app,body,PRIMARY KEY(source,cert,app)) WITHOUT ROWID;
    CREATE TEMP TABLE touched(source,cert,PRIMARY KEY(source,cert)) WITHOUT ROWID;
    """)
    stats = {}
    for source, records in batches:
        count = stats.setdefault(source, {"new": 0, "corrected": 0, "unchanged": 0, "duplicates": 0})
        n = 0
        for n, record in enumerate(records, 1):
            cert, app, stamp, body = normalize(source, record)
            key = (source, cert, app)
            where = " WHERE source=? AND cert=? AND app=?"
            seen = db.execute("SELECT body FROM seen" + where, key).fetchone()
            if seen:
                if seen[0] != body:
                    raise ValueError("conflicting_records_in_batch")
                count["duplicates"] += 1
                continue
            db.execute("INSERT INTO seen VALUES(?,?,?,?)", (*key, body))
            old = db.execute("SELECT body FROM payloads" + where, key).fetchone()
            if old:
                existing = json.loads(old[0])
                current = existing | json.loads(body)
                if existing == current:
                    count["unchanged"] += 1
                    continue
                body = json.dumps(current, ensure_ascii=False, separators=(",", ":"))
            count["new" if not old else "corrected"] += 1
            db.execute("""INSERT INTO payloads VALUES(?,?,?,?,?)
                ON CONFLICT(source,cert,app) DO UPDATE SET stamp=excluded.stamp,body=excluded.body""",
                       (*key, stamp, body))
            db.execute("INSERT OR IGNORE INTO touched VALUES(?,?)", (source, cert))
            if source == "FCC":
                db.execute("""INSERT INTO certification_events
                    (source,certification_id,application_id,event_date,source_url) VALUES(?,?,?,?,?)
                    ON CONFLICT(source,certification_id,application_id) DO UPDATE SET
                    event_date=excluded.event_date,source_url=excluded.source_url""",
                           (*key, stamp, json.loads(body)["FCC ID URL"]))
        if not n:
            raise ValueError("empty_input")
    if not stats:
        raise ValueError("no_inputs")
    for source, cert in db.execute("SELECT source,cert FROM touched"):
        stamp, body = db.execute("""SELECT stamp,body FROM payloads WHERE source=? AND cert=?
            ORDER BY stamp DESC,app LIMIT 1""", (source, cert)).fetchone()
        get = json.loads(body).get
        if source == "FCC":
            columns = (get("제조사 이름"), None, get("Application"), get("인증 형식"),
                       get("시험기관 이름"), get("제조사 국가"), get("Equipment Class"))
        else:
            columns = (get("제조자"), get("모델명"), get("기자재명칭"),
                       get("인증/등록 상태"), None, get("제조국가"), None)
        db.execute("""INSERT INTO certifications
            (source,cert_id,cert_date,manufacturer_name,model_name,product,status,lab,country,equipment_class)
            VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(source,cert_id) DO UPDATE SET
            cert_date=excluded.cert_date,manufacturer_name=excluded.manufacturer_name,
            model_name=excluded.model_name,product=excluded.product,status=excluded.status,
            lab=excluded.lab,country=excluded.country,equipment_class=excluded.equipment_class""",
                   (source, cert, stamp, *columns))
    return stats


def current(root):
    path = root / "snapshot.json"
    if path.is_symlink() or path.stat().st_size > 1024:
        raise ValueError("invalid_pointer")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data.get("sha256"), str):
        raise ValueError("missing_digest")
    return Snapshot.load(root, data["version"], expected_sha256=data["sha256"],
                         known_non_final_dates=data.get("knownNonFinalDates"))


@contextmanager
def writer(root):
    root.mkdir(parents=True, exist_ok=True)
    lock = root / ".building"
    handle = lock.open("x")
    try:
        yield
    finally:
        handle.close()
        lock.unlink()


def build(root: Path, version: str, batches, *, base=None, partial=None):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", version):
        raise ValueError("invalid_version")
    root = root.resolve()
    with writer(root), tempfile.TemporaryDirectory(dir=root) as temp:
        target = root / version
        if target.exists() or target.is_symlink():
            raise ValueError("version_exists")
        pointer = root / "snapshot.json"
        previous = current(root) if pointer.exists() or pointer.is_symlink() else None
        if base != (previous.version if previous else None):
            raise ValueError("wrong_or_missing_base")
        stage = Path(temp) / version
        stage.mkdir()
        path = stage / "analytics.sqlite"
        if previous:
            shutil.copyfile(previous.path, path)
            if sha256_file(path) != json.loads(pointer.read_text("utf-8"))["sha256"]:
                raise ValueError("base_changed")
            if partial is None:
                partial = {k: list(v) for k, v in previous.known_non_final_dates.items()}
        with closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA cache_size=-8192")
            if previous is None:
                db.executescript(SCHEMA)
            if db.execute("SELECT value FROM metadata WHERE key='builder'").fetchone() != ("evidence-v1",):
                raise ValueError("incompatible_base")
            stats = apply_batches(db, batches)
            db.execute("INSERT OR REPLACE INTO metadata VALUES('dataVersion',?)", (json.dumps(version),))
            db.commit()
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("integrity_failure")
        meta = {"version": version, "sha256": sha256_file(path), "knownNonFinalDates": partial or {}}
        check = Snapshot.load(temp, version, expected_sha256=meta["sha256"],
                              known_non_final_dates=meta["knownNonFinalDates"])
        encoded = json.dumps(meta, separators=(",", ":"))
        if len(encoded) > 1024:
            raise ValueError("pointer_too_large")
        pending = Path(temp) / "pointer.json"
        with pending.open("x", encoding="utf-8") as out:
            out.write(encoded)
            out.flush()
            os.fsync(out.fileno())
        (stage / "snapshot.json").write_text(encoded, encoding="utf-8")
        stage.rename(target)
        os.replace(pending, pointer)
        return {"version": version, "inputs": stats, "current": check.metadata}
