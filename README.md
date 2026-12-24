# Fieldwork

A local data workspace for people who need to turn CSV files into inspectable, shareable results without uploading their data to a service.

## Start

Requires Python 3.10 or newer. Clone the repository and run:

```sh
python -m fieldwork.server
```

Open http://127.0.0.1:8780. No account or third-party runtime dependency is required. The default workspace is a local SQLite file in `fieldwork-data/`.

![Fieldwork running a synthetic community energy analysis](docs/workspace.png)

## Workflow

Import UTF-8 CSV files as tables, inspect column profiles, combine datasets using SQL joins and aggregates, save analyses, and export a portable ZIP containing SQL, spreadsheet-safe result CSV, JSON and a SHA-256 manifest. Choose whether to include the original input CSVs. Load the fabricated community energy example to try the entire workflow.

- Import preserves text by default, including identifiers with leading zeros. Numeric inference is opt-in; empty fields become null. Floating-point values can lose precision.
- Read-only SQL is bounded by row, result-byte and execution limits. The preview is capped at 250 rows and the export at 5,000. The manifest reports truncation.
- A saved query stores text, not a fixed result. Export runs the query again against a consistent local read transaction.
- Spreadsheet-safe CSV prefixes potentially formula-like text with an apostrophe. JSON preserves typed values, tagging large integers and binary values.
- Use deterministic ordering and stable inputs when comparing exports.

```sh
python -m unittest discover -s tests -v
```

## Verify and reproduce an analysis

[Download a real example result bundle](examples/community-energy.zip) generated from the fabricated sample data. It includes the original CSVs for replay.

Someone receiving a result ZIP can check its file hashes without extracting it. If the original CSVs were included, they can rebuild a temporary workspace and compare the SQL output to the recorded result.

```sh
python -m fieldwork.replay fieldwork-result.zip
python -m fieldwork.replay fieldwork-result.zip --replay
```

The verifier checks declared file hashes, result schema, row counts, agreement between CSV and JSON, and included source metadata. Replay additionally compares the query output. Neither establishes identity or authenticity; an unsigned bundle can be rewritten consistently. Results that depend on SQLite version, nondeterministic functions or unspecified ordering may differ.

## Scope

This release supports CSV, SQLite SQL and local single-user operation. It is not an enterprise warehouse, multi-user hosted service, isolated sandbox or independently verified privacy product. Do not expose the server to other devices. Datasets and saved queries are stored unencrypted. See [design notes](docs/design.md) and [security](SECURITY.md).

MIT licensed.
