# Export to evidence

Use only records you have permission to process. Keep real exports and snapshots outside version control. The included files are synthetic.

## Offline path (default)

Run the three [quickstart commands](README.md#from-two-exports-to-searchable-data) in an empty checkout. The selected versions live under `./runtime/extension-data` by default. Put `--root DIR` **before** the subcommand for an independent dataset and give `--root DIR` to the MCP launcher as well. Restart your own local reader to pick up a new version; existing processes do not hot-reload.

- `--fcc FILE` / `--kc FILE`: UTF-8 CSV or JSON Lines. Canonical headers and order are in [fields.py](cert_pipeline/fields.py); see [FCC](examples/fcc.csv) and [KC](examples/kc.csv). For trusted single-sheet XLS/XLSX install `python -m pip install -r cert_pipeline/requirements.txt`. Use text identifiers. Excel readers may load a whole sheet, so split large exports. KC tables require all nine fields, with an optional leading row number. Use canonical headers, not translated or merged headings.
- `--base VERSION` is mandatory after the first import. Pick a new ASCII version each time. Only apply fresh deltas to the stated base; no source revision timestamps are inferred.
- `--non-final KC:2026-11-24` marks a date as preliminary. Repeat it for a complete replacement list across both sources. Without flags, the previous marks are inherited. A missing flag never asserts official completeness.
- Summaries use SQL on current rows, not cached reports. Combine `--by month manufacturer country lab equipment` in any order. Use `--limit 10` for a deterministic top ten. Missing values group as null. No approximate aliases or mergers. Lab and equipment are FCC-only. Country refers to the FCC applicant's country or KC country of manufacture. KC manufacturer is 제조자, not 상호. FCC manufacturer is the stored applicant name, not proof of the factory. FCC status is the stored application purpose, not a grant decision.
- The full RRA export layout with `인증 연월일`, `인증 상태` and `인증번호` in positions 5–7 after the optional row number is accepted as an alternative to the canonical KC header. Other names and order must match in this layout. The derived-models column accepts up to 32,767 characters; other fields are limited to 4,096. Use the export as delivered, not an Excel resave that coerces text or strips leading zeros.

## Identities and corrections

The schema recognizes 36 FCC columns and nine KC columns. The three applicant contact fields and three lab contact fields (name, phone, email) are discarded before persistence. Other free-text columns can still contain personal information. This is not an anonymizer. The read-only tools do not expose the full payload.

- FCC: the ID, date and a matching official Form 731 URL are required. The decoded URL application key, not a legacy form label, distinguishes applications. A row without the required proof fails the build. The current view selects the latest stored date, then ascending application key to break ties. This is a reproducible projection, not official chronology. For the optional collector the legacy date column carries the result page's action date.
- KC: registration number and date are required. One current row per normalized registration number. A later batch can correct that number's data.
- Repeated identical input rows count as duplicates. Conflicting versions of the same key within one batch fail. A missing field preserves its old value on correction; a supplied blank explicitly clears it. An absent row never deletes a record.

## Publication and recovery

A build copies the verified previous standalone database, stages incoming keys, updates only affected rows and projections, checks SQLite integrity, seals the result with SHA-256, then atomically replaces the pointer. This is **incremental computation, not incremental disk storage**. Allow space for a full new copy, journal and staging; old versions are retained. A foreign schema is not upgraded. Use a trusted private directory and one writer. Do not edit snapshots while they are being served.

On an input or validation error the old pointer stays in use. A crash may leave a temporary folder, a lock or an unselected version. Verify no writer is active before recovering a stale lock. Check the selected version and its digest. For rollback, stop the local reader and writer, verify the old version's digest against a trusted record and restore its saved `VERSION/snapshot.json` as the root pointer. Preserve the previous pointer and restart the local reader. A snapshot is not a separate backup.

## Optional official-source adapters (experimental)

Offline users can skip this section. Consult the source's current terms and obtain any permissions required before automated access. [Release checks and limitations](CHANGELOG.md) distinguish a saved FCC replay from an RRA download. Do not bypass rate limits or access restrictions. This example uses a fresh data directory and requires a permitted 1–7 day window:

```sh
python -m pip install -r cert_pipeline/kc-browser.txt
python -m playwright install chromium
python -m cert_pipeline --root inputs/local build import-a --fetch KC --period 2026-11-24 2026-11-24
```

- `--fetch FCC`: optional HTTP and HTML dependencies only. Reads the public search page, results and separately matched applications. One search page, at most 500 result rows and 100 distinct application keys. Multiple frequency rows for the same key and date cause only one detail request. Submits only a search form, follows no redirects, and spaces requests. Rejects missing forms, HTTP refusal, detected pagination, unexpected links and unmatched IDs. Split large windows or use authorized exports. Does not reconstruct legacy enriched fields. Literal `N/A` labels are not blank. On `FCC_HTTP_403`, stop: use a permitted local export with `--fcc` instead.
- `--fetch KC`: requires the optional Chromium runtime, a working browser sandbox and the official RRA Excel export. Uses a temporary profile, not your personal browser. Only RRA HTTPS or same-origin blob downloads from the search page are accepted. The workbook signature takes precedence over an incorrect XLS suffix. A portal change or unsupported workbook may stop the import. No login, scheduled job or credentials are included.
- In a combined build (`--fetch both`, or a mix of one authorized file and one online source) both sources must succeed. Empty inputs are not evidence of zero official activity. Format checks cannot detect every omission at a source.

## Reproduce the checks

`python benchmark.py` creates a temporary synthetic database with 1,000 KC registrations and two FCC applications for one ID. It checks a single correction and counts and prints timings for two **different** workloads. Do not infer speedup, throughput or official data coverage. The SDK tests exercise real local HTTP. The collector tests use mocked HTTP/browser responses and a generated XLSX file, not a live collection.

For a disposable container, run `docker build -t evidence-check .`, then `docker run --rm --network none evidence-check`. To run tests, append `python -m unittest discover -s tests`. This image does not expose a server, bundle Chromium or contain production records.
