# Fieldwork

A local data workspace for people who need to turn CSV files into inspectable, shareable results without uploading their data to a service.

## Start

Requires Python 3.10 or newer. Clone the repository and run:

```sh
python -m fieldwork.server
```

Open http://127.0.0.1:8780. No account or third-party runtime dependency is required. The default workspace is a local SQLite file in `fieldwork-data/`.

![Visual explorer running a synthetic community energy analysis](docs/explorer.png)

## Product walkthrough

![Recorded application workflow with synthetic data](docs/explorer-demo.gif)

Visual grouping, result sorting, literal filtering and export. The animation is assembled from actual browser screenshots, using only synthetic example data.

[Watch the MP4 version](docs/explorer-demo.mp4) ? [View the detail screenshot](docs/filtered-analysis.png)

Reproduce the media locally with Playwright, Chromium and FFmpeg:

    python tools/record_demo.py


## Explore without SQL

Import a CSV (enable numeric inference when you want to calculate sums or averages). Choose a dataset, grouping column, calculation and optional filter, then select **Create summary**. Results are calculated against all matching records, not just the displayed preview. A signed bar chart appears for suitable two-column numeric results. Expand the SQL workspace to inspect or edit the generated query. Save the query, download its CSV, or export a replayable ZIP.

For example, a teacher can count records by class, a small business can total sales by category, and a researcher can summarize observations without uploading files. The sample data are fabricated. The explorer returns at most 100 groups; its chart shows at most the first 30, with numeric values and an explicit zero baseline. The text filters match case-sensitive text; numeric aggregates require a numeric column. Null groups are retained and SQL aggregate semantics apply. CSV exports re-execute the query, are capped at 5,000 rows and the bounded result size, and escape potentially formula-like text. The interface reports export truncation.

## Workflow

Import UTF-8 CSV files as tables, inspect column profiles, combine datasets using SQL joins and aggregates, save analyses, and export a portable ZIP containing SQL, spreadsheet-safe result CSV, JSON and a SHA-256 manifest. Choose whether to include the original input CSVs. Load the fabricated community energy example to try the entire workflow.

- Import preserves text by default, including identifiers with leading zeros. Numeric inference is opt-in; empty fields become null. Floating-point values can lose precision.
- Read-only SQL is bounded by row, result-byte and execution limits. The preview is capped at 250 rows and the export at 5,000. The manifest reports truncation.
- A saved query stores text, not a fixed result. Export runs the query again against a consistent local read transaction.
- Spreadsheet-safe CSV prefixes potentially formula-like text with an apostrophe. JSON preserves typed values, tagging large integers and binary values.
- Use deterministic ordering and stable inputs when comparing exports.

```sh
python -m unittest discover -s tests -v
node --test tests/explore.test.cjs
```

The optional browser integration test `python tools/test_explorer.py` requires Playwright and Chromium (or installed Chrome on Windows). Node is needed for JavaScript tests only, not for running Fieldwork.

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

### Result inspection

Search returned cells and sort a column in the visual result table. These controls only transform the bounded preview, not the query, chart, CSV or ZIP export. The result count states the preview scope explicitly. Browser tests verify sorting and that filtered previews do not silently restrict exported rows.

[Editable Figma design concept](https://www.figma.com/design/GyVrLBHW63nrbglsUsPHDC?node-id=2-2) informed the new dataset rail and split results workspace. The design concept uses illustrative values; the repository screenshot is the actual running application.

### Visual dataset joins

Expand Combine two datasets, choose two distinct imported tables, matching declared key types, one output field per table and an inner or left join. Results contain fixed left_key, left_value, right_key and right_value columns in deterministic value order, limited to 10, 50 or 100 rows. Duplicate keys can multiply rows; NULL keys never match. This is a bounded join inspection query, not a uniqueness check or automatic relationship inference. The generated SQL, CSV and replayable ZIP use the same explicit limit.

## Ask your data with local AI

Optional local Ollama integration translates a question into a schema-validated aggregate plan and deterministic SQL. Only table/column metadata and the question go to the model, not CSV rows; execution requires a separate user action. The current assistant supports single-table aggregates, typed filters and grouping. Review every proposed query for semantic accuracy.

![Actual local assistant workflow](docs/assistant.png)

[Setup, evidence and limitations](docs/assistant.md) | [GIF](docs/assistant.gif) | [MP4](docs/assistant.mp4)
