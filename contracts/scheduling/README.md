# Scheduler monitoring contract 1.0

Phase 14 authorizes in-process APScheduler 3.x scheduling inside extractor and transformer only. Existing one-shot commands remain default application behavior; Compose command is `--scheduled`. Environment enable flags affect scheduled mode only. No database schema or permissions change is planned.

## Shared operational files

Dedicated named volume `scheduler_status` mounted read-write at `/data/scheduler-status` in ETL services and read-only in analytics-api. Never mount it in dashboard. Each writer owns `<service>.json`, atomically replaced (temporary sibling, flush/fsync, replace), maximum 50 recent executions; no raw paths, credentials, exception text or source bodies. API bounds file size at 1 MiB and validates DTOs. Missing/bad files are UNAVAILABLE. UTC RFC3339 timestamps; null is unknown. Heartbeat every 10 seconds, stale after 90 seconds. Operational failure is separate from scheduler liveness. Health requires enabled scheduler initialized/running with fresh heartbeat, or explicitly disabled live monitoring process. Unexpected scheduler termination fails health. Long jobs retain independent heartbeat.

Top-level JSON: schema_version="1.0", service (extractor|transformer), enabled bool, scheduler_running bool, timezone string, heartbeat_at timestamp, status (IDLE|RUNNING|PENDING|FAILED|PARTIAL|SKIPPED|COMPLETED|UNCHANGED|DISABLED|STOPPED|REVIEW_REQUIRED), pending_work bool|null, last_started_at, last_completed_at, last_success_at, next_run_at timestamps|null, duration_ms number|null, last_error sanitized code|null, consecutive_failures int, jobs list, history list. Preserve bounded prior history/last-success evidence across restart; do not treat stale heartbeat as fresh until initialized.

Job fields: id (huggingface|sec|nvidia|silver|gold), enabled bool, cron string|null, dependent_on string|null, next_run_at, last_started_at, last_completed_at, last_success_at, duration_ms, status, last_error, consecutive_failures, latest_source_at string|null (source civil date or timestamp), last_changed_at timestamp|null. Include nullable fields even before first execution. Gold is dependent on silver, not an independent cron.

History fields: execution_id string, trigger (startup|scheduled|retry), started_at, completed_at, status, duration_ms, sources list, counts object with integer counters, error_code nullable. No-work polls update heartbeat/status but do not append execution history or MongoDB audit records. Legitimate extraction creates normal immutable manifests. Prior failures remain durable in bounded status history and existing manifests/audits.

## Configuration and coordination

SCHEDULER_TIMEZONE=Europe/Madrid. EXTRACTOR_SCHEDULER_ENABLED=true, EXTRACTOR_RUN_ON_STARTUP=true, EXTRACTOR_HUGGINGFACE_CRON="0 8 * * *", EXTRACTOR_SEC_CRON="*/30 * * * *", EXTRACTOR_NVIDIA_CRON="*/30 * * * *"; EXTRACTOR_<SOURCE>_ENABLED=true. TRANSFORMER_SCHEDULER_ENABLED=true, TRANSFORMER_RUN_ON_STARTUP=true, TRANSFORMER_CRON="*/5 * * * *". SCHEDULER_STATUS_ROOT=/data/scheduler-status. TRANSFORMATION_VERSION=1.0.0, CALCULATION_VERSION=1.0.0. Validate all settings without logging environment values.

Use five-field cron, timezone-aware triggers, coalesce=true, max_instances=1 and bounded misfire grace. Cold restart performs at most one enabled startup check, not historical replay. DST uses wall-clock cron: nonexistent times may skip, repeated times may run twice; idempotency remains authoritative. Daily 08:00 avoids transition hours.

Extractor queues/coalesces due sources into a bounded source set. Existing Bronze lock coordinates manual execution; lock contention retains pending sources for bounded retry, never discards them. Independent heartbeat and graceful SIGTERM finish active work or leave safe existing publication boundaries. Transformer retains existing shared writer lock; detects work from manifests, completed ledger identities/version, recovery/dirty state and Gold readiness/version. Manual-review state blocks automation. No-work must not call audit-producing Silver coordinator. No fixed wait for extraction; next scheduled discovery handles newly finalized manifests.

## API

GET /api/v1/pipeline/schedules returns standard envelope with data list of two typed scheduler objects. GET /api/v1/pipeline/schedules/{service} returns one. Monitoring must work without MongoDB availability; metadata generation fields may be null. Add API-derived health HEALTHY|STALE|UNAVAILABLE|DISABLED, validated timestamps, never blindly expose untrusted arbitrary status-file fields. Existing endpoints remain compatible. Dashboard refresh is read-only and uses a 30-second fragment on Data Pipeline page only.

Transformer also publishes last_checked_at and last_trigger (startup|scheduled|retry|null) for actual poll evidence independently of heartbeat. No-work polls update last start/completion/duration, but preserve last successful processing and do not append history.
