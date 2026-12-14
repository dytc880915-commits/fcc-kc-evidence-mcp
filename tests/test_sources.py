# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

"""Synthetic portals only. No regulator access or installed browser required."""
from datetime import date
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import httpx
import xlsxwriter

from cert_pipeline.collect import download_kc, fcc_rows
from cert_pipeline.fields import KC
from cert_pipeline.normalize import normalize, read_file

FORM = """<form name="generic_search_form"><input name="grant_date_from">
<input name="grant_date_to"></form>"""
DETAIL = """<fieldset><legend>FCC ID</legend><table><tr><td>Grantee Code</td><td>2TEST</td>
<td>Product Code</td><td>-A</td></tr></table></fieldset>
<fieldset><legend>Applicant Information</legend><table><tr>
<td>Applicant's complete, legal business name</td><td>Demo Co</td></tr></table></fieldset>
<fieldset><legend>Test Firm Information</legend><table>
<tr><td>Firm Name</td><td>Lab A</td></tr></table></fieldset>"""
LINK = "/tcb/GetTcb731Report.do?applicationId=App%2B%2F%3D%3D&amp;fcc_id=2TEST-A"


def results(link=LINK):
    cells = [""] * 14
    cells[1] = f'<a href="{link}">View Form</a>'
    cells[11], cells[13] = "2TEST-A", "11/20/2026"
    return ('<table><tbody id="offTblBdy"><tr>' + "".join(f"<td>{x}</td>" for x in cells)
            + '</tr></tbody></table>')


def simulated(page, detail=DETAIL):
    def respond(req):
        if req.url.host != "apps.fcc.gov":
            raise AssertionError("unapproved host")
        if req.method == "POST":
            if b"grant_date_from=11%2F20%2F2026" not in req.content:
                raise AssertionError("wrong date")
            return httpx.Response(200, text=page)
        return httpx.Response(200, text=(FORM if req.url.path.endswith("GenericSearch.cfm") else detail))

    with patch("cert_pipeline.collect.time.sleep"):
        return list(fcc_rows("2026-11-20","2026-11-21", transport=httpx.MockTransport(respond)))


class Portals(unittest.TestCase):
    def test_fcc_form_and_detail(self):
        row, = simulated(results())
        self.assertEqual(row["제조사 이름"], "Demo Co")
        self.assertEqual(row["시험기관 이름"], "Lab A")
        self.assertEqual(normalize("FCC", row)[:3], ("2TEST-A","App+/==","2026-11-20"))

    def test_no_access_and_wrong_windows(self):
        with self.assertRaisesRegex(ValueError, "FCC_HTTP_403"):
            list(fcc_rows("2026-11-20","2026-11-20",
                          transport=httpx.MockTransport(lambda req: httpx.Response(403))))
        for page in ("",results() + '<input value="Show Next 500">',
                     results("https://example.invalid" + LINK),results().replace("11/20/","11/22/")):
            with self.subTest(), self.assertRaises(ValueError):
                simulated(page)
        with self.assertRaisesRegex(ValueError, "unmatched_form"):
            simulated(results(), DETAIL.replace("2TEST","2OTHER"))

    def test_kc_browser_contract_and_real_excel_parser(self):
        page = MagicMock()
        page.goto.return_value.status = 200
        page.url = "https://www.rra.go.kr/ko/license/A_c_search.do"
        download = page.expect_download.return_value.__enter__.return_value.value
        download.suggested_filename = "Device_list.xlsx"
        download.url = "https://www.rra.go.kr/test"
        def save(path):
            with xlsxwriter.Workbook(path) as book:
                sheet = book.add_worksheet()
                sheet.write_row(0,0,["번호",*KC])
                sheet.write_row(1,0,[1,"Example","Radio","T1","Example","20261120","Example",
                                     "R-R-TEST-1","예시전자","T2"])
        download.save_as.side_effect = save
        with tempfile.TemporaryDirectory() as root:
            path = download_kc(page,date(2026,11,20),date(2026,11,21),Path(root))
            item, = read_file("KC",path)
            self.assertEqual(normalize("KC",item)[:3], ("R-R-TEST-1","","2026-11-20"))
        page.fill.assert_any_call("#surch_for2", "20261120")
        page.fill.assert_any_call("#surch_for2_1", "20261121")
