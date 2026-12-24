# Local AI-assisted analysis

Fieldwork can turn a natural-language question into a bounded, inspectable aggregate query. It sends only the question and dataset table/column names and declared types to the existing local Ollama endpoint on 127.0.0.1:11434, without proxy or redirect support. No CSV cells are included in the automatically constructed prompt. Users should avoid putting confidential values in the question; the local model service may retain its own logs. No cloud API is used by this feature.

## Try it

Start Ollama locally with qwen2.5-coder:7b installed. Run Fieldwork as usual:

    python -m fieldwork.server

Open http://127.0.0.1:8780, import a CSV with numeric inference enabled, or load the sample. Expand Ask your data / local AI, enter a question, and draft an analysis. Inspect the generated plan and SQL; select Run query to execute it. You can then use the existing chart, CSV, and replayable ZIP export.

The model cannot submit arbitrary SQL. Its seven-field JSON plan is strictly checked against the actual schema and a deterministic query compiler. Only known tables/columns, five aggregate functions, at most four typed filters and at most 100 result groups are accepted. Identifiers and literals are escaped separately. SQLite query-only mode and the existing authorizer and execution budgets remain in effect. A malformed plan is rejected. The proposal never executes automatically.

## Recorded verification

The local Qwen model proposed a grouped sum of solar_kwh by site_id from the fabricated sample. The real browser test verified that the result remained unchanged until Run query was selected; the resulting four rows matched the precomputed expected values. A Turkish question asking for the same grouped sum was also checked through the local Python API. This is a functional smoke test, not general multilingual or semantic accuracy validation.

![Actual assistant workflow](assistant.png)

[Recorded evidence](assistant-evidence.json) | [GIF](assistant.gif) | [MP4](assistant.mp4)

    python -m unittest discover -s tests -v
    node --test tests/explore.test.cjs
    python tools/test_assistant_browser.py

The browser test requires installed Chrome, Playwright, FFmpeg, and the local model. No real personal/business dataset was used. The model may misunderstand the question even when a plan is structurally valid. The user must review the proposed query; the assistant currently supports only single-table aggregates, not free-form joins, arbitrary calculations, or general-purpose analysis. The synchronous local server can be occupied while the model responds. It remains a single-user local research prototype, not an independently audited privacy or security product.
