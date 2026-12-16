# NVDA Intelligence REST contract v1

Approved implementation scope: FastAPI backend and REST-only Streamlit frontend, developed concurrently. Existing MongoDB physical contract 1.2 and Gold calculation version 1.0.0 remain unchanged.

## Transport and consistency

API title: NVDA Intelligence Analytics API. Base /api/v1. Every v1 success returns `{data: ..., meta: {...}}`; list endpoints additionally return `pagination: {page, page_size, total, total_pages}`. meta includes generation_id (nullable only for operational/metadata responses), calculation_version, transformation_version, latest_session, generated_at (UTC ISO timestamp), warnings (array of strings). Fields unavailable in source/control are null, never invented zero. Ratios remain unrounded numbers, dates YYYY-MM-DD and instants ISO UTC.

All related analytical requests accept optional generation_id. Resolve pipeline-state once per request and pin both Gold queries to that generation. If a supplied generation differs from active, return HTTP409 GENERATION_CHANGED; dashboard clears generation-keyed cache and refreshes metadata. Never expose unpublished generations. Keep serving the captured published generation with warnings if Silver is dirty/recovering or a refresh is pending; never read mixed generations. MongoDB unavailable =>503 DATABASE_UNAVAILABLE; missing publication =>503 GOLD_NOT_PUBLISHED for analytical endpoints. Errors: `{error:{code,message,details:[]}}`, sanitized. Invalid filters =>422 INVALID_REQUEST; event not found=>404 NOT_FOUND.

List filters: start/end inclusive effective/session dates (optional; ISO and start<=end), page>=1 default1, page_size1..2000 default100. Stable ascending market session; events descending event_at then event_source/event_id; reactions descending event_at then event_source/event_id/window_id. source optional sec|nvidia; event_type optional normalized string; q optional literal case-insensitive bounded search max200 characters (never raw Mongo expression); window optional1D|3D|5D, status optional READY|PENDING_PRICES|MISSING_REFERENCE|INVALID_SOURCE|UNMAPPABLE|QUALITY_BLOCKED. Paginate after filtering; empty results return200 lists. Default symbol NVDA only.

## Endpoint data schemas (minimum agreed slice contract)

| GET path | data |
| --- | --- |
| /health | unwrapped `{status:"ok"}`; process liveness |
| /ready | unwrapped `{status:"ready"}`; DB + published generation readiness, else503 structured error |
| /api/v1/metadata | `{application_name, symbol, company_name, market_start, market_end, event_start, event_end, sources:[...], event_types:[...], reaction_windows:["1D","3D","5D"], coverage:{...}, csv_export_allowed:false}`; source list string values |
| /api/v1/overview | `{latest: MarketRow|null, market_summary: MarketSummary, counts:{market_sessions,eligible_events,reactions,completed_reactions,pending_reactions}, recent_announcements:[Event],recent_sec_events:[Event],best_reactions:[Reaction],worst_reactions:[Reaction],coverage:{...}}` |
| /api/v1/market/history | `[MarketRow]` + pagination; start/end |
| /api/v1/market/summary | MarketSummary; start/end |
| /api/v1/events | `[Event]` + pagination; start/end/source/event_type/q |
| /api/v1/events/{source}/{event_id} | Event with `reactions:[Reaction]`; preserve opaque event_id, URL encode it |
| /api/v1/reactions | `[Reaction]` + pagination; start/end/source/event_type/q/window/status/event_id |
| /api/v1/reactions/summary | `{total,completed_count,pending_count,positive_count,negative_count,zero_count,mean_return,by_source:[{source,count,mean_return}],best:[Reaction],worst:[Reaction]}` same filters |
| /api/v1/pipeline/status | sanitized pipeline keys active_gold_generation,active_silver_generation,active_transformation_version,active_calculation_version,silver_dirty,gold_refresh_pending,recovery_execution_id,review_required,silver_revision,updated_at |
| /api/v1/pipeline/executions | `[Execution]` + pagination, newest started_at then execution_id |
| /api/v1/pipeline/metrics | `{bronze_records,silver_records,gold_documents,record_reduction_ratio,unique_processed_snapshots,completed_reactions,pending_reactions,sources:[{source,bronze_records,silver_records,rejected_records,extracted_at,coverage}],count_basis,limitations:[...]}` |

