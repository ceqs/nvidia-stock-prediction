# Phase 14 scheduling validation — 2026-12-16

## Scope and method

Implemented automatic ETL inside the existing extractor and transformer, plus read-only API monitoring and Data Pipeline presentation. Exactly five application services remain. Existing API/dashboard changes were preserved. No database schema/index/permission changes, new providers, synthetic development records, deletion, commit, push or branch creation occurred.

## Delegation evidence

| Actual native type | Execution identifier | Scope |
| --- | --- | --- |
| extractor | /root/scheduler_extractor | Extraction cron/queue/lifecycle/monitoring/unit tests |
| transformer | /root/scheduler_transformer | Pending-work orchestration/recovery/health/ownership tests |
| mongodb | /root/scheduler_mongodb_review | Read-only contract/permissions/recovery review; no migration needed |
| qa | /root/scheduler_qa | Independent isolated scheduling/HTTP/integration validation |
| dashboard | /root/scheduler_dashboard | Approved Data Pipeline extension and fragment monitoring |

Main implemented analytics API monitoring because the newly configured analytics_api type is not exposed by the current native selector; no native invocation is claimed for that role. Main also owned shared contracts, Compose, configuration, integration, documentation and final acceptance. Work used batches within four runtime slots including main.

## Initial development baseline

All three original raw snapshots, three sidecars, seven manifests and the Bronze lock were hashed; ignored .env was also hashed without exposing contents. MongoDB was healthy; three persistent services were running. Active Gold was `gold:3528d7a7-1b16-411d-be9a-1052d34cd962`. Silver was clean, refresh false, review false, recovery null. No pending processing was present.

| Collection | Before | After startup and scheduled check |
| --- | ---: | ---: |
| silver_market_prices | 1758 | 1758 |
| silver_sec_filings | 1003 | 1003 |
| silver_announcements | 20 | 20 |
| gold_daily_summary | 1758 | 1758 |
| gold_market_reactions | 318 | 318 |
| etl_batches | 5 | 5 |
| etl_processed_files | 3 | 3 |
| etl_errors | 0 | 0 |

All eight canonical collection hashes and the complete pipeline-state document were unchanged after startup, a real cron check and a manual combined dry-run. Active and physical Gold counts remain 1758 + 318 = 2076; no generation was rebuilt. Counts are observed initial-dataset evidence, never application constants.

## Actual real-provider startup

Executed `docker compose up -d --build` with approved default schedules and existing genuine SEC identification. Build and startup succeeded. All five containers reached healthy status. No secrets were printed or changed.

Actual extraction batch: `7556d95a-4cca-4ac1-8f49-3c20c599f65f`, started **2026-12-16T16:03:14.899Z**, completed **16:03:16.593Z**. This was an automatic **startup** execution, not a cron firing or manual command.

| Source | HTTP | Downloaded bytes | Records | Result | Latest available source record |
| --- | ---: | ---: | ---: | --- | --- |
| Hugging Face | 200 | 90001 | 1758 | UNCHANGED | 2026-12-14 |
| SEC EDGAR | 200 | 160155 | 1003 | UNCHANGED | 2026-12-14 |
| NVIDIA Newsroom | 200 | 540796 | 20 | UNCHANGED | 2026-12-01T10:00:00Z |

The extraction manifest is COMPLETED because every requested source succeeded; scheduler status is UNCHANGED because no new bytes were found. Exactly one new immutable manifest was added, bringing the count to eight. All original 14 Bronze files and ignored .env retained their SHA-256. No duplicate raw payload or metadata sidecar was created.

The transformer startup poll began **16:03:14.292184Z** and completed **16:03:14.782187Z**, correctly SKIPPED. Extraction completed afterward; no fixed startup delay was used. The next actual five-minute cron poll began **16:05:00.002576Z** and completed **16:05:00.602693Z**, with `last_trigger=scheduled`, SKIPPED, pending false and no errors. This second poll verified the newly finalized unchanged manifest without database history growth. Next run was **16:10Z / 17:10 Europe/Madrid**. Extractor next half-hour jobs were **16:30Z / 17:30 Madrid**; next daily market job **2026-12-17T07:00Z / 08:00 Madrid**.

No new real data was available. Changed-data automation was demonstrated separately with isolated synthetic inputs, never presented as new development data.

## Automated acceptance

| Suite | Passing tests | Evidence |
| --- | ---: | --- |
| Extractor unit + Bronze integration + independent scheduling | 98 | Original extraction contracts, byte integrity and new scheduler cases |
| Transformer unit | 60 | Existing calculations plus work detection, recovery, ownership and dispatcher health |
| API unit + independent isolation | 60 | Typed monitoring, missing/stale/disabled/error handling, existing REST behavior |
| Dashboard unit/client/AppTest | 55 | Existing pages plus scheduling presentation and outage behavior |
| Existing isolated MongoDB/Bronze/Silver/Gold Docker regression | 93 | 271.54 seconds; test-owned resources only |
| Live read-only HTTP/deployment | 26 | Actual baseline-derived counts, authorization boundaries and extended endpoint set |
| New isolated scheduling Docker integration | 7 | 64.17 seconds; accelerated real scheduler callbacks and actual MongoDB/API |
| **Total** | **399** | No skipped tests counted as passing |

