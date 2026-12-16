# Bronze MVP validation — 2026-12-16

## Outcome

Implemented, tested and approved by the Product Owner. All requested Bronze acceptance criteria were met in this environment. No source was blocked in the original live checks. No application services beyond extractor were implemented. The original implementation run made no commits or pushes; the subsequently authorized closure creates the local baseline and still does not authorize downstream implementation or a remote push.

## Architecture and ownership

Python 3.12 one-shot extractor with httpx, DuckDB and defusedxml; frozen uv.lock. Filesystem Bronze is ./data/bronze mounted at /data/bronze. Shared contract 1.0 uses immutable original bytes, SHA-256 sidecars and atomic final manifests. Per-root process lock, bounded HTTP retries, independent source failures and validated snapshot reuse. Metadata/manifest dictionaries follow repository JSON schemas without adding a separate runtime model framework.

Native custom agent extractor: /root/bronze_extractor; owned services/extractor including unit tests, Dockerfile and locked dependencies. Native qa: /root/bronze_qa; owned tests/integration and tests/e2e, independent review and regression tests. Main owned architecture, root docs/configuration/contracts/Compose and final acceptance. No sentiment or ML agent invoked. All seven existing development agent configurations retained and updated for the approved scope.

## Build and tests

- docker compose build extractor: final build succeeded on native linux/arm64. Image ID sha256:3039d773df29529140a31847cb7ace1aef4dda9152bf139e2a3904b0414c01e0. Python image resolved to Python 3.12.16; local isolated test interpreter is 3.12.10. uv Docker version 0.6.16. Runtime lock: httpx 0.28.1, DuckDB 1.5.6, defusedxml 0.7.1. No AI/ML dependencies.
- Main final offline run: 79 passed in 0.89 seconds (37 service unit tests, 42 independent integration tests).
- Final rebuilt-image Docker persistence test: 1 passed in 0.88 seconds; two actual removed containers, synthetic HTTP, real host bind mount, exact-byte/checksum checks and UNCHANGED reuse. This is separate from real-provider tests.
- CLI --help, --source all, each individual source, and default source selection succeeded.
- Actual negative Docker checks: no SEC identification + all => PARTIAL/exit 2; SEC alone => FAILED/exit 1. SEC request prevented; other sources continued in the partial test.
- Schema validation with Draft 2020-12 + FormatChecker passed for all three real sidecars and all seven manifests; independently reread raw sizes/hashes match.
- No Compose containers remain after --rm. Host files remain readable.
- Root Compose config validated without printing the SEC identity. Agent TOML and contract JSON parsed successfully. Ignore checks cover .env, raw data, environments and caches; retain .env.example and uv.lock. Supplied contact is absent from Git-visible candidate files, sidecars and manifests.

See [independent acceptance review](../tests/integration/acceptance-review.md) for all 20 requested scenarios and resolved defects. QA reproduced and extractor fixed invalid sidecar validation types, malformed extracted_at timestamps and SEC placeholder/email validation gaps.

## Real extraction results

First all-source batch: `a1a0dae7-876b-40fe-a595-908e39164554`; all HTTP 200, COMPLETED. Final independent repeats and default all-source run were UNCHANGED. Dates below describe available content only, not a historical completeness guarantee.

| Source | HTTP | Format | Bytes | Records | Minimum date | Maximum date | Output path relative to Bronze | SHA-256 | Execution status |
| --- | --- | --- | ---: | ---: | --- | --- | --- | --- | --- |
| huggingface | 200 | parquet | 90001 | 1758 | 2019-12-16 | 2026-12-14 | huggingface/year=2026/month=12/day=16/NVDA_20261216T125849Z_a1a0dae7-876b-40fe-a595-908e39164554.parquet | 3cc0a70405cc9ba223ed99224d1897044f7ccfaacb5a612fd9ba7f2c4941cac5 | COMPLETED; repeated UNCHANGED |
| sec | 200 | json | 160155 | 1003 | 2020-12-11 | 2026-12-14 | sec/year=2026/month=12/day=16/NVDA_20261216T125850Z_a1a0dae7-876b-40fe-a595-908e39164554.json | 12d25885a06980ee6790624db94d5076ae7ea01e266d306e958b354c2d8a4034 | COMPLETED; repeated UNCHANGED |
| nvidia | 200 | xml | 540796 | 20 | 2026-11-08T21:02:00Z | 2026-12-01T10:00:00Z | nvidia/year=2026/month=12/day=16/NVDA_20261216T125851Z_a1a0dae7-876b-40fe-a595-908e39164554.xml | c3abf617d9e1e86b4ba6683544d97519e8c679b41d779e83dec701ce52c39dd8 | COMPLETED; repeated UNCHANGED |

## Actual host files

Three raw snapshots total 790,952 bytes. Seven manifests preserve initial, repeated and intentional failure executions. Original raw/sidecar pairs were not rewritten.

