# Independent API and dashboard acceptance

## Scope and ownership

Native custom `qa` owns these independent integration/end-to-end checks. Production changes remain with backend/dashboard owners; the main agent owns Compose/contracts, browser screenshots and final integration. All suites use English and preserve the approved MongoDB, Silver and Gold business calculations.

## Executable suites

| File | Cases | Evidence |
| --- | ---: | --- |
| tests/e2e/test_analytics_isolation.py | 12 | In-memory repository; active-generation pinning, excluded unpublished rows, one pointer resolution, stale pin409, missing-publication503, metadata availability, dirty/recovery/refresh/review warnings, sanitized database outage, pending nulls, event deduplication, unknown operational evidence, published-version metadata |
| tests/e2e/test_analytics_http.py | 26 | Real HTTP and read-only MongoDB references; all routes/docs/OpenAPI parity, full market/reaction numerics, counts, filters, pagination, empty data, invalid parameters, generation conflicts, CEO event search/details, source-event deduplication, derived monitoring provenance and architecture isolation |
| tests/e2e/test_dashboard_contract.py | 21 | Independent HTTP transport/formatting checks; bounded retries, Retry-After, timeout sanitization, no fallback, generation mismatch, malformed envelopes, null/nonfinite formatting, ratios, UTC and latest-data date presets |
| tests/e2e/test_dashboard_navigation.py | 10 | Streamlit AppTest against live REST for all five pages; charts without exceptions, CEO search/source filter, reaction-window selector, date preset, refresh; test-only simulated API outage and409 recovery |

Opt-in flags prevent accidental live requests during unrelated offline tests. The live API fixture authenticates with the existing dashboard read-only MongoDB user and hashes both Gold collections and readable operational collections before and after the suite. No writes, ETL, extraction, schema reconciliation or synthetic records enter development data. Synthetic API failures are injected only into test processes. Docker configuration is inspected privately; expanded environment values are never printed. Existing isolated MongoDB regression tests establish the account's write denial.

Initial dataset expectations appear only in acceptance tests: 1,758 market sessions, 106 eligible source events, 318 reactions, 316 READY and two PENDING_PRICES. Expected numeric values are independently read from current published Gold and compared with relative tolerance 1e-12 / absolute tolerance 1e-10. Period statistics are independently calculated in tests. Production counts must remain derived from real records.

## Commands from repository root

```sh
RUN_ANALYTICS_ISOLATED_TESTS=1 services/analytics-api/.venv/bin/python -m pytest tests/e2e/test_analytics_isolation.py -q
RUN_ANALYTICS_HTTP_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_analytics_http.py -q
RUN_DASHBOARD_TESTS=1 services/dashboard/.venv/bin/python -m pytest tests/e2e/test_dashboard_contract.py -q
RUN_DASHBOARD_APP_TESTS=1 services/dashboard/.venv/bin/python -m pytest tests/e2e/test_dashboard_navigation.py -q
```

Live tests default to http://127.0.0.1:8000; ANALYTICS_TEST_URL can select another authorized endpoint. The dashboard AppTest fixture overrides its REST base URL only in the test process. New service environments use their own locked dependencies; no global installation.

## Findings corrected during validation

- Dashboard timestamp formatting initially labeled offset-local time as UTC; the service owner corrected UTC conversion and the independent equivalence test passes.
- A malformed HTTP200 envelope with list-valued meta initially leaked AttributeError; the owner added explicit metadata-object validation. The client now raises a controlled APIError.
- The first refresh AppTest clicked an Overview event button because global button ordering includes page content; the QA fixture now explicitly clicks the sidebar refresh control. This was a test selector defect, not an application defect.
- Published version metadata must describe captured Gold, even when Silver has advanced. Backend owner corrected the source; independent isolation coverage confirms the published versions remain consistent.

## Final measured evidence

All **69 independent QA cases passed**: API isolation12, live HTTP26, frontend client/formatting21 and Streamlit AppTest10. The live suite preserved Gold/control hashes. API framework tests emit a non-failing Starlette test-client deprecation warning about its httpx compatibility layer; actual HTTP requests and application behavior pass.

AppTest verifies application logic and element creation, not pixel appearance. Real browser navigation, laptop viewports and screenshot review are separate main-agent acceptance evidence in the dashboard validation report. No claim of browser visual validation is inferred from HTTP200 or AppTest alone.
