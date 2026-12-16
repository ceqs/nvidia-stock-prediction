# NVDA Intelligence dashboard

A Python 3.12 Streamlit/Plotly application consuming only the versioned Analytics REST API. It never connects to MongoDB, receives database credentials, mounts Bronze, performs ETL or recomputes financial business metrics. This service owns presentation, HTTP requests, generation-aware caching, date selection and formatting.

## Run

From the repository root:

```sh
docker compose build analytics-api dashboard
docker compose up -d mongodb analytics-api dashboard
```

Open http://localhost:8501. The application opens directly into Overview. Extraction/transformation jobs are not triggered. Configuration is limited to `ANALYTICS_API_BASE_URL` (default `http://analytics-api:8000/api/v1`) and `API_TIMEOUT_SECONDS` (default 10). Health is Streamlit's `/_stcore/health`; readiness and errors from the API are shown in the interface. The API and database connection/account are managed outside this service.

For local development with an existing API:

```sh
uv sync --project services/dashboard --frozen --group dev --python 3.12
cd services/dashboard
ANALYTICS_API_BASE_URL=http://127.0.0.1:8000/api/v1 uv run --frozen streamlit run app.py
```

## Five pages

- **Overview:** latest observed price, adjusted return, volume, volatility and secondary indicators; adjusted history with optional moving averages, volume and event markers; recent source events and observed reaction extremes. Inspect buttons navigate to the selected event's reaction view.
- **Market Analytics:** observed OHLC candlesticks or adjusted-close line; adjusted moving averages are displayed separately from raw OHLC; volume, volatility, return distribution, API period statistics and historical table.
- **Corporate Events:** deduplicated eligible source records, timeline, source/form distributions, source/type/search filters, details, available windows and original source links when provided. The eligible set is not all SEC filings.
- **Market Reactions:** event selector, 1D/3D/5D cards, reference price, event-window chart, source comparisons and distributions, pending status and reaction extremes.
- **Data Pipeline:** read-only Bronze/Silver/Gold record-count comparison, source coverage/freshness, control state, versions, generation and execution history. Counts retain API provenance: Silver is the published generation's input count, not an unauthorized live Silver query. Analytical count reduction is not physical storage reduction.

Date presets (1M/3M/6M/YTD/1Y/3Y/ALL/custom) end at the latest available market session, not today's date. Manual refresh clears the short-lived cache and reloads generation metadata. Search is literal and sent to the API. CSV export remains unavailable because repository evidence does not establish redistribution permission.

## Structure and consistency

- `config.py`: two non-secret application settings.
- `client.py`: HTTP transport, bounded retries/timeouts and sanitized errors.
- `formatting.py`: null-safe numeric display, UTC timestamps and presentation date presets.
- `components.py`: theme, cards and reusable charts.
- `app.py`: navigation, generation-keyed fetch/cache, five presentation pages.
- `scheduling.py`: REST-only scheduler health, job schedules, source evidence and bounded history presentation.

Every analytical request pins `generation_id` obtained from metadata. The 30-second cache includes that ID and query parameters. HTTP409 clears the cache and refreshes the whole view once; repeated conflict produces a clear error rather than mixed data. API calls retry transient connection/429/502/503/504 failures at most twice. Numeric Retry-After up to two seconds is honored; longer waits fail safely instead of blocking or retrying too soon. Lists fetch bounded 2,000-row pages, up to 50 pages; a larger selection asks for a narrower range rather than silently truncating charts. There is no mock-data fallback.

Financial ratios are formatted as percentages only for display. Undefined/pending values render as an em dash with explicit status, never 0%. UTC formatting converts aware timestamps and treats naive timestamps as UTC. Event distributions and histograms are presentation groupings; API-provided period statistics and financial calculations remain authoritative.

## Tests

```sh
services/dashboard/.venv/bin/python -m pytest services/dashboard/tests -q
RUN_DASHBOARD_TESTS=1 services/dashboard/.venv/bin/python -m pytest tests/e2e/test_dashboard_contract.py -q
```

The service suite covers null handling, ratio formatting, source-date presets, UTC conversion, request generation pins, sanitized errors, bounded retries and invalid envelopes. Independent QA owns end-to-end/AppTest checks. Main owns final real-browser screenshots and documented live validation. No screenshot claim is inferred from HTTP200 or AppTest alone.

## Presentation and analytical limits

The theme uses local assets/system fonts, dark backgrounds, restrained green/cyan accents and wide responsive layouts. No mandatory external CDN. The service uses no database packages or credentials; server-side API calls stay on the application Docker network.

Historical source coverage is incomplete. Publication time does not prove historical content availability; intraday close-to-close reactions include movement before the event; related records and overlapping reaction windows do not prove causality. Missing source URLs remain unavailable rather than guessed. The local MVP is read-only and has no trading, prediction, scheduling or ETL action controls.


Visual refinement uses one top-level `.stMainBlockContainer` padding rule (4rem top clearance for the fixed Streamlit toolbar) to keep charts visible at laptop sizes; no deep or generated DOM selectors are used. App-owned card/header classes control typography. Generic source-coverage disclaimers appear as captions; actionable pipeline warnings retain warning treatment. Volatility is displayed as an unsigned risk magnitude, unlike signed returns. Overview uses compact secondary statistics and inline chart controls.

Streamlit client toolbar mode is `minimal`, using supported configuration rather than CSS to hide developer controls.

## Automatic ETL monitoring (Phase 14)

Data Pipeline includes **Automatic ETL Scheduling**, using only `GET /api/v1/pipeline/schedules` under monitoring contract 1.0. It displays both scheduler health states, configured timezone/cron, heartbeats, failure counters, last success, next run, pending processing, five process rows, source check/change/record timestamps and up to 50 recent executions across both services. Gold is explicitly dependent on Silver, not an independent scheduled job. Startup, scheduled and retry executions remain distinct.

A Streamlit fragment refreshes the Data Pipeline view every 30 seconds only while that page is active. Scheduling requests are fresh, read-only and unpinned from analytical generations. Dataset metadata and published pipeline views load independently afterward, so a MongoDB outage or empty dataset does not hide available scheduler monitoring. The existing Refresh data button clears analytical caches and reloads REST information; it cannot start ETL.

Health is the API's scheduler liveness assessment. A healthy scheduler may have a failed job or an old provider record. The dashboard does not invent a freshness threshold: civil source dates remain dates, execution timestamps use UTC, last successful checks and detected changes remain distinct. Missing timestamps/history/status are explicitly unavailable. A missing initial Gold generation is labeled awaiting publication, never published and ready.

Service tests include five-process rendering, dependent Gold, bounded history ordering, source-date semantics, fresh monitoring reads and AppTest checks with unavailable MongoDB metadata or missing scheduler status. AppTest verifies rendering, not real elapsed browser timer delivery; final browser acceptance belongs to the integration coordinator.