MarketRow: session, symbol, open/high/low/close/adjusted_close, volume, adjustment_provenance, adjusted_return, return5_adjusted, return20_adjusted, sma5_adjusted,sma20_adjusted,sma60_adjusted,volatility20,volume_change,average_volume20,intraday_range, sec and announcements observed counts/coverage. Preserve supplied fields; JSON projection must omit internal raw locators. MarketSummary: sessions, start,end,period_return,highest_price,lowest_price,average_volume,best_daily_return,worst_daily_return,positive_sessions,negative_sessions. Period return uses first/last selected adjusted close; extrema use raw high/low. No frontend metric recomputation.

Event: event_source,event_id,event_type,event_title(nullable),event_at,anchor_session,timing_bucket,source_modified_at(nullable),source_url(nullable),windows:[1D/3D/5D]. Deduplicate Gold reaction rows by source+event_id. This list contains reaction-eligible source events, not all SEC filings; do not imply cross-source causal deduplication. No Silver access. SEC archive index links may be safely derived from CIK/accession; NVIDIA URL unavailable in Gold => null, no guessed links.

Reaction: event fields plus window_id,base_session,end_session,base_adjusted_close,end_adjusted_close,adjusted_return,status,missing_reason,quality_flags,causal_attribution=false. Null pending returns remain null. Execution: execution_id,stage,status,started_at,completed_at,duration_ms,transformation_version,calculation_version,planned_count,succeeded_count,failed_count,skipped_count. Exclude raw error strings/paths and source payloads.

## Operational counts without permission expansion

Use existing dashboard read-only user: Gold + etl_batches + etl_processed_files only. No Silver reads or etl_errors. Bronze rows can be derived from unique completed snapshot ledgers, with source/version scope explicit. For Silver count, use published Gold execution summary effective_event_counts plus daily_count, including unmapped source events where recorded; label as published-generation Silver input counts, not current live collection counts. Return null if reliable evidence is absent. Never sum cumulative writes across snapshots as current Silver count. count_basis and limitations must explain provenance. Analytical reduction compares business-row cardinality, never physical bytes. No new DB privilege or mutation is needed.

## Frontend integration

ANALYTICS_API_BASE_URL=http://analytics-api:8000/api/v1. Dashboard HTTP client owns bounded retries/timeouts and generation-aware caching. Capture metadata generation, pin requests, handle409 by safe metadata refresh. No production mock fallback, PyMongo, database credentials, Bronze mount or metric recalculation. Date presets anchor to metadata.market_end. Separate raw candlesticks from adjusted-close/SMA chart. CSV export stays disabled because redistribution permissions are not established in repository evidence; state this clearly.

Backend exports generated OpenAPI to its service build workspace for main to copy into contracts/analytics-api/openapi.json. Main owns contract revisions; coordinate any added/changed keys with dashboard and QA before using them.

## Phase 14 scheduling monitoring

`GET /api/v1/pipeline/schedules` returns a typed list of extractor and transformer status; `/api/v1/pipeline/schedules/{service}` returns one. Both retain the standard envelope and work independently of database connectivity. Metadata generation fields are null because these operational files are not Gold-generation snapshots. Files are read-only, bounded to 1 MiB, validated and filtered through explicit DTOs. Missing/bad status is UNAVAILABLE; heartbeat older than 90 seconds is STALE; an explicitly disabled live monitor is DISABLED. Successful execution and provider freshness remain separate.

UTC-aware response timestamps are normalized to UTC. The source latest record may be a civil date. Gold is a dependent stage, not a separate cron job. `last_checked_at` and `last_trigger` distinguish real transformer polling from heartbeat-only updates. No write or execution endpoints are introduced. See [monitoring contract](../scheduling/README.md).
