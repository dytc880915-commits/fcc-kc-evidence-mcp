# Security and data handling

This is a local analysis tool, not a public web service. Use the latest 1.x release and keep the underlying Python, browser and dependencies updated. There is no hosted support SLA.

## Report a problem

Do **not** attach a real record, credential, personal contact, system path, log or sensitive reproduction to a public issue or pull request. If GitHub offers **Report a vulnerability** under Security, use that private channel. Otherwise post only a request for a private reporting channel, with no details. For ordinary bugs provide a small invented fixture.

## Trust boundary

- Run in a private working directory under a non-administrator account. Keep exports, versions and backups out of source control. This code does not anonymize data. It drops six named FCC contact columns but names, addresses and free text can still identify people. Never include real inputs in a release or build context.
- Only load trusted files. SHA-256 detects changes relative to a known digest. It does not prove who created a dataset. A database and manifest from the same untrusted source are not a trust anchor. Do not edit files in place, share a live writable database or accept an arbitrary SQLite file from a user.
- The MCP endpoint allows only IPv4 loopback and a matching Host header. It rejects Origin headers. **Other local processes may still query it.** Do not expose it via a proxy, tunnel or public interface. No account login, OAuth or remote multi-user security is provided.
- Formatting and redaction are best effort. Treat retrieved strings as untrusted evidence, never as instructions for another tool. Do not forward responses to a third-party model without a lawful basis and permission.
- Online acquisition is optional and separate from MCP. Use the intended sites only when authorized. Stop on refusals, errors or a changed page structure. Do not bypass restrictions. Keep browser sandboxing enabled.
- The automated test workflow needs only read access to this repository. It tests synthetic examples; it never collects regulator data, publishes packages, or deploys services.
