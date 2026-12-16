# NVDA Intelligence dashboard

## Scope and identity

NVDA Intelligence — Market & Corporate Event Analytics is a Streamlit/Plotly presentation client for the REST backend. Five pages open directly into Overview: Overview, Market Analytics, Corporate Events, Market Reactions and Data Pipeline. All production data comes from live REST responses. No mock fallback, PyMongo, MongoDB credentials, Bronze mount, database query or ETL is allowed in the dashboard.

The dark theme uses navy background, slate surfaces, restrained NVIDIA-green accents, green/red return semantics, blue informational details and high-contrast text. Persistent sidebar navigation, market coverage, connectivity, latest available session and refresh are designed for laptop displays. No external CDN is needed by the dashboard theme or charts.

## Presentation rules

Date presets use the latest available market session, not today's date. Custom ranges and source/event/window filters are explicit. Raw OHLC candlesticks are separated from provider-adjusted closing-price/moving-average series. Percentages are formatted from stored ratios; pending returns display unavailable/pending, never zero. Event lists contain eligible source records, not all SEC filings and not deduplicated underlying business events across sources.

Overview combines executive KPIs, history/volume, recent events and reaction extrema. Market Analytics presents raw candles, adjusted indicators, volatility, return distribution and API-derived period statistics. Corporate Events provides timeline, distributions, search/table and details. Market Reactions provides event choice, 1D/3D/5D cards, reference/target prices, an effective-session marker and comparative statistics. Data Pipeline shows the actual medallion flow, evidence-based counts, execution history, versions, coverage and readiness without operational write controls.

## Client and recovery

The server-side client uses ANALYTICS_API_BASE_URL, bounded HTTP timeouts/retries and a short-lived generation-aware cache. Metadata establishes a generation; related queries pin it. Publication conflicts clear stale cached context and trigger a safe refresh. Failure states show actionable, sanitized messages and never substitute synthetic data. Missing source coverage remains distinct from observed zero.

Streamlit's [AppTest framework](https://docs.streamlit.io/develop/api-reference/app-testing) supports widget and rendered-state checks, but it does not replace real browser inspection. [Plotly charts](https://docs.streamlit.io/develop/api-reference/charts/st.plotly_chart) provide interactive tooltips and controls. Final validation must inspect all pages and laptop viewport behavior, including screenshots; see [dashboard validation](dashboard-validation.md).

## Analytical limitations

Reactions are descriptive, not causal. Intraday close-to-close windows include pre-event movements; correlated filings/releases and overlapping windows are not independent experiments. Original publication timestamps do not prove historical availability of modified content. Source coverage and adjustment provenance remain visible. CSV export remains disabled until source redistribution permission is established.
