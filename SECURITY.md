# Security and safe operation

Run this server locally over stdio with a trusted MCP client. The upstream surface includes CAD writes and tools for opening, saving, closing, and launching macros. Restrict tool access to the operations and folders needed for the task. Review the intended document and save path before authorizing writes.

For each custom write, activate the intended writable Ordered part and call `se_identify_active_document`. Check the returned name, path, modification state, and read-only state, then use its token only for that target in the same server session. Identify again after switching or reopening documents or restarting the server. Custom writes compare the live COM document identity. The token is a document-targeting guard and confers no user authentication or authorization. The read-only inspectors and inherited Tyler tools have their own targeting behavior.

Use a separate working copy to validate geometry. Re-query edges after geometry changes and supply endpoints when possible. A round or chamfer tool can report an execution or verification failure after Solid Edge has modified the document. Inspect the active document and its geometry before saving or retrying. Treat a rectangle cleanup failure similarly.

Report suspected vulnerabilities privately through the repository’s vulnerability reporting feature when available, or through a private channel provided by its maintainers. Include the release, platform, impact, and minimal reproduction details. Remove live tokens, document paths, and CAD data from reports.
