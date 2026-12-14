# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

"""Optional small-window official-source adapters. No credentials or challenge handling."""
from datetime import date
from pathlib import Path
import re
import tempfile
import time
from urllib.parse import urljoin
from zipfile import BadZipFile, ZipFile

from .normalize import application, identifier, day, read_file, text

FCC_SEARCH = "https://apps.fcc.gov/oetcf/eas/reports/GenericSearch.cfm"
FCC_RESULTS = "https://apps.fcc.gov/oetcf/eas/reports/GenericSearchResult.cfm?RequestTimeout=500"
KC_SEARCH = "https://www.rra.go.kr/ko/license/A_c_search.do"
KC_ORIGIN = "https://www.rra.go.kr/"


def period(start, end):
    first = date.fromisoformat(start)
    last = date.fromisoformat(end)
    if not 0 <= (last - first).days <= 6:
        raise ValueError("choose_one_to_seven_days")
    return first, last


def tidy(value):
    return " ".join(value.split())


def _fieldset_pairs(fieldset) -> dict[str, str]:
    data: dict[str, str] = {}
    for row in fieldset.find_all("tr"):
        cells = row.find_all("td", recursive=False)
        if len(cells) >= 2:
            idx = 0
            while idx < len(cells) - 1:
                label = tidy(cells[idx].get_text(" ")).rstrip(":：")
                value = tidy(cells[idx + 1].get_text(" "))
                if label:
                    data[label] = value
                idx += 2
        elif len(cells) == 1:
            bold = cells[0].find(class_=re.compile("small-bold-content"))
            value = cells[0].find(class_=re.compile("small-content"))
            if bold and value:
                data[tidy(bold.get_text(" ")).rstrip(":：")] = tidy(value.get_text(" "))
    return data


def _section(soup, keyword: str) -> dict[str, str]:
    for fieldset in soup.find_all("fieldset"):
        legend = tidy(fieldset.find("legend").get_text(" ") if fieldset.find("legend") else "")
        if keyword.lower() in legend.lower():
            return _fieldset_pairs(fieldset)
    return {}


def html_page(client, method, url, **options):
    from bs4 import BeautifulSoup
    with client.stream(method, url, **options) as resp:
        if resp.status_code != 200:
            raise ValueError(f"FCC_HTTP_{resp.status_code}")
        page = bytearray()
        for chunk in resp.iter_bytes():
            if len(page) + len(chunk) > 8_000_000:
                raise ValueError("response_too_large")
            page.extend(chunk)
    if not page:
        raise ValueError("empty_response")
    return BeautifulSoup(bytes(page), "html.parser")


def detail(page, cert, link, stamp):
    applicant = _section(page, "Applicant Information")
    firm = _section(page, "Test Firm Information")
    id_fields = _section(page, "FCC ID")
    found = id_fields.get("Grantee Code", "") + id_fields.get("Product Code", "")
    name = applicant.get("Applicant's complete, legal business name")
    if not name or not found or identifier(found) != cert:
        raise ValueError("unmatched_form")
    entry = {"FCC ID": cert, "FCC ID URL": link, "Application Form Date": stamp,
             "제조사 이름": name}
    equipment = _section(page, "Equipment Class")
    description = "Description of product as it is marketed"
    # Some Form 731 pages append explanatory text to the field label.
    for key, value in equipment.items():
        if key == description or key.startswith(description + ": (NOTE:"):
            entry["Application"] = value
            break
    for data, names in [
        (applicant, {"Country":"제조사 국가", "Zip Code":"제조사 우편번호",
                     "State":"제조사 주", "City":"제조사 도시", "Line one":"제조사 주소"}),
        (firm, {"Firm Name":"시험기관 이름"}),
        (_section(page, "TCB Information"), {"TCB Scope":"제조사 인증코드"}),
        (_section(page, "Application Purpose"), {"Application is for":"인증 형식"}),
        (equipment, {"Equipment Class":"Equipment Class"}),
    ]:
        for label, key in names.items():
            if label in data:
                entry[key] = data[label]
    return entry