```text
data/bronze/.extractor.lock
data/bronze/_manifests/0c1d3bec-dab1-4fba-807e-4d59e11b2321.json
data/bronze/_manifests/23632b56-4699-4d2b-a928-5cdf929cb546.json
data/bronze/_manifests/6bffd9b5-ff30-49ef-b752-3097ff24fbee.json
data/bronze/_manifests/a1a0dae7-876b-40fe-a595-908e39164554.json
data/bronze/_manifests/a3e4bd70-8a21-44c4-a3e7-7dc0c4ac35fe.json
data/bronze/_manifests/e24da447-5c7c-4927-9993-0154e7f62e22.json
data/bronze/_manifests/e42dd16e-8349-41ab-99e8-117b0c9afa41.json
data/bronze/huggingface/year=2026/month=12/day=16/NVDA_20261216T125849Z_a1a0dae7-876b-40fe-a595-908e39164554.parquet
data/bronze/huggingface/year=2026/month=12/day=16/NVDA_20261216T125849Z_a1a0dae7-876b-40fe-a595-908e39164554.parquet.metadata.json
data/bronze/nvidia/year=2026/month=12/day=16/NVDA_20261216T125851Z_a1a0dae7-876b-40fe-a595-908e39164554.xml
data/bronze/nvidia/year=2026/month=12/day=16/NVDA_20261216T125851Z_a1a0dae7-876b-40fe-a595-908e39164554.xml.metadata.json
data/bronze/sec/year=2026/month=12/day=16/NVDA_20261216T125850Z_a1a0dae7-876b-40fe-a595-908e39164554.json
data/bronze/sec/year=2026/month=12/day=16/NVDA_20261216T125850Z_a1a0dae7-876b-40fe-a595-908e39164554.json.metadata.json
```

The .tmp directory is empty after normal completion; .extractor.lock remains as an unlocked coordination file.

## Example original metadata

Exact first Hugging Face sidecar (source bytes are not embedded in this report):

```json
{
  "batch_id": "a1a0dae7-876b-40fe-a595-908e39164554",
  "extracted_at": "2026-12-16T12:58:49.839Z",
  "extraction_duration_ms": 1101,
  "extractor_version": "0.1.0",
  "file_path": "huggingface/year=2026/month=12/day=16/NVDA_20261216T125849Z_a1a0dae7-876b-40fe-a595-908e39164554.parquet",
  "file_size_bytes": 90001,
  "http_status": 200,
  "record_count": 1758,
  "schema_version": "1.0",
  "sha256": "3cc0a70405cc9ba223ed99224d1897044f7ccfaacb5a612fd9ba7f2c4941cac5",
  "source": "huggingface",
  "source_date_max": "2026-12-14",
  "source_date_min": "2019-12-16",
  "source_format": "parquet",
  "source_url": "https://huggingface.co/datasets/AmirTrader/YahooFinance/resolve/main/data/daily/NVDA.parquet",
  "status": "COMPLETED",
  "symbol": "NVDA",
  "validation": {
    "schema": {
      "adj_close": "DOUBLE",
      "close": "DOUBLE",
      "date": "VARCHAR",
      "high": "DOUBLE",
      "low": "DOUBLE",
      "open": "DOUBLE",
      "volume": "BIGINT"
    }
  }
}
```

## Example final batch manifest

Exact first all-source manifest:

```json
{
  "batch_id": "a1a0dae7-876b-40fe-a595-908e39164554",
  "completed_at": "2026-12-16T12:58:52.164Z",
  "requested_sources": [
    "huggingface",
    "sec",
    "nvidia"
  ],
  "schema_version": "1.0",
  "source_results": [
    {
      "error": null,
      "file_path": "huggingface/year=2026/month=12/day=16/NVDA_20261216T125849Z_a1a0dae7-876b-40fe-a595-908e39164554.parquet",
      "http_status": 200,
      "metadata_path": "huggingface/year=2026/month=12/day=16/NVDA_20261216T125849Z_a1a0dae7-876b-40fe-a595-908e39164554.parquet.metadata.json",
      "record_count": 1758,
      "source": "huggingface",
      "status": "COMPLETED"
    },
    {
      "error": null,
      "file_path": "sec/year=2026/month=12/day=16/NVDA_20261216T125850Z_a1a0dae7-876b-40fe-a595-908e39164554.json",
      "http_status": 200,
      "metadata_path": "sec/year=2026/month=12/day=16/NVDA_20261216T125850Z_a1a0dae7-876b-40fe-a595-908e39164554.json.metadata.json",
      "record_count": 1003,
      "source": "sec",
      "status": "COMPLETED"
    },
    {
      "error": null,
      "file_path": "nvidia/year=2026/month=12/day=16/NVDA_20261216T125851Z_a1a0dae7-876b-40fe-a595-908e39164554.xml",
      "http_status": 200,
      "metadata_path": "nvidia/year=2026/month=12/day=16/NVDA_20261216T125851Z_a1a0dae7-876b-40fe-a595-908e39164554.xml.metadata.json",
      "record_count": 20,
      "source": "nvidia",
      "status": "COMPLETED"
    }
  ],
  "started_at": "2026-12-16T12:58:49.816Z",
  "status": "COMPLETED"
}
```

## Idempotency and execution history

