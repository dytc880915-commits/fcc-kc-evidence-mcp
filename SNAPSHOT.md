# Snapshot contract

Supply a **trusted, immutable export**, never an in-use or shared database. Keep all files local. Only use data you are allowed to process. This repository does not grant rights to third-party records.

The launcher expects this layout relative to the working directory, or use `--root` to select the folder containing the pointer:

```text
runtime/extension-data/
  snapshot.json
  demo-v1/
    analytics.sqlite
```

The pointer is a UTF-8 JSON object, up to 1,024 bytes. Replace the digest below with the actual lowercase SHA-256 of the completed database. `knownNonFinalDates` is optional, with up to 30 ISO dates per source.

```json
{
  "version": "demo-v1",
  "sha256": "<64 lowercase hex characters>",
  "knownNonFinalDates": {"KC": ["2026-11-24"]}
}
```

Check the digest against a trusted source. A pointer supplied by the same untrusted party as the database does not authenticate it. Use ordinary files with no symlinks, hard links, WAL, shared memory or journal sidecars. Do not modify files while serving.

## Minimal schema

```sql
CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT);
INSERT INTO metadata VALUES ('dataVersion', '"demo-v1"');
CREATE TABLE certifications(
    id INTEGER PRIMARY KEY, source TEXT NOT NULL, cert_id TEXT NOT NULL,
    cert_date TEXT NOT NULL, manufacturer_name TEXT, model_name TEXT,
    product TEXT, status TEXT
);
CREATE TABLE certification_events(
    event_id TEXT PRIMARY KEY, source TEXT, certification_id TEXT,
    application_id TEXT, event_date TEXT, source_url TEXT
);
```

Use `FCC` or `KC`, canonical ISO calendar dates and stable row IDs. The metadata version is a **JSON-encoded string** matching the folder name. Counts and date bounds come from rows rather than cached values. The events table is required even when empty.

- Lookups match a trimmed ID case-insensitively for ASCII, with at most 20 current matches displayed. FCC application links are checked against the stored application ID and, when present, FCC ID. Only the first 50 event rows are examined; pay attention to the truncation flag. No regulator endpoint is contacted.
- Period queries accept endpoints at most 366 days apart, include both endpoints and return up to 25 records per page. The trimmed manufacturer name is matched exactly. Reuse a cursor with the same filters in the same reader process.
- Known non-final dates are annotations supplied by the snapshot owner. No annotation does not imply complete official coverage.
- For sample inserts, see the [fixture](tests/test_extension_data.py). Test identifiers and links are synthetic; do not present them as evidence of real certifications.
