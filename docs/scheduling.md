# Automatic ETL scheduling

Phase 14 adds APScheduler 3.x inside the two existing Python ETL services. No additional application container, host cron, Docker socket, broker or orchestration platform is used. One-shot application defaults are preserved; Compose supplies `--scheduled`.

## Start, stop and inspect

```sh
docker compose up -d --build
docker compose ps
docker compose logs --tail=100 extractor transformer
curl -fsS http://localhost:8000/api/v1/pipeline/schedules
# Stop without removing containers, data or volumes:
docker compose stop
# Restart the platform; configured startup checks run again:
docker compose up -d
```

Never use `down -v` on the development project. Existing local `.env` values and credentials are preserved. Missing new variables use application/Compose defaults. Dashboard: http://localhost:8501; Swagger: http://localhost:8000/docs.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| SCHEDULER_TIMEZONE | Europe/Madrid | Wall-clock cron timezone |
| EXTRACTOR_SCHEDULER_ENABLED | true | Enable extractor scheduled mode |
| EXTRACTOR_RUN_ON_STARTUP | true | One startup extraction of enabled sources |
| EXTRACTOR_HUGGINGFACE_CRON | `0 8 * * *` | Daily market snapshot check at 08:00 |
| EXTRACTOR_SEC_CRON | `*/30 * * * *` | SEC check every half hour |
| EXTRACTOR_NVIDIA_CRON | `*/30 * * * *` | Newsroom check every half hour |
| EXTRACTOR_HUGGINGFACE_ENABLED / EXTRACTOR_SEC_ENABLED / EXTRACTOR_NVIDIA_ENABLED | true | Independent source scheduling |
| TRANSFORMER_SCHEDULER_ENABLED | true | Enable transformer scheduled mode |
| TRANSFORMER_RUN_ON_STARTUP | true | One startup pending-work check |
| TRANSFORMER_CRON | `*/5 * * * *` | Pending-work check every five minutes |
| TRANSFORMATION_VERSION / CALCULATION_VERSION | 1.0.0 | Controlled processing versions |

For example, set `EXTRACTOR_HUGGINGFACE_CRON=0 9 * * 1-5` to check at 09:00 on weekdays, or `EXTRACTOR_SEC_ENABLED=false` to disable SEC scheduling. Recreate affected services after configuration changes. Do not print expanded Compose configuration: it contains local credentials; use `docker compose config --quiet`.

## Execution and coordination

Extractor cron triggers enqueue a bounded set of source identities. Sources due together share existing orchestration; its Bronze lock coordinates scheduled and manual runs. Lock contention retains queued work for retry. Source failure does not stop future scheduling. Original adapters, HTTP safeguards, immutable snapshots, deduplication and final manifests remain authoritative.

Transformer discovers finalized manifests under the existing read-only Bronze mount. Processing identity is source/checksum/transformation version, not extraction status. Completed/UNCHANGED references are eligible when downstream processing is incomplete. Under the shared writer lock it checks review/recovery state and pending work. Genuine no-work checks update monitoring without inserting MongoDB executions, rewriting Silver or rebuilding Gold. Gold-only pending work does not run an unnecessary Silver pass.

Dirty Silver replays its persisted plan; automatic processing cannot clear manual-review conditions. Gold uses existing isolated generations and conditional atomic publication. Failed work retains recovery state and the previous valid generation. Missing initialization requires normal administrative reconciliation, never elevated scheduler credentials.

No dependency on a fixed extraction delay exists. Empty Bronze waits for a future finalized manifest. MongoDB unavailability is a retryable operational failure, not a reason to crash the scheduler. Analytics liveness remains separate from dataset readiness; no publication is an explicit unavailable dataset.

## Monitoring and bounded persistence

A dedicated `scheduler_status` named volume contains one atomic bounded status document per scheduler. ETL writers mount it read-write; API mounts read-only; dashboard has no filesystem access. Each status retains at most 50 recent executions plus per-job last-success/change information. No-work heartbeats do not grow execution history. Original extraction manifests and database audits retain their existing non-destructive history policy.

The API exposes `/api/v1/pipeline/schedules` and `/api/v1/pipeline/schedules/{extractor|transformer}` without requiring MongoDB. It validates file size/schema, sanitizes errors and reports missing, stale, disabled or healthy schedulers. Heartbeat freshness proves scheduling liveness separately from job success. A healthy scheduler can report a failed source. A successful unchanged check does not imply fresh provider data.

Status timestamps are UTC; configured timezone labels explain cron interpretation. Source latest-record dates are separate from last successful check and last detected change. Full historical source completeness is not asserted. See [shared monitoring contract](../contracts/scheduling/README.md).

## Manual operation

```sh
docker compose run --rm extractor --source all
docker compose run --rm extractor --source huggingface
docker compose run --rm extractor --source sec
docker compose run --rm extractor --source nvidia
docker compose run --rm transformer --stage silver
docker compose run --rm transformer --stage gold
docker compose run --rm transformer --stage all
docker compose run --rm transformer --stage all --dry-run
```

Manual commands use existing storage/writer locks. A busy manual invocation exits clearly; scheduled work is retained for a later attempt. Dashboard Refresh data only refreshes REST reads, never starts ETL.

## Sleep, shutdown and troubleshooting

Scheduling runs only while Docker and the laptop are active. Restart performs at most one startup check; coalescing prevents replaying hundreds of missed intervals. Cron follows wall-clock timezone rules: nonexistent DST times may skip and repeated times may fire twice. Daily 08:00 avoids transition hours; immutable content deduplication and processing identities protect repeated checks.

Graceful shutdown stops accepting work and permits active processing to finish within Compose's grace period. Forced interruption remains safe through original atomic manifests, dirty-state recovery and Gold publication boundaries. An unfinished run is not advertised as successful.

For stale monitoring inspect scheduler health/logs, Docker availability and volume mounts. For source failures inspect sanitized source status and verify private SEC identification locally. For pending transformation inspect readiness/review flags and processing versions. Do not delete data or clear dirty/review flags to force publication. For API outages use `/health` and `/ready` separately. Source availability/freshness, backup/retention and production high availability remain external limitations.

Reference: APScheduler's [coalescing and concurrency guide](https://apscheduler.readthedocs.io/en/3.x/userguide.html) and [cron DST semantics](https://apscheduler.readthedocs.io/en/3.x/modules/triggers/cron.html).