The prior 324-test coverage remains included. Additional focused reruns are not counted twice. One initial dashboard AppTest invocation lacked sandbox localhost network access and failed with API unavailable; rerunning with local network access passed. Browser refresh visibility was improved to show seconds rather than interpreting identical minute-formatted text as proof of failure.

Isolated scheduling tests exercise empty Bronze/database, partial extraction references, UNCHANGED unprocessed input, real interval callbacks, duplicate prevention, no-work no-audit behavior, interrupted Silver replay, failed Gold retry, writer lock/manual review, connection-outage recovery, and actual MongoDB container recreation. An actual isolated Uvicorn HTTP API observed successive scheduled generations with two then three synthetic market rows; the old generation was retained and API reads mutated no records. No accelerated request reached a real provider. Database outage was injected at the connection seam; it is not claimed as a development outage.

## HTTP and visual acceptance

Eighteen actual health/readiness/documentation/analytics/monitoring URLs returned HTTP 200, including both individual scheduler endpoints. The separate parameterized live suite verified authorization, readonly boundaries and derived counts. Monitoring works without MongoDB in isolation and returns explicit unavailable/stale states for invalid/missing evidence. OpenAPI is regenerated in both service and shared contracts.

Final visual evidence is stored under ignored `.tmp/scheduling-evidence/`. It includes Overview, Data Pipeline, scheduling status, source freshness and execution history at 1440×900 and 1280×800. Browser checks cover existing navigation, no horizontal page overflow, no Streamlit exceptions, no console errors and actual page-active 30-second refresh. See `browser-report.json` for the final measured results. Screenshots are local review artifacts, not tracked datasets.

## Reproduction

```sh
docker compose config --quiet
docker compose up -d --build
docker compose ps
curl -fsS http://localhost:8000/api/v1/pipeline/schedules
curl -fsS http://localhost:8000/api/v1/pipeline/status
docker compose logs --tail=100 extractor transformer
# Existing explicit arguments remain one-shot:
docker compose run --rm extractor --help
docker compose run --rm transformer --help
docker compose run --rm transformer --stage all --dry-run
# Stop safely without deleting volumes:
docker compose stop
```

```sh
services/extractor/.venv/bin/python -m pytest services/extractor/tests tests/integration/test_bronze_acceptance.py tests/integration/test_scheduling_acceptance.py -q
services/transformer/.venv/bin/python -m pytest services/transformer/tests -q
RUN_ANALYTICS_ISOLATED_TESTS=1 services/analytics-api/.venv/bin/python -m pytest services/analytics-api/tests tests/e2e/test_analytics_isolation.py -q
RUN_DASHBOARD_TESTS=1 RUN_DASHBOARD_APP_TESTS=1 services/dashboard/.venv/bin/python -m pytest services/dashboard/tests tests/e2e/test_dashboard_contract.py tests/e2e/test_dashboard_navigation.py -q
RUN_ANALYTICS_HTTP_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_analytics_http.py -q
RUN_MONGODB_TESTS=1 RUN_DOCKER_TESTS=1 RUN_SILVER_TESTS=1 RUN_GOLD_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_mongodb_infrastructure.py tests/e2e/test_docker_persistence.py tests/e2e/test_silver_pipeline.py tests/e2e/test_gold_pipeline.py -q
RUN_SCHEDULING_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_scheduling_pipeline.py -q
```

## Limits

Local laptop/Docker availability is required. Provider checks do not guarantee fresh or complete data. DST follows wall-clock cron rules. Same-volume POSIX coordination is local, not distributed. Source duration currently reports its enclosing extraction batch duration. Last successful automatic processing remains unknown until this scheduler actually performs useful processing; skipped checks are separately timestamped. No destructive historical retention exists. Full platform crash/restart under every failure timing was not exercised; isolated recovery, actual MongoDB recreation and process lifecycle tests cover the supported boundaries. No new real-data publication occurred because all providers returned identical bytes.


## Final outcome and repository integrity

**PASSED** for the demonstrated local MVP scope. All five development services were left running and healthy. Final Chrome inspection passed both viewports: no page horizontal overflow, no Streamlit exceptions, no console errors; existing navigation worked and the 30-second fragment visibly refreshed operational timestamps. The default browser was opened to the dashboard.

Git remains on the existing branch at `9e2131addef1ff05a5b71aa5f52597a1936d10d6`, with 15 modified tracked files and 53 untracked intended source/document/test files (68 changed/new files including preserved API/dashboard work). Nothing is staged, committed or pushed. `.env`, Bronze, runtime monitoring volume, screenshots and caches remain excluded. Candidate-file scanning found no configured password or SEC identity values. `git diff --check` passed.

A further actual cron poll was observed at **2026-12-16T16:10:00.005115Z**, also SKIPPED. Final captured next times were transformer **16:15Z / 17:15 Madrid**, SEC/RSS **16:30Z / 17:30 Madrid**, market **December 17 at 07:00Z / 08:00 Madrid**. Final read-only inspection again confirmed all eight database hashes and original Bronze/.env hashes unchanged. The final table layout uses compact UTC cells and expandable source diagnostics to fit laptop viewports.
