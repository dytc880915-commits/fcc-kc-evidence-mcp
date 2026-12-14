# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

"""Run the reader on synthetic data only; no network or live database required."""
import json
from pathlib import Path
import tempfile

from extension_server.query import Reader
from cert_pipeline.normalize import read_file
from cert_pipeline.store import build, current
from cert_pipeline.summary import summarize


def main():
    examples = Path(__file__).resolve().parent / "examples"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        build(root, "v1", [("FCC", read_file("FCC", examples / "fcc.csv")),
                           ("KC", read_file("KC", examples / "kc.csv"))],
              partial={"KC": ["2026-11-24"]})
        original = current(root)
        change = build(root, "v2", [("FCC", read_file("FCC", examples / "fcc-correction.csv"))],
                       base="v1")
        snapshot = current(root)
        reader = Reader(snapshot)
        fcc = reader.lookup_certification("FCC", "2TEST-A")
        kc = reader.query_records("KC", "2026-11-20", "2026-11-24",
                                  manufacturer="예시전자", limit=1)
        labs = [summarize(s, "FCC", "2026-11-01", "2026-11-30", ["lab"])["groups"][0]["lab"]
                for s in (original, snapshot)]
        print(json.dumps({
            "version": snapshot.version,
            "correctedApplications": change["inputs"]["FCC"]["corrected"],
            "labBeforeAndAfter": labs,
            "fccRows": fcc["recordCount"],
            "linkedFccApplications": fcc["linkedFccApplicationCount"],
            "verifiedGrants": fcc["verifiedGrantCount"],
            "kcRows": kc["recordCount"],
            "kcMorePages": kc["hasMore"],
            "kcNonFinalDates": kc["knownNonFinalDates"],
            "completeOfficialCoverage": kc["sourceCoverageComplete"]
        }, indent=2))


if __name__ == "__main__":
    main()
