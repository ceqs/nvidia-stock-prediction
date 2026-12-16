# Bronze extractor

Python 3.12 service with one-shot and scheduled modes preserving the original approved Parquet, JSON and XML files in filesystem Bronze. No MongoDB, AI/ML or transformation dependencies are included. APScheduler 3.11.3 provides in-process scheduling.

## Run from the repository root

```sh
docker compose build extractor
docker compose run --rm extractor --help
docker compose run --rm extractor --source all
docker compose run --rm extractor --source huggingface
docker compose run --rm extractor --source sec
docker compose run --rm extractor --source nvidia
```

The default is `--source all`. Compose bind-mounts `./data/bronze` at `/data/bronze`; files survive container removal. Supply a genuine organization/project and contact email through `SEC_USER_AGENT` in an ignored local `.env` or shell environment before a live SEC request. No default contact is invented. Missing/malformed/obvious placeholder identity produces a failed SEC result without a request; the other sources continue. Syntactic validation cannot prove mailbox ownership or deliverability.

Exit codes: **0** all sources completed/unchanged; **1** all requested sources failed; **2** partial success; **3** overlapping process, invalid global configuration, interrupted execution, or fatal storage error. Standard argument parsing errors also return 2. A lock rejection/fatal interruption does not publish an incomplete manifest.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `BRONZE_ROOT` | `/data/bronze` | Filesystem root |
| `SEC_USER_AGENT` | unset | Genuine identifying organization/project and email |
| `HTTP_CONNECT_TIMEOUT` | `10` | Connection timeout seconds |
| `HTTP_READ_TIMEOUT` | `60` | Read timeout seconds |
| `HTTP_MAX_RETRIES` | `3` | Retries after initial attempt, maximum 10 |
| `HTTP_BACKOFF_SECONDS` | `1` | Exponential retry base |
| `HTTP_MAX_RETRY_DELAY` | `120` | Maximum wait budget; larger Retry-After fails without an early retry |
| `MAX_DOWNLOAD_BYTES` | `268435456` | Maximum per-response bytes |

HTTPS verification is enabled. Redirects are followed only after checking HTTPS, with at most ten hops. SEC redirects must remain on `data.sec.gov`; its identifying header is never forwarded to another host. SEC requests are serial with at least 0.2 seconds of sleep before each request, including redirects/retries. Transient status codes 408, 429, 500, 502, 503 and 504 and connection/read failures receive bounded retries. Retry-After delta seconds and HTTP dates are supported.

Requests advertise `Accept-Encoding: identity`; unexpectedly encoded bodies are rejected rather than silently transformed. The downloaded entity bytes are streamed, hashed, reread to verify size/checksum, validated read-only, and never reformatted or reserialized. Error logs deliberately omit request headers, response bodies, redirect URLs and raw exception text.

## Sources

- **Hugging Face:** fixed AmirTrader/YahooFinance NVDA daily Parquet URL. DuckDB checks required columns, scans all columns for decoding errors, and records schema, count and date bounds. This is a third-party snapshot, not an assurance of current or comprehensive market coverage.
- **SEC:** fixed NVIDIA main submissions JSON, CIK 0001045810. Validate CIK and required aligned `filings.recent` arrays; count accessions and record filing-date bounds. Does not follow older submissions index files or retrieve individual filings.
- **NVIDIA:** fixed press release RSS 2.0 endpoint. DefusedXML forbids DTD/entities/external resolution. Inspect channel/items, title/link/guid/pubDate; record count, parseable UTC publication bounds and missing/invalid-field diagnostics. Missing optional item values are reported, not manufactured. Feed retention limits historical coverage; no HTML crawling.

## Storage and consumer contract

See [shared contract 1.0](../../contracts/bronze/README.md) and its JSON schemas. Snapshots are partitioned by UTC extraction year/month/day and use a timestamp plus batch UUID. Each has a separate `.metadata.json` sidecar. A nonblocking process-scoped `flock` prevents overlapping writers to the same root.

Temporary files live under `.tmp` on the same filesystem. Publication uses atomic no-overwrite hard links followed by directory fsync. This requires a local filesystem supporting POSIX file locking and hard links (the tested Docker Desktop bind mount does). Filesystem backups and protection from manual edits are host responsibilities; immutability is enforced by extractor write behavior, not by a storage appliance.

Only finalized `_manifests/*.json` files are completion boundaries. Consumers must not discover data by globbing raw directories: a killed process or storage failure may leave an unreferenced raw file or temporary file. Such files are never advertised as successful. The extractor removes its own temporary file on normal failure or interruption; it deliberately does not delete crash leftovers or user data automatically. An OS process exit releases the lock even though its lock file remains.

A matching download becomes `UNCHANGED` only when a prior final manifest references a source-valid raw file and schema-compatible sidecar whose size, checksum and counts still agree. Corrupt old snapshots are preserved and ignored; a new valid pair is published. Unchanged runs add manifests and reuse the original raw file and metadata, retaining the original metadata batch ID. This is byte-level snapshot deduplication, not business-record deduplication. Reuse currently scans prior manifests; a large archive may later justify a separately reviewed index.

