# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

"""Open only a versioned, sealed standalone copy, never the operating database."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import date
import hashlib
import hmac
import json
from pathlib import Path
import re
import sqlite3
import time


def sha256_file(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def stamp(path):
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("unsafe_snapshot_path")
    if any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise ValueError("snapshot_not_standalone")
    st = path.stat()
    if st.st_nlink != 1:
        raise ValueError("unsafe_snapshot_path")
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns


@dataclass(frozen=True)
class Snapshot:
    path: Path
    version: str
    metadata: dict
    file_stamp: tuple
    known_non_final_dates: dict

    @classmethod
    def open_current(cls, root):
        """Both CLI and MCP accept the same sealed manifest, never a bare DB."""
        root = Path(root).absolute()
        pointer = root / "snapshot.json"
        if (pointer.resolve(strict=True) != pointer or not pointer.is_file()
                or pointer.stat().st_nlink != 1):
            raise ValueError("invalid_snapshot_pointer")
        with pointer.open("rb") as stream:
            raw = stream.read(1025)
        if len(raw) > 1024:
            raise ValueError("invalid_snapshot_pointer")

        def unique(pairs):
            doc = dict(pairs)
            if len(pairs) != len(doc):
                raise ValueError("invalid_snapshot_pointer")
            return doc

        config = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
        if (not isinstance(config, dict)
                or not isinstance(config.get("version"), str)
                or set(config) - {"version", "sha256", "knownNonFinalDates"}
                or not isinstance(config.get("sha256"), str)
                or not re.fullmatch("[a-f0-9]{64}", config["sha256"])
                or not isinstance(config.get("knownNonFinalDates", {}), dict)):
            raise ValueError("invalid_snapshot_pointer")
        return cls.load(root, config["version"], expected_sha256=config["sha256"],
                        known_non_final_dates=config.get("knownNonFinalDates"))

    @classmethod
    def load(cls, base, version, *, expected_sha256=None, known_non_final_dates=None):
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}", version):
            raise ValueError("invalid_snapshot_version")
        path = Path(base).absolute() / version / "analytics.sqlite"
        stat = stamp(path)
        if expected_sha256 is not None:
            if not re.fullmatch("[a-f0-9]{64}", expected_sha256) or not hmac.compare_digest(
                sha256_file(path), expected_sha256
            ):
                raise ValueError("snapshot_seal_mismatch")
        not_final=known_non_final_dates if known_non_final_dates is not None else {}
        if not isinstance(not_final,dict) or set(not_final)-{"FCC","KC"}:
            raise ValueError("snapshot_invalid_partial_dates")
        for marks in not_final.values():
            if (not isinstance(marks,list) or len(marks)>30
                    or any(not isinstance(mark,str) or date.fromisoformat(mark).isoformat()!=mark for mark in marks)):
                raise ValueError("snapshot_invalid_partial_dates")
        partial={source:tuple(sorted(set(not_final.get(source,[])))) for source in ("FCC","KC")}
        s = cls(path, version, {}, stat, partial)
        with s.connect() as db:
            row=db.execute("SELECT value FROM metadata WHERE key='dataVersion'").fetchone()
            if not row or json.loads(row[0])!=version:
                raise ValueError("snapshot_metadata_mismatch")
            db.execute("SELECT id,source,cert_id,cert_date,manufacturer_name,model_name,product,status "
                       "FROM certifications LIMIT 0")
            db.execute("SELECT certification_id,application_id,event_date,source_url FROM certification_events LIMIT 0")
            # Lean snapshots can keep old dashboard-era date/count metadata even when native rows changed.
            # Derive the extension's summary from the same table and population it will actually query.
            meta={}
            indexes={r[1] for r in db.execute("PRAGMA index_list(certifications)")}
            date_hint=" INDEXED BY ix_cert_date" if "ix_cert_date" in indexes else ""
            count_hint=" INDEXED BY ix_cert_source_manufacturer_date" if "ix_cert_source_manufacturer_date" in indexes else ""
            for source,count_key in (("FCC","fccRows"),("KC","kcRows")):
                for key,order in (("Min","ASC"),("Max","DESC")):
                    edge=db.execute("SELECT cert_date FROM certifications"+date_hint+
                                    " WHERE source=? ORDER BY cert_date "+order+" LIMIT 1",(source,)).fetchone()
                    day=edge[0] if edge else None
                    if day is not None and date.fromisoformat(day).isoformat()!=day:
                        raise ValueError("snapshot_date_mismatch")
                    meta[source.lower()+"Date"+key]=day
                meta[count_key]=db.execute("SELECT count(*) FROM certifications"+count_hint+
                                        " WHERE source=?",(source,)).fetchone()[0]
        return cls(path, version, meta, stat, partial)

    @contextmanager
    def connect(self):
        if stamp(self.path) != self.file_stamp:
            raise ValueError("snapshot_changed")
        uri = self.path.as_uri() + "?mode=ro&immutable=1"
        with closing(sqlite3.connect(uri, uri=True, timeout=1.0)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA temp_store=MEMORY")
            db.execute("SELECT count(*) FROM sqlite_schema").fetchone()
            if stamp(self.path) != self.file_stamp:
                raise ValueError("snapshot_changed")
            due = time.monotonic() + 8.0
            db.set_progress_handler(lambda: int(time.monotonic() >= due), 2000)
            yield db
            if stamp(self.path) != self.file_stamp:
                raise ValueError("snapshot_changed")
