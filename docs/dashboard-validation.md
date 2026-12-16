# Dashboard validation — 2026-12-16

## Live application

Dashboard: http://localhost:8501. Swagger: http://localhost:8000/docs.

NVDA Intelligence — Market & Corporate Event Analytics is implemented and running with real REST responses backed by published MongoDB Gold. All five pages are functional: Overview, Market Analytics, Corporate Events, Market Reactions and Data Pipeline. No production mock fallback exists. No database dependency, credentials, direct MongoDB network or Bronze mount enters the dashboard.

Python 3.12; locked Streamlit 1.68.0, Plotly 6.9.0, pandas 2.3.3 and httpx 0.28.1. Backend/frontend developed concurrently against the shared contract; see [API validation](analytics-api-validation.md) for orchestration, HTTP inventory, read-only proof and data-integrity evidence.

## Real browser evidence

Main used bundled Playwright with installed Chrome 159.0.8154.59 against the live localhost dashboard. This is separate from HTTP200 or headless AppTest evidence. Every page was navigated and captured at 1440×900 and 1280×800. Browser checks found zero JavaScript page errors, zero Streamlit exceptions, no horizontal main-page overflow and nonempty Plotly traces on every page.

| Page | Rendered charts | Reviewed content |
| --- | ---: | --- |
| Overview | 1 | Live KPIs, adjusted-price/SMA series, event markers, volume, recent events and reaction extrema |
| Market Analytics | 4 | Raw candles, separate adjusted indicators, volatility, return distribution and history table |
| Corporate Events | 3 | Timeline, source/form distributions, search, table and event details |
| Market Reactions | 3 | Event selection, 1D/3D/5D cards, reference/target prices, effective-session marker and comparisons |
| Data Pipeline | 2 | Bronze/Silver/Gold counts, source distribution, versions, execution history and readiness |

Main reviewed screenshots for clipping, overflow, alignment, legibility, empty charts and exceptions. Initial Overview chart placement was too low; spacing/header/cards were compacted and the routine coverage disclaimer moved to a subtle footer, retaining actionable warnings. A subsequent clipped eyebrow under the fixed toolbar was corrected with 4rem top clearance and supported minimal toolbar configuration. Volatility displays unsigned magnitude. Final screenshots were recaptured after those fixes.

## Browser interactions

The final live browser scenarios passed:

- Sidebar navigation across all five pages at both laptop sizes.
- ALL preset displays 1,758 sessions and 106 events; 1M starts November 14 based on latest market session December 14. Custom range picker renders.
- Normal CEO search and event-details navigation locate the November 12 transition; its 1D return is −4.34%.
- Normal reinstatement search locates November 23 and displays +31.48% 1D return. These values come from REST/Gold, not special application records.
- Selecting 5D updates reaction comparisons; pending cards use an em dash and PENDING PRICES rather than 0%.
- Adjusted-close mode and SMA controls render; observed-OHLC mode produces a real candlestick trace.
- Manual refresh preserves a functioning current page and API connectivity.

Some initial browser harness selectors assumed buttons/native input clicks; Streamlit uses segmented labels and custom radio wrappers. Those selectors were corrected against observed DOM. They were test-harness issues, not application defects. Final interaction report contains ten completed scenarios and zero page errors. API outage and generation-conflict recovery were tested through isolated AppTest/client seams without stopping production services. Loading indicators are implemented with Streamlit spinners; screenshots capture completed states.

## Screenshot locations

Local review artifacts remain ignored under `.tmp/fullstack-screenshots/`; they are not application data or committed datasets. Each page has a top and scrolled-detail capture at both viewport sizes:

| Page | Example 1440×900 screenshot |
| --- | --- |
| Overview | `.tmp/fullstack-screenshots/overview-1440x900.png` |
| Market Analytics | `.tmp/fullstack-screenshots/market-analytics-1440x900.png` |
| Corporate Events | `.tmp/fullstack-screenshots/corporate-events-1440x900.png` |
| Market Reactions | `.tmp/fullstack-screenshots/market-reactions-1440x900.png` |
| Data Pipeline | `.tmp/fullstack-screenshots/data-pipeline-1440x900.png` |

Replace 1440x900 with 1280x800 for the second viewport; append `-detail` before `.png` for the scrolled capture. `november12-event.png` and `november23-event.png` capture selected real events. `browser-report.json` records viewport/chart/overflow results; `interaction-report.json` records the successful interactions. Initial/intermediate screenshots are explicitly named and are not the final review set.

## Automated coverage

15 dashboard service tests, 21 independent client/formatting tests and 10 live/failure AppTests passed. The combined final functional run was46 passed in 4.78 s. Tests cover null/UTC/ratio formatting, date presets, bounded retries/timeouts, malformed envelopes, generation validation, navigation, search/source filtering, window changes, refresh, controlled API failure without fallback and metadata refresh after 409. Styling-only final top-clearance/toolbar changes were then revalidated in the actual browser.

The full application and regression total is 324 passed; details are in [API validation](analytics-api-validation.md). A framework test-client deprecation warning is non-failing. No existing business calculation was changed.

## Reproduction and limits

```sh
docker compose build analytics-api dashboard
docker compose up -d mongodb analytics-api dashboard
docker compose ps
RUN_DASHBOARD_TESTS=1 RUN_DASHBOARD_APP_TESTS=1 services/dashboard/.venv/bin/python -m pytest services/dashboard/tests tests/e2e/test_dashboard_contract.py tests/e2e/test_dashboard_navigation.py -q
```

Open http://localhost:8501. Presets intentionally anchor to the latest available session, not today's market. CSV is disabled pending redistribution evidence; unavailable NVIDIA source URLs are not invented. Counts disclose published-input provenance and incomplete coverage. Reactions are descriptive and intraday close-to-close windows include pre-event movement. The application is validated for laptop layouts, not a fully optimized mobile interface. One top-level Streamlit layout class adjusts header clearance and should be rechecked on dependency upgrades. There are no remaining known functional or visual blockers within this scope.

## Phase 14 extension

The approved visual identity and existing pages are preserved. Data Pipeline now includes automatic scheduling, source freshness and bounded execution evidence, with a 30-second REST-only fragment. Phase-specific automated and browser evidence is in [scheduling validation](scheduling-validation.md); screenshots are in ignored `.tmp/scheduling-evidence/`. Earlier manual-only statements describe the preceding acceptance checkpoint.
