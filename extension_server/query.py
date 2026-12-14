# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

"""Bounded public-field queries based on the actual lean snapshot schema."""
import base64
from datetime import date
import hashlib
import hmac
import json
import re
import secrets
from urllib.parse import unquote, urlsplit

from .snapshot import Snapshot

_COLUMNS = "id,cert_id,cert_date,manufacturer_name,model_name,product,status"
_GRAINS = {"FCC": "stored_fcc_current_record", "KC": "stored_kc_registration_record"}
_PARTIAL = "Stored records only; official source completeness is not asserted."
_CATALOG = {
    "FCC": "https://apps.fcc.gov/oetcf/eas/reports/GenericSearch.cfm",
    "KC": "https://www.rra.go.kr/",
}
_PUBLIC_SECRET = re.compile(r"(?i)\b(?:bearer\s+\S+|(?:token|secret|password|api[_ -]?key)\s*[:=]\s*\S+)")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")


def public_text(value):
    text = "".join(c for c in str(value or "")[:512] if c.isprintable())
    return _PUBLIC_SECRET.sub("[redacted]", _EMAIL.sub("[redacted]", text)) or None


def form_url(url, app, fcc_id):
    if not isinstance(url, str) or len(url) > 2048 or any(ord(c) < 32 for c in url):
        return None
    try:
        x = urlsplit(url)
        if not (x.scheme == "https" and x.hostname == "apps.fcc.gov" and x.port in (None, 443)
                and not x.username and not x.password and x.path == "/tcb/GetTcb731Report.do"):
            return None
        params = [(unquote(k), unquote(v)) for k, _, v in (p.partition("=") for p in x.query.split("&"))]
        if any(k not in {"applicationId", "application_id", "fcc_id"} for k, _ in params):
            return None
        links = {v for k, v in params if k in {"applicationId", "application_id"}}
        fcc = {v.upper().strip() for k, v in params if k == "fcc_id"}
        if links != {app} or not app or (fcc and fcc != {fcc_id}):
            return None
        return x._replace(fragment="").geturl()
    except ValueError:
        return None


def _canonical(x):
    return json.dumps(x, separators=(",", ":"), ensure_ascii=True).encode()


