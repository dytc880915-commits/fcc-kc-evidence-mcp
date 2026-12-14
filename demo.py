# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

"""Run the reader on synthetic data only; no network or live database required."""
import json
from pathlib import Path
import tempfile

from extension_server.query import Reader
from extension_server.snapshot import Snapshot, sha256_file
from tests.test_extension_data import fixture


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        with fixture(root) as folder:
            digest = sha256_file(folder / "analytics.sqlite")
            snapshot = Snapshot.load(root, folder.name, expected_sha256=digest,
                                     known_non_final_dates={"KC": ["2026-11-24"]})
            reader = Reader(snapshot)
            fcc = reader.lookup_certification("FCC", "2TEST-A")
            kc = reader.query_records("KC", "2026-11-20", "2026-11-24",
                                      manufacturer="예시전자", limit=1)
            print(json.dumps({
                "version": snapshot.version,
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
