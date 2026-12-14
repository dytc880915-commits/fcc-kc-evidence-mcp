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
from cert_pipeline.normalize import normalize, read_file, table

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

    def test_fcc_multi_band_one_application_and_extended_description(self):
        equipment = """<fieldset><legend>Equipment Class</legend><table><tr>
            <td>Description of product as it is marketed: (NOTE: This text will appear below
            the equipment class on the grant)</td><td>Demo device</td></tr></table></fieldset>"""
        page = results()
        row = page[page.index("<tr>"):page.index("</tr>") + 5]
        both = page.replace(row, row + row)
        item, = simulated(both, DETAIL + equipment)
        self.assertEqual(item["Application"], "Demo device")
        other = row.replace("App%2B", "Second%2B")
        self.assertEqual(len(simulated(page.replace(row, row + other))), 2)
        with self.assertRaisesRegex(ValueError, "conflicting_fcc_dates"):
            simulated(page.replace(row, row + row.replace("11/20/", "11/21/")))
        many = "".join(row.replace("App%2B", f"App{i}%2B") for i in range(101))
        with self.assertRaisesRegex(ValueError, "split_fcc_period"):
            simulated(page.replace(row, many))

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

    def test_rra_blob_with_xls_name_and_xlsx_bytes(self):
        page = MagicMock()
        page.goto.return_value.status = 200
        page.url = "https://www.rra.go.kr/ko/license/A_c_search.do"
        download = page.expect_download.return_value.__enter__.return_value.value
        download.suggested_filename = "device_list.xls"
        download.url = "blob:https://www.rra.go.kr/abc"
        labels = ["번호", *KC[:4], "인증 연월일", "인증 상태", "인증번호", *KC[7:]]
        models = "model," * 750

        def save(path):
            with xlsxwriter.Workbook(path) as book:
                sheet = book.add_worksheet()
                sheet.write_row(0, 0, labels)
                sheet.write_row(1, 0, [1, "Demo", "Radio", "T1", "", "2026-11-24",
                                       "Example", "R-R-TEST-2", "예시전자", models])

        download.save_as.side_effect = save
        when = date(2026, 11, 24)
        with tempfile.TemporaryDirectory() as root:
            path = download_kc(page, when, when, Path(root))
            self.assertEqual(path.suffix, ".xlsx")
            item, = read_file("KC", path)
            self.assertIn(models, normalize("KC", item)[3])
            self.assertEqual(item["인증/등록 번호"], "R-R-TEST-2")
            with self.assertRaisesRegex(ValueError, "invalid_cell"):
                normalize("KC", dict(item, 제조자=models))
        with self.assertRaisesRegex(ValueError, "invalid_header"):
            list(table("KC", [labels[:-1] + ["unknown"]]))

    def test_untrusted_blob_and_mislabeled_content_are_rejected(self):
        page = MagicMock()
        page.goto.return_value.status = 200
        page.url = "https://www.rra.go.kr/ko/license/A_c_search.do"
        download = page.expect_download.return_value.__enter__.return_value.value
        download.suggested_filename = "list.xls"
        when = date(2026, 11, 24)
        with tempfile.TemporaryDirectory() as root:
            for url in ("blob:https://www.rra.go.kr.invalid/x", "blob:null/x", "data:text/html,x"):
                download.url = url
                with self.assertRaisesRegex(ValueError, "unexpected_kc_export"):
                    download_kc(page, when, when, Path(root))
            download.save_as.assert_not_called()
            download.url = "https://www.rra.go.kr/test"
            download.save_as.side_effect = lambda path: Path(path).write_bytes(b"<html>denied")
            with self.assertRaisesRegex(ValueError, "invalid_kc_workbook"):
                download_kc(page, when, when, Path(root))
