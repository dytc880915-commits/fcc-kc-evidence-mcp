# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

"""Timed correctness check, not a public-service or production-scale benchmark."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from cert_pipeline.normalize import read_file
from cert_pipeline.store import build, current
from cert_pipeline.summary import summarize
from extension_server.query import Reader

EXAMPLES = Path(__file__).resolve().parent / "examples"


def main():
    fcc = list(read_file("FCC", EXAMPLES / "fcc.csv"))
    template = next(read_file("KC", EXAMPLES / "kc.csv"))
    registrations = [{**template, "인증/등록 번호": f"R-R-DEMO-{i:04d}"} for i in range(1000)]
    revision = list(read_file("FCC", EXAMPLES / "fcc-correction.csv"))
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        start = perf_counter()
        build(root, "base", [("FCC", fcc), ("KC", registrations)])
        second = perf_counter()
        result = build(root, "corrected", [("FCC", revision)], base="base")
        third = perf_counter()
        snap = current(root)
        reader = Reader(snap)
        observed = {
            "currentFCC": snap.metadata["fccRows"],
            "applications": reader.lookup_certification("FCC", "2TEST-A")["linkedFccApplicationCount"],
            "kcRows": reader.query_records("KC","2026-11-01","2026-11-30")["recordCount"],
            "corrections": result["inputs"]["FCC"]["corrected"],
            "lab": summarize(snap,"FCC","2026-11-01","2026-11-30",["lab"])["groups"][0]["lab"],
        }
        if observed != {"currentFCC":1, "applications":2, "kcRows":1000,
                        "corrections":1, "lab":"Demo Lab South"}:
            raise RuntimeError("fixture mismatch")
        print(json.dumps({"synthetic": True, "checks": observed, "milliseconds": {
            "initialBuild": round((second-start)*1000,1),
            "correctionIncludingCopyAndValidation": round((third-second)*1000,1)}}, indent=2))


if __name__ == "__main__":
    main()
