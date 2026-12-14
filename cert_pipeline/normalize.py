# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

"""Parse trusted exports. An absent column stays absent; a supplied blank stays ''."""
import csv
from datetime import date, datetime
import json
import re
from urllib.parse import unquote, urlsplit

from extension_server.query import form_url
from .fields import COLUMNS, KC, OMIT

# Match the complete RRA export layout before renaming its three date/status/ID
# labels. Never infer fields from column count alone.
RRA_COLUMNS = (*KC[:4], "인증 연월일", "인증 상태", "인증번호", *KC[7:])


def day(value):
    if re.fullmatch(r"\d{8}",value):
        return date.fromisoformat(value).isoformat()
    if value.isdecimal():
        raise ValueError("invalid_date")
    for fmt in ("%Y-%m-%d", "%Y%m%d", "%Y.%m.%d", "%m/%d/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError("invalid_date")


def text(value, *, max_length=4096):
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if value is None:
        return ""
    if not isinstance(value, (int, float, str)) or isinstance(value, bool):
        raise ValueError("invalid_cell")
    value = str(value).strip()
    if len(value) > max_length or "\x00" in value:
        raise ValueError("invalid_cell")
    return value


def identifier(value):
    cert = value.upper().strip()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9._/ -]{0,159}", cert):
        raise ValueError("invalid_certification_id")
    return cert


def application(url, cert):
    # A literal '+' is part of an application key. Do not turn it into a space.
    raw = [v for piece in urlsplit(url).query.split("&")
           for k, _, v in [piece.partition("=")] if unquote(k) in ("applicationId", "application_id")]
    app = unquote(raw[0], errors="strict") if len(raw) == 1 else ""
    if (not re.fullmatch(r"[a-zA-Z0-9_+/=.~-]{1,512}", app)
            or app.lower().startswith("application-form-") or form_url(url, app, cert) != url):
        raise ValueError("missing_or_inconsistent_fcc_link")
    return app


def normalize(source, row):
    columns = COLUMNS[source]
    if not isinstance(row, dict) or set(row).difference(columns):
        raise ValueError("unknown_column")
    # RRA derivative model lists can span thousands of characters in one cell.
    clean = {k: text(row[k], max_length=32767 if k == "파생모델명" else 4096)
             for k in columns if k in row and k not in OMIT}
    key, when = (columns[0], columns[3]) if source == "FCC" else (columns[6], columns[4])
    cert = clean[key] = identifier(clean.get(key, ""))
    stamp = clean[when] = day(clean.get(when, ""))
    app = application(clean.get("FCC ID URL", ""), cert) if source == "FCC" else ""
    return cert, app, stamp, json.dumps(clean, ensure_ascii=False, separators=(",", ":"))


def unique_pairs(pairs):
    keys = dict(pairs)
    if len(keys) != len(pairs):
        raise ValueError("duplicate_column")
    return keys

def table(source, rows):
    rows = iter(rows)
    header = [text(x) for x in next(rows, ())]
    numbered = source == "KC" and header[:1] in (["번호"], ["No"], ["NO"])
    names = header[1:] if numbered else header
    if source == "KC" and tuple(names) == RRA_COLUMNS:
        names = KC
    if not names or len(set(names)) != len(names) or set(names) - set(COLUMNS[source]):
        raise ValueError("invalid_header")
    if source == "KC" and set(names) != set(COLUMNS[source]):
        raise ValueError("incomplete_kc_header")
    for values in rows:
        if all(x in (None, "") for x in values):
            continue
        if len(values) != len(header):
            raise ValueError("invalid_row_width")
        yield dict(zip(names, values[1:] if numbered else values, strict=True))


def read_file(source, path):
    suffix = path.suffix.lower()
    if suffix in (".xlsx", ".xls"):
        from python_calamine import CalamineWorkbook
        with CalamineWorkbook.from_path(str(path)) as book:
            if len(book.sheet_names) != 1:
                raise ValueError("supply_one_sheet")
            yield from table(source, book.get_sheet_by_index(0).iter_rows())
    elif suffix in (".csv", ".jsonl"):
        with path.open(encoding="utf-8-sig", newline="") as f:
            if suffix == ".csv":
                yield from table(source, csv.reader(f, strict=True))
            else:
                for line in f:
                    if line.strip():
                        yield json.loads(line, object_pairs_hook=unique_pairs)
    else:
        raise ValueError("unsupported_format")
