# Release history

## 1.0.0 — 2026-12-14

First packaged release. The public project is an independent local toolkit, not a hosted service or a copy of its data.

- Create a private SQLite snapshot from a trusted export. Apply corrections by stable key, retain older snapshots, and compare current rows without generating reports.
- Distinguish FCC identifiers, Form 731 applications and verified grants. Group current rows from the CLI. Query evidence with three read-only MCP tools on IPv4 loopback.
- Install the wheel or run the offline examples from source. See [the walkthrough](README.md) and [Korean instructions](README.ko.md).

### Checks using shareable fixtures

Run `python -S demo.py` for the two-version example. Install `tests/requirements.txt` to run `python -m unittest discover -s tests -v`. The 30 tests cover a real MCP session, duplicate and conflicting inputs, damaged snapshots, restoration from a standalone copy, and portal simulations. The [CI workflow](.github/workflows/checks.yml) checks a clean installation, Linux tests and a non-root Docker run without external networking. Portal traffic is not part of CI.

### Maintainer checks with private inputs

These are observations from a bounded acceptance test, not evidence of general coverage, project adoption or production throughput. The underlying data are **not distributed**. Only the synthetic examples are reproducible from this repository alone.

| Source | Method | Observation |
| --- | --- | --- |
| FCC | The live search returned HTTP 403. Replayed two previously saved search pages and their associated Form 731 HTML files. | 677 result rows mapped to 338 application keys under 216 FCC IDs, dated 20–23 November 2026. No official grant count inferred. |
| KC | Downloaded the RRA workbook for 24 November 2026 and tested the corrected importer against the saved file. | 182 distinct registration numbers. The browser provided a same-origin blob with an XLS name and XLSX contents. The date was marked non-final. |
| Incremental import | First 158 FCC applications and 90 KC records, then 180 and 92. Replayed the same inputs. | 338 FCC applications and 182 KC records unchanged on replay; no new or corrected keys. |
| Readback | Compared the incremental snapshot with a separate import of the 36-column FCC export and KC workbook. | Same current projections, application keys and ten grouped-query results. A local SDK session read 216 FCC and 182 KC current IDs over 17 pages with no missing or repeated IDs. |

All 338 FCC forms were compared on 14 source fields. Of 4,732 values, 240 state fields retained the literal `N/A` where a previous export had a blank. The other compared values agreed. The offline replay parsed saved pages individually; it did not test live multi-page retrieval. The online FCC adapter rejects paginated windows and accepts at most 100 application keys. An HTTP refusal is **not** an empty result.

### Compatibility and recovery

The builder accepts standalone exports, not another project's live database. Back up a complete version and its pointer separately. To return to a previous version, follow [Publication and recovery](PIPELINE.md#publication-and-recovery). The read-only reader must be restarted after switching versions.
