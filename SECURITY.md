# Security and safe operation

## Security status and trust boundary

SolidEdge-MCP-Extended is a local CAD automation server without independent security certification. Published source, a pinned upstream revision, version-pinned dependencies and a release checksum help with review and repeatability. They do not prove the absence of malicious code or vulnerabilities. A comprehensive source, dependency and runtime security audit has not been completed.

A local stdio MCP server is executable software. Python startup hooks, imported modules, initialization functions and dependencies can run **before the first tool call**. Tool approval dialogs, MCP annotations and custom document tokens do not sandbox or authenticate the process.

The server normally runs with the permissions of the interactive Windows user. It can communicate with Solid Edge through COM; inherited tools include file reads/writes, document opening/saving/closing, and macro-launching capabilities. Only install software and dependencies you have reviewed and trust. Use an appropriate isolation boundary and least privilege; do not assume the client restricts all server process activity.

## Before installation or enabling a server

- Review the [pinned upstream revision and attribution](NOTICE.md), release entry point, imports, startup configuration and dependencies. Include native binaries, Python startup hooks and install-time code in the review.
- Use an explicit trusted interpreter and source path. Check for unexpected files and changes in the checkout, dependency origins and hashes where available. Do not use an unreviewed download-and-execute installer.
- Compare the release ZIP's SHA-256 with the published checksum. An unsigned checksum is not publisher authentication; dependencies are version-pinned but not individually hash-pinned in the v0.1.0 requirements.
- Keep client credentials and unrelated secrets outside the server environment where possible. Avoid administrator privileges. Restrict filesystem and network access at the operating-system or isolation boundary as appropriate; verify that local COM operation still works.
- Do not automatically approve untrusted tool calls or macros. Review tool arguments and target paths. Normal tool approvals cannot prevent malicious startup code.

Use disposable data and a suitably isolated test environment for startup monitoring. Observe process creation, filesystem/registry activity and network connections before enabling use on real engineering files. These are recommended checks, not guarantees already enforced by this server.

## Connection preflight and recovery

Start Solid Edge manually and use `manage_connection(action="connect", start_if_needed=false)` through the registered local MCP. Match the application's interactive Windows user, desktop session and integrity level, and use the validated CPython 3.13.18 environment. Ordinary shells and sandbox accounts can have a different COM view. Diagnose attach-only failures from the intended MCP context and verify the application is open on the interactive desktop. Avoid shell COM probes, automatic retries and privilege, registry or licensing changes. Community Edition is licensed for use under its non-commercial terms. The preflight requires no separate commercial-license probe.

Attach-only mode disables startup fallback. The inherited connection backend still attempts to set `Application.DisplayAlerts=False`, which can change application settings.

After an unexpected native exception or a blocked COM call, suspend CAD writes and retain the operation details and last known saved state locally. The operator must enforce this pause because the server does not automatically lock subsequent writes. Have the operator inspect the application and saved file and authorize resumption. Then attach with explicit `false` and re-identify the document before writing. Do not automatically retry the failed call, restart Solid Edge or kill a user-owned process.

## CAD document targeting and failure handling

Run this server locally over stdio with a trusted MCP client. Restrict tool access to the operations and folders needed for the task. Review the intended document and save path before authorizing writes.

For each custom write, activate the intended writable Ordered part and call `se_identify_active_document`. Check the returned name, path, modification state, and read-only state, then use its token only for that target in the same server session. Identify again after switching or reopening documents or restarting the server. Custom writes compare the live COM document identity. The token is a document-targeting guard and confers no user authentication or authorization. The read-only inspectors and inherited Tyler tools have their own targeting behavior.

Use a separate working copy to validate geometry. Re-query edges after geometry changes and supply endpoints when possible. A round or chamfer tool can report an execution or verification failure after Solid Edge has modified the document. Inspect the active document and its geometry before saving or retrying. Treat a rectangle cleanup failure similarly.

## Reporting security issues

Report suspected vulnerabilities privately through the repository's [Security page](https://github.com/mihovil87/SolidEdge-MCP-Extended/security) using private vulnerability reporting **if available**, or through a private channel provided by its maintainers. If private reporting is unavailable, request a private contact channel without posting exploit details publicly.

Include the release/commit, platform, impact and minimal safe reproduction details. Remove live tokens, credentials, document paths and proprietary CAD data from reports. Do not upload sensitive logs or executable payloads to public issues.

See [validation scope](docs/validation.md) for the separate functional test evidence.