class Reader:
    def __init__(self, snapshot: Snapshot):
        self.snapshot = snapshot
        self._cursor_key = secrets.token_bytes(32)  # in-memory only; cursors reset on restart

    def get_dataset_info(self):
        meta = self.snapshot.metadata
        with self.snapshot.connect():  # no healthy response from a lost/replaced snapshot
            pass
        return {"sourceDataVersion": self.snapshot.version, "coverageBasis": _PARTIAL,
                "sources": {s: {"earliestStoredDate": meta[s.lower()+"DateMin"],
                                "latestStoredDate": meta[s.lower()+"DateMax"],
                                "storedRecordCount": meta[ck], "recordGrain": _GRAINS[s],
                                "knownNonFinalDates":list(self.snapshot.known_non_final_dates[s]),
                                "sourceCoverageComplete": False, "officialSearch": _CATALOG[s]}
                            for s, ck in (("FCC","fccRows"),("KC","kcRows"))}}

    @staticmethod
    def _require_source(source):
        if source not in _GRAINS:
            raise ValueError("invalid_source")

    def _header(self, source, period, total):
        result = {"source": source, "sourceDataVersion": self.snapshot.version,
                  "populationDefinition": "Rows in the isolated current certification table matching exact filters.",
                  "recordGrain": _GRAINS[source], "appliedPeriod": period,
                  "latestStoredDate": self.snapshot.metadata[source.lower()+"DateMax"],
                  "knownNonFinalDates":[d for d in self.snapshot.known_non_final_dates[source]
                                        if period is None or period["from"]<=d<=period["to"]],
                  "sourceCoverageComplete": False, "coverageBasis": _PARTIAL,
                  "recordCount": total, "officialSearch": _CATALOG[source]}
        if source == "FCC":
            result["verifiedGrantCount"] = None
        return result

    @staticmethod
    def _record(row):
        return {"certificationId": public_text(row["cert_id"]), "certificationDate": row["cert_date"],
                "manufacturer": public_text(row["manufacturer_name"]), "model": public_text(row["model_name"]),
                "product": public_text(row["product"]), "status": public_text(row["status"])}

    def lookup_certification(self, source, certification_id):
        self._require_source(source)
        cert = certification_id.strip().upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9._/ -]{0,159}", cert):
            raise ValueError("invalid_certification_id")
        args = (source, cert)
        where = " WHERE source=? AND cert_id=? COLLATE NOCASE"
        with self.snapshot.connect() as db:
            total = db.execute("SELECT count(*) FROM certifications"+where, args).fetchone()[0]
            rows = db.execute("SELECT "+_COLUMNS+" FROM certifications"+where+
                              " ORDER BY cert_date DESC,id DESC LIMIT 20", args).fetchall()
            result = self._header(source, None, total)
            result.update(exactFilters={"certificationId": public_text(cert)}, records=[self._record(r) for r in rows],
                          hasMore=len(rows)<total)
            if source == "FCC":
                events = db.execute("""SELECT application_id,event_date,source_url FROM certification_events
                    WHERE source='FCC' AND certification_id=? COLLATE NOCASE
                    ORDER BY event_date DESC,application_id COLLATE BINARY,event_id LIMIT 51""", (cert,)).fetchall()
                proof, seen = [], set()
                for app, day, link in events[:50]:
                    url = form_url(link, app, cert)
                    if url and not str(app).startswith("application-form-") and app not in seen:
                        seen.add(app)
                        proof.append({"applicationId":app,"storedEventDate":day,"officialFormUrl":url})
                result.update(linkedFccApplications=proof, linkedFccApplicationCount=len(proof),
                              linkedFccApplicationsTruncated=len(events)>50,
                              applicationEvidenceBasis="Distinct stored official Form 731 URL/application pairs. The stored event date is not certified as a final-action or Grant date; this is not a full census.")
            return result

    def _cursor(self, selection, pair=None, token=None):
        scoped_digest=hmac.digest(self._cursor_key,_canonical(selection),"sha256").hex()
        if token is None:
            data = _canonical([scoped_digest, pair])
            proof = hmac.digest(self._cursor_key, data,"sha256")
            return base64.urlsafe_b64encode(proof+data).decode().rstrip("=")
        try:
            if not isinstance(token,str) or len(token)>2400 or not re.fullmatch(r"[A-Za-z0-9_-]+",token):
                raise ValueError()
            raw = base64.urlsafe_b64decode(token+"="*(-len(token)%4))
            proof, data = raw[:32],raw[32:]
            if not hmac.compare_digest(proof,hmac.digest(self._cursor_key,data,"sha256")):
                raise ValueError()
            was, position = json.loads(data)
            if was != scoped_digest:
                raise ValueError()
            return position
        except (ValueError, TypeError, UnicodeError):
            raise ValueError("invalid_or_stale_cursor") from None

    def query_records(self, source, from_date, to_date, *, manufacturer=None, limit=10, cursor=None):
        self._require_source(source)
        start,end = date.fromisoformat(from_date),date.fromisoformat(to_date)
        if start.isoformat()!=from_date or end.isoformat()!=to_date or not 0 <= (end-start).days <= 366:
            raise ValueError("invalid_period")
        if type(limit) is not int or not 1<=limit<=25:
            raise ValueError("invalid_limit")
        if manufacturer is not None:
            manufacturer=manufacturer.strip()
            if not 1<=len(manufacturer)<=160 or not manufacturer.isprintable():
                raise ValueError("invalid_manufacturer")
        terms = (source,from_date,to_date)
        where = " WHERE source=? AND cert_date BETWEEN ? AND ?"
        if manufacturer is not None:
            where += " AND manufacturer_name=? COLLATE BINARY"
            terms += (manufacturer,)
        scope=[self.snapshot.version,source,from_date,to_date,manufacturer]
        condition=where
        narrowed=terms
        if cursor is not None:
            pos=self._cursor(scope,token=cursor)
            condition += " AND (cert_date,id)<(?,?)"
            narrowed += tuple(pos)
        with self.snapshot.connect() as db:
            record_count=db.execute("SELECT count(*) FROM certifications"+where,terms).fetchone()[0]
            rows=db.execute("SELECT "+_COLUMNS+" FROM certifications"+condition+
                            " ORDER BY cert_date DESC,id DESC LIMIT ?",(*narrowed,limit+1)).fetchall()
            distinct=None
            if source=="FCC":
                distinct=db.execute("SELECT count(DISTINCT cert_id COLLATE NOCASE) FROM certifications"+where,terms).fetchone()[0]
        result=self._header(source,{"from":from_date,"to":to_date},record_count)
        page=rows[:limit]
        more=len(rows)>limit
        result.update(exactFilters={"manufacturer":public_text(manufacturer)}, records=[self._record(row) for row in page],
                      hasMore=more,nextCursor=self._cursor(scope,[page[-1]["cert_date"],page[-1]["id"]]) if more else None)
        if source=="FCC":
            result["distinctFccIdCount"]=distinct
        return result