## Local and offline tests

```sh
cd services/extractor
uv sync --frozen --group dev --python 3.12
uv run --frozen pytest tests ../../tests/integration -q
```

`uv.lock` is the reproducibility input included in the approved local Bronze baseline. Python and dependencies live in an isolated project environment; global Python packages are not changed. The Dockerfile uses a versioned uv image and native multiarchitecture Python 3.12 slim base. Image tags are versioned but not digest-pinned.

Unit fixtures are synthesized locally. HTTP is mocked; SEC fixture identity is injected or validation is patched only inside offline tests. No fixture contact is sent to SEC. Live endpoint and Docker persistence checks are separate from offline tests and coordinated at repository level.

Integration injection API:

```python
settings = Settings(bronze_root=temporary_root, max_retries=0)
client = httpx.Client(transport=httpx.MockTransport(handler))
manifest = ExtractionCoordinator(settings, client=client, sleep=lambda seconds: None).run(["nvidia"])
```

Caller-supplied clients remain caller-owned. Production URLs are fixed constants, not environment overrides. `BronzeStorage.publish_file`, `publish_json` and `execution_lock` are the publication and concurrency test seams.

## Automatic scheduling

`python -m extractor.main --scheduled` runs independent wall-clock source schedules.
The existing `--source` commands remain one-shot and ignore scheduler enable flags.
Compose selects scheduled mode; this service does not start transformation.

| Variable | Default |
| --- | --- |
| `EXTRACTOR_SCHEDULER_ENABLED` | `true` |
| `EXTRACTOR_RUN_ON_STARTUP` | `true` |
| `SCHEDULER_TIMEZONE` | `Europe/Madrid` |
| `EXTRACTOR_HUGGINGFACE_CRON` | `0 8 * * *` |
| `EXTRACTOR_SEC_CRON` | `*/30 * * * *` |
| `EXTRACTOR_NVIDIA_CRON` | `*/30 * * * *` |
| `EXTRACTOR_HUGGINGFACE_ENABLED` | `true` |
| `EXTRACTOR_SEC_ENABLED` | `true` |
| `EXTRACTOR_NVIDIA_ENABLED` | `true` |
| `SCHEDULER_STATUS_ROOT` | `/data/scheduler-status` |

Booleans accept `true` or `false`. All five-field cron expressions and the IANA
timezone are validated at startup. Cron day-of-week numbers follow APScheduler:
Monday is 0; names such as `mon` avoid ambiguity. Daily 08:00 runs in Madrid local
time, including seasonal UTC offset changes. Transition-hour cron schedules can
skip nonexistent wall times or run twice at repeated times. Existing byte-level
idempotency remains authoritative.

Cron callbacks enqueue a bounded set of source names. One worker drains all due
sources as a single existing coordinator batch. Sources becoming due while a
batch runs remain pending. A manual process holding the Bronze lock postpones
scheduled work with ten-second retries; it never loses pending sources or creates
failure manifests solely for contention. Provider failures receive existing HTTP
retries and are retried at the next source schedule. Per-job coalescing, one maximum
callback instance and a one-hour misfire grace prevent historical replay storms.
Cold restart performs at most one enabled startup check and resumes recorded
pending work. It does not reconstruct every missed interval while offline.

SIGTERM/SIGINT stops new dispatches and finishes active work, continuing heartbeats.
The orchestrator's stop grace period should allow bounded HTTP retries to finish;
a forced kill can leave unreferenced files, which the existing Bronze publication
contract safely excludes. No existing data is deleted. A laptop must remain awake
with Docker running for schedules to execute.

Atomic `extractor.json` on the separate operational volume follows
[monitoring contract 1.0](../../contracts/scheduling/README.md). It retains at most
50 execution summaries and persists prior success/failure evidence across restarts.
Heartbeats are independent of downloads and occur at least every ten seconds;
execution transitions also persist immediately. Source durations represent the
containing batch duration, since the existing manifest does not report individual
attempt durations. Source freshness comes from the successful snapshot sidecar;
a successful unchanged download never advances its source date or last-change time.
A separate scheduler ownership lock prevents multiple monitoring writers.

Health command: `python -m extractor.scheduler --healthcheck`. A fresh heartbeat
(within 90 seconds) and running initialized scheduler are required. Provider failure
is an execution failure, not a liveness failure. Explicitly disabled scheduled mode
keeps a live heartbeat with `DISABLED` status. Missing, stale, malformed and stopped
status fail health. Monitoring files contain only sanitized error codes.

Tests may inject an existing `ExtractionCoordinator` using mocked HTTP into
`ExtractorScheduler(config, coordinator, clock=...)`. `enqueue`, `dispatch`,
`execute`, `heartbeat` and `shutdown` expose deterministic lifecycle seams; tests can
reschedule registered APScheduler jobs to short intervals in isolated storage.
