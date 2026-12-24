# Data and execution model

The SQLite workspace contains user tables and two internal metadata tables. Import validates the complete CSV before an explicit transaction. Original source bytes are retained with their SHA-256 digest. The application does not send source data to a remote service.

Query connections use SQLite query_only and an authorizer allowlist, restrict reads to imported tables, deny other operations and functions outside the allowlist, and interrupt long queries via a progress handler. See https://www.sqlite.org/security.html and https://docs.python.org/3/library/sqlite3.html. These measures do not provide operating-system isolation or strict resource guarantees.

The browser receives only same-origin resources from a loopback server. Host and Origin checks and a random per-process request token guard mutations. No third-party fonts, analytics or scripts are used. This is a sequential server intended for one local user.

Export re-executes the query within one read transaction. The manifest records referenced table metadata, query and result hashes, SQLite version, row count and truncation. Original source files are optional and may contain confidential data. Hashes support integrity checking, not signed provenance. Results may vary across SQLite versions or when using nondeterministic functions. Use explicit ORDER BY for stable ordering. Large integers are represented as tagged decimal strings and binary values as tagged base64 strings in JSON.

Limits: 24 tables, 16 MiB per CSV, 200,000 data rows per table, 96 input columns, 32,768 characters per cell, 5,000 result rows, 4 MiB approximate result payload, 32 MiB combined original input bytes per export. The sample loader imports two tables in separate transactions. Profiles run separate bounded queries per column. Process-level memory/disk quotas and recovery after interrupted sample loading are not implemented. Do not open arbitrary SQLite database files or run adversarial workloads. Back up the workspace after closing the server.