def result_links(result, first, last):
    """Validate one HTML table. A multi-band filing can span several rows."""
    rows = result.select("tbody#offTblBdy tr")
    if not rows or len(rows) > 500:
        raise ValueError("empty_unrecognized_or_paginated_fcc_window")
    links = {}
    for row in rows:
        cells = row.find_all("td")
        if len(cells) < 14:
            raise ValueError("fcc_columns_changed")
        anchor = cells[1].find("a", href=re.compile(r"GetTcb731Report[.]do"))
        if not anchor:
            raise ValueError("missing_view_form")
        link = urljoin(FCC_SEARCH, anchor["href"])
        cert = identifier(tidy(cells[11].get_text(" ")))
        if not link.startswith("https://apps.fcc.gov/tcb/GetTcb731Report.do?"):
            raise ValueError("unexpected_fcc_endpoint")
        key = cert, application(link, cert)
        stamp = day(tidy(cells[13].get_text(" ")))
        if not first.isoformat() <= stamp <= last.isoformat():
            raise ValueError("fcc_period_mismatch")
        if key in links and links[key][1] != stamp:
            raise ValueError("conflicting_fcc_dates")
        links.setdefault(key, (link, stamp))
    return links


def fcc_rows(start, end, *, transport=None):
    import httpx
    first, last = period(start, end)
    with httpx.Client(timeout=25, follow_redirects=False, trust_env=False, transport=transport) as client:
        search = html_page(client, "GET", FCC_SEARCH)
        form = search.select_one('form[name="generic_search_form"]')
        if not form or not all(form.find(attrs={"name": k}) for k in ("grant_date_from","grant_date_to")):
            raise ValueError("fcc_search_unavailable")
        data = {}
        for field in form.select("input[name],select[name],textarea[name]"):
            kind = field.get("type", "").lower()
            if kind in ("submit", "button", "reset", "image", "file", "password"):
                continue
            if kind in ("checkbox", "radio") and not field.has_attr("checked"):
                continue
            selected = field.select_one("option[selected]") or field.find("option") or field
            data[field["name"]] = selected.get("value", "")
        data.update(grant_date_from=first.strftime("%m/%d/%Y"), grant_date_to=last.strftime("%m/%d/%Y"),
                    outputformat="HTML", show_records="500")
        time.sleep(1)
        result = html_page(client, "POST", FCC_RESULTS, data=data)
        if result.find("input", value=re.compile("show next", re.I)):
            raise ValueError("empty_unrecognized_or_paginated_fcc_window")
        links = result_links(result, first, last)
        if len(links) > 100:
            raise ValueError("split_fcc_period")
        for (cert, _), (link, stamp) in links.items():
            time.sleep(1)
            yield detail(html_page(client, "GET", link), cert, link, stamp)


def _workbook_suffix(path):
    """Some RRA exports advertise .xls but contain an OOXML workbook."""
    if not 0 < path.stat().st_size <= 32_000_000:
        raise ValueError("invalid_export_size")
    with path.open("rb") as stream:
        signature = stream.read(8)
    if signature == bytes.fromhex("d0cf11e0a1b11ae1"):
        return ".xls"
    if signature.startswith(b"PK\x03\x04"):
        try:
            with ZipFile(path) as book:
                if ({"[Content_Types].xml", "xl/workbook.xml"} <= set(book.namelist())
                        and sum(item.file_size for item in book.infolist()) <= 128_000_000):
                    return ".xlsx"
        except BadZipFile:
            pass
    raise ValueError("invalid_kc_workbook")


def download_kc(page, first, last, folder):
    response = page.goto(KC_SEARCH, wait_until="domcontentloaded", timeout=30_000)
    if not response or response.status != 200 or page.url != KC_SEARCH:
        raise ValueError("kc_search_unavailable")
    page.fill("#surch_for2", first.strftime("%Y%m%d"))
    page.fill("#surch_for2_1", last.strftime("%Y%m%d"))
    with page.expect_download(timeout=60_000) as pending:
        page.evaluate("() => window.excel()")
    download = pending.value
    suffix = Path(download.suggested_filename).suffix.lower()
    if (page.url != KC_SEARCH or suffix not in (".xls", ".xlsx")
            or not download.url.startswith((KC_ORIGIN, "blob:" + KC_ORIGIN))):
        raise ValueError("unexpected_kc_export")
    pending = folder / "export.download"
    download.save_as(str(pending))
    return pending.rename(folder / ("export" + _workbook_suffix(pending)))


def kc_rows(start, end):
    from playwright.sync_api import sync_playwright
    first, last = period(start, end)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as engine:
        browser = engine.chromium.launch(headless=True, chromium_sandbox=True)
        try:
            page = browser.new_page(locale="ko-KR", accept_downloads=True)
            path = download_kc(page, first, last, Path(tmp))
        finally:
            browser.close()
        for row in read_file("KC", path):
            if not first.isoformat() <= day(text(row["인증/등록 연월일"])) <= last.isoformat():
                raise ValueError("kc_period_mismatch")
            yield row
