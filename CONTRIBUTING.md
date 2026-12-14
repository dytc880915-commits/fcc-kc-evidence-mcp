# Contributing

Contribute only work you have the right to share under GPL-3.0-only. The repository does not include the hosted plugin's operating data or private infrastructure.

A useful issue states the expected result, observed result, Python version and a minimal **synthetic** example. Please do not include database exports, contact details, credentials, prompts, user logs or internal URLs. Do not report sensitive issues in a public issue.

Before a pull request, run the commands in the [README](README.md). Include a regression test for changed behavior. Keep the reader read-only and the HTTP listener local. Do not silently merge legal entities, promote a linked application to a verified grant, or claim source completeness based only on a stored date range.

Useful contributions include reproducible cases of duplicate applications, multilingual manufacturer spellings, date boundaries and inconsistent source metadata.

## Review checklist

1. Start from a clean branch. Include one focused regression test and show how to run it offline.
2. Compare the old and new record grains, evidence links and non-final dates. Keep actual data local.
3. Run `python -S demo.py`, `python -m unittest discover -s tests -v` and `python benchmark.py`. Treat timings as environment-specific, not guarantees.
4. For a source adapter change, use fabricated HTML or a generated workbook, test a rejection, and record which live paths are unverified.
5. For a package change, check the installed commands outside the clone and run the Docker checks in [PIPELINE.md](PIPELINE.md).
6. Describe compatibility and recovery in your pull request. Wait for both CI jobs before merging.

See [SECURITY.md](SECURITY.md) for safe reporting. Do not open issues containing real IDs, logs or private files.
