# Bronze extraction contract 1.0

Approved implementation boundary for this task: original source bytes on the host filesystem, no database or business transformations. JSON schemas in this directory define the shared metadata and manifest interface. All times are UTC RFC3339 with Z. Paths are POSIX relative to the Bronze root and must resolve inside it (including symlink checks).

## Sources and validation

- huggingface: https://huggingface.co/datasets/AmirTrader/YahooFinance/resolve/main/data/daily/NVDA.parquet — validate readable Parquet, required date/open/high/low/close/adj_close/volume columns, schema, row count and date bounds without rewriting.
- sec: https://data.sec.gov/submissions/CIK0001045810.json — identifying SEC_USER_AGENT required before any request; reject missing/placeholder contacts. Validate object, NVIDIA CIK 1045810 (zero padded string accepted), filings.recent and aligned arrays accessionNumber, filingDate, reportDate, acceptanceDateTime, act, form, fileNumber, filmNumber, items, size, isXBRL, isInlineXBRL, primaryDocument, primaryDocDescription. Count accessionNumber; dates from filingDate. Main submissions JSON only. Serial requests, minimum 0.2-second SEC request spacing including retries, Retry-After honored.
- nvidia: https://nvidianews.nvidia.com/cats/press_release.xml — safe XML parser (no entity expansion), RSS 2.0/channel/items; inspect title/link/guid/pubDate and record missing-field diagnostics. Count all items; date bounds from parseable pubDate, report missing/invalid dates. No historical crawling.

## Execution interface

Python module: `python -m extractor.main --source {all,huggingface,sec,nvidia}` (default all). Config from environment: BRONZE_ROOT (default /data/bronze), SEC_USER_AGENT (no default), HTTP_CONNECT_TIMEOUT=10, HTTP_READ_TIMEOUT=60, HTTP_MAX_RETRIES=3 (retries after first attempt), HTTP_BACKOFF_SECONDS=1, HTTP_MAX_RETRY_DELAY=120, MAX_DOWNLOAD_BYTES=268435456. Retry-After exceeding the configured delay budget fails rather than retrying early. HTTPS only, verification enabled; redirects supported without persisting signed URLs. Request identity encoding where practical; never reserialize downloaded payloads. Runtime dependency environment and Docker image must contain no AI/ML dependencies.

Exit codes: 0 COMPLETED, 2 PARTIAL, 1 FAILED, 3 overlapping execution or fatal storage/configuration failure. A source-specific configuration problem (including SEC identity) is a source failure and must not stop other sources.

## Files and publication

`<source>/year=YYYY/month=MM/day=DD/NVDA_<UTC timestamp>_<batch UUID>.<extension>` and adjacent `<stem>.<extension>.metadata.json`. Use extraction date, not source date. One source result per requested source, in request order. Metadata status is always COMPLETED: it describes the immutable snapshot's original publication. UNCHANGED results reference that existing raw snapshot and sidecar, whose original batch_id is retained.

Take a nonblocking, process-scoped filesystem lock at the Bronze root before downloads. Lock releases on process exit. Download under a private temporary area on the same filesystem, hash and validate, then publish without overwriting existing snapshots. Verify existing snapshot bytes, metadata/hash/path and source validity before deduplicating. Corrupted snapshots are not reused or overwritten. Identical SHA-256 per source reuses a valid pair, preserving a new manifest for each execution. No business record deduplication.

Write `_manifests/<batch_id>.json` atomically only after all referenced successful raw/metadata pairs exist. Overall status: all successes/unchanged => COMPLETED; mixed => PARTIAL; all failed => FAILED. Consumer reads only final *.json manifests and processes successful results even in PARTIAL batches, deduplicating snapshot references. Ignore temporary/orphan files; a crash before final manifest publication is not a completed batch. Never infer availability at historical prediction time from download time. Final manifests are the publication boundary, not directory discovery.

Errors are allowlisted/sanitized descriptions, never raw exception strings containing URLs, headers, contacts or response bodies. Metadata source_url is the fixed approved URL. Include schema version 1.0 in both contracts. `validation` may hold schema/field diagnostics, but no raw texts or personal contact data.

## Test seam

Offline tests may inject HTTP transport/client and use temporary Bronze roots, but production URLs remain fixed approved HTTPS endpoints. Extractor owner must expose the exact injection API to QA before integration tests are finalized. Tests must validate schemas, bytes and SHA-256, failure isolation, retries, interrupted publication and lock behavior. Live and Docker tests are explicitly opt-in.
