# FCC/KC Evidence MCP

**One FCC ID, two applications: how many grants?** The answer can be unknown.
This Python reader keeps current certification rows, distinct application links and verified grants separate when an AI client queries US FCC and Korean KC records. It includes a local, read-only [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server.

[Data workflow](PIPELINE.md) · [한국어 시작하기](README.ko.md) · [Usage context](IMPACT.md) · [Snapshot format](SNAPSHOT.md) · [Contribute](CONTRIBUTING.md)

## From two exports to searchable data

Run from the repository root with Python 3.12. These commands use only the standard library and **synthetic** rows. Start in a fresh checkout. The second build makes a new immutable version; it does not overwrite the first.

```sh
python -m cert_pipeline build v1 --fcc examples/fcc.csv --kc examples/kc.csv --non-final KC:2026-11-24
python -m cert_pipeline build v2 --base v1 --fcc examples/fcc-correction.csv
python -m cert_pipeline summary FCC 2026-11-01 2026-11-30 --by month lab
```

Expected: two FCC applications share one current ID, two KC registrations survive, and the lab changes from Demo Lab West to Demo Lab South. The read-only MCP service can load this snapshot. See [the import contract and optional collectors](PIPELINE.md) before using real inputs.

## Try it offline

Run an offline example with Python 3.11+ (tested on 3.12). No accounts, keys, downloads or live dataset needed:

```sh
python demo.py
```

The synthetic example has **1** FCC record, **2** linked applications, and **null** for verified grants. The KC example counts two rows, returns one row per page and flags one non-final date. A missing result is not evidence of an official absence.

```json
{
  "version": "fixture-a",
  "fccRows": 1,
  "linkedFccApplications": 2,
  "verifiedGrants": null,
  "kcRows": 2,
  "kcMorePages": true,
  "kcNonFinalDates": ["2026-11-24"],
  "completeOfficialCoverage": false
}
```

## What the tools answer

| Tool | Example question | What the answer means |
| --- | --- | --- |
| `fcc_kc.get_dataset_info` | Which dates are represented? | Actual min/max dates and row counts by source, not continuous coverage. |
| `fcc_kc.lookup_certification` | What applications are linked to this FCC ID? | Stored matches and distinct validated Form 731 links. No live verification. |
| `fcc_kc.query_records` | Which KC entries match this exact manufacturer in a period? | Inclusive date range, total and cursor page. FCC also returns distinct FCC IDs. |

The same queries work directly through Python. [demo.py](demo.py) shows all required inputs for the two lookups.

## Try a real MCP session locally

Create a virtual environment with `python -m venv .venv`. Activate it with `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in a POSIX shell, then:

```sh
python -m pip install -r tests/requirements.txt
python -m unittest discover -s tests -v
```

The HTTP integration test starts an ephemeral loopback listener, connects with the MCP Python SDK, lists the three tools, queries both sources and shuts down. An unlisted refresh request is intentionally rejected. For just the reader tests, no external packages are needed: `python -m unittest tests.test_extension_data`.

For your own **trusted, standalone snapshot**, see [the input contract](SNAPSHOT.md). The optional command `python -m extension_server.launch --port 19741` serves Streamable HTTP at `http://127.0.0.1:19741/mcp`. It does not support remote clients or authenticate other processes on your machine. Use a trusted single-user machine and do not expose the port through a proxy.

## Scope and provenance

This is a standalone reader and import pipeline extracted and adapted from a larger certification-data project, **not** the hosted ChatGPT plugin, an official regulator feed or a complete dataset. It requires no hosted account. The optional collection adapters are experimental. The fixtures are fictitious. For authoritative information, check the [FCC](https://apps.fcc.gov/oetcf/eas/reports/GenericSearch.cfm) or [Korea's RRA](https://www.rra.go.kr/) directly.

## License

Copyright © 2026 dytc880915-commits. This project, including the synthetic examples, is licensed under the [GNU General Public License, version 3 only](LICENSE) (`GPL-3.0-only`). There is no warranty, to the extent permitted by law.

You may use the software commercially. If you distribute a modified version, preserve the notices, identify your changes and dates, and license the covered work under GPLv3. When distributing binaries, make the corresponding source available to recipients as required by section 6. Running the software as a service without distributing copies is not itself distribution.

This repository does not grant access to any hosted service or confer rights to third-party records. Its external packages are installed separately and retain their own licenses.