| Batch | Requested sources | Overall | Source statuses |
| --- | --- | --- | --- |
| a1a0dae7-876b-40fe-a595-908e39164554 | huggingface, sec, nvidia | COMPLETED | huggingface: COMPLETED, sec: COMPLETED, nvidia: COMPLETED |
| 23632b56-4699-4d2b-a928-5cdf929cb546 | huggingface | COMPLETED | huggingface: UNCHANGED |
| a3e4bd70-8a21-44c4-a3e7-7dc0c4ac35fe | sec | COMPLETED | sec: UNCHANGED |
| 6bffd9b5-ff30-49ef-b752-3097ff24fbee | nvidia | COMPLETED | nvidia: UNCHANGED |
| e42dd16e-8349-41ab-99e8-117b0c9afa41 | huggingface, sec, nvidia | COMPLETED | huggingface: UNCHANGED, sec: UNCHANGED, nvidia: UNCHANGED |
| e24da447-5c7c-4927-9993-0154e7f62e22 | huggingface, sec, nvidia | PARTIAL | huggingface: UNCHANGED, sec: FAILED, nvidia: UNCHANGED |
| 0c1d3bec-dab1-4fba-807e-4d59e11b2321 | sec | FAILED | sec: FAILED |

All UNCHANGED results reference the first valid raw file and sidecar, retaining the original metadata batch ID. No duplicate physical raw snapshots were created. PARTIAL and FAILED batches above are deliberate missing-identification acceptance tests, not provider outages.

## Reproduction

Run from repository root with Docker available. Existing local .env contains the genuine user-supplied SEC identification; preserve it. For a fresh checkout, copy .env.example only if .env is absent and fill your genuine identification. Never use placeholder contact details in a request.

```sh
docker compose build extractor
docker compose run --rm extractor --help
docker compose run --rm extractor --source all
docker compose run --rm extractor --source huggingface
docker compose run --rm extractor --source sec
docker compose run --rm extractor --source nvidia
docker compose run --rm extractor

uv sync --project services/extractor --frozen --group dev --python 3.12
uv run --project services/extractor --frozen pytest services/extractor/tests tests/integration -q
RUN_DOCKER_TESTS=1 uv run --project services/extractor --frozen pytest tests/e2e -q

# Deliberate negative tests; expect exits 2 and 1 respectively.
docker compose run --rm -e SEC_USER_AGENT= extractor --source all
docker compose run --rm -e SEC_USER_AGENT= extractor --source sec
```

## Limitations and deferred work

- RSS exposes only 20 current items; no historical scraping. SEC main JSON does not include every historical filing; no extra indexes/documents. Hugging Face coverage is a third-party snapshot, not an update service.
- Readability and structural validation do not establish financial data correctness, completeness or historical availability. Business cleaning belongs to later Silver.
- SEC validation checks syntax and recognized placeholders, not actual mailbox ownership/deliverability. Genuine identification came from the user.
- HTTP compression contrary to requested identity encoding is rejected; no silent reserialization. Max response size and retry budgets are configurable.
- Local POSIX locks/hard links are tested on this macOS Docker Desktop setup; other or distributed filesystems are unverified. Host permissions/backups protect against manual edits.
- Crash leftovers are ignored unless a final manifest references valid pairs; no automatic deletion/retention. Dedup scans prior manifests and may later require an index.
- uv.lock is included in the approved local Git baseline. Base image tags are not digest-pinned; a future approved reproducibility hardening can pin them.
- Transformer, Silver/Gold, MongoDB, dashboard, scheduling and AI/ML are not implemented. Future shared analytical contracts remain open.

## Original implementation Git status

Historical evidence before the approved closure: all repository inputs were initially untracked. The original implementation ended with this status (it is not the post-closure status):

```text
?? .codex/
?? .env.example
?? .gitignore
?? AGENTS.md
?? README.md
?? contracts/
?? docker-compose.yml
?? docs/
?? services/
?? tests/
```

Ignored .env, data/bronze, local .venv and caches are absent from this status. Existing files were retained; no user data deleted.

## Approved implementation closure — 2026-12-16

The Product Owner accepted Bronze and authorized a local baseline commit. Closure preserved the implementation and original extraction evidence above. No new live downloads occurred.

- Offline regression rerun: 79 passed in 0.79 seconds.
- Docker persistence rerun: 1 passed in 2.34 seconds, with synthetic HTTP in an isolated temporary bind mount.
- Docker Compose configuration and Draft 2020-12 contracts validated; existing sidecars and manifests passed schema/format checks.
- All 14 existing Bronze files retained identical SHA-256 values, including three raw files, three sidecars, seven manifests and the lock file. Raw sizes and hashes also match the sidecars.
- Reviewed 42 intended version-control files. Private SEC contact and secret-pattern scans passed. Committed documentation uses portable repository-relative paths; /data/bronze denotes the intentional container mount and /root/... above denotes historical agent execution identifiers, not personal filesystem paths.
- Ignore checks passed for local configuration, downloaded payloads/sidecars/manifests, temporary files, environments, caches, logs and representative credential paths. Synthetic fixtures remain included without overriding credential exclusions.

See project-status.md for baseline scope and Git history for the commit identifier. No push or downstream implementation is included in this closure.
