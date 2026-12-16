# Gold metrics — calculation version 1.0.0

The approved implementation uses validated Silver only, within the existing transformer container. Gold is descriptive analytics, not prediction or evidence of causality. Runtime evidence is in [Gold validation](gold-validation.md). These definitions supersede the earlier design examples using SMA50 and annualized log-return volatility.

## Financial definitions

Let A[t] be provider-adjusted closing price, V[t] volume, and t a regular NASDAQ trading session. Store BSON Double ratios without rounding, and preserve observed close separately from adjusted close with adjustment provenance. Volume remains BSON Long.

| Field | Formula / window |
| --- | --- |
| adjusted_return | A[t] / A[t−1] − 1 |
| return5_adjusted | A[t] / A[t−5] − 1 |
| return20_adjusted | A[t] / A[t−20] − 1 |
| sma5_adjusted, sma20_adjusted, sma60_adjusted | Arithmetic mean of the last 5, 20, 60 session adjusted closes, including t |
| volatility20 | Sample standard deviation (ddof=1) of the last 20 consecutive simple daily adjusted returns; not annualized |
| volume_change | V[t] / V[t−1] − 1 |
| average_volume20 | Arithmetic mean of the last 20 session volumes |
| intraday_range | (high[t] − low[t]) / open[t] |
| price_change | Observed close[t] − close[t−1] |

Insufficient history, missing calendar sessions, non-finite inputs and invalid denominators produce null, never a fabricated zero. Backward-looking windows do not use future observations. A 20-return volatility needs 21 closes. Schema compatibility fields sma50_adjusted and volatility20_annualized remain null and are deprecated; consumers must use the approved fields above.

## Calendar and event alignment

Use pandas_market_calendars 5.7.2, NASDAQ regular sessions. Session keys are ISO civil strings; stored instants are UTC BSON Dates. Market calculations respect America/New_York daylight saving time, holidays and early closes.

Before-open and intraday events map to that session. An event exactly at or after the actual close maps to the next session. Non-session days map forward. Use SEC accepted_at and NVIDIA published_at, retaining modified_at separately. Missing or invalid timing must be explicitly flagged; do not infer a precise historical availability instant from a civil filing date. Strict current Silver requires these instants. Publication timestamps do not prove that the currently downloaded content was available historically.

## Source counts and coverage

Each source is grouped independently before joining onto the complete market-session spine. No Cartesian joins, cross-source deduplication assumptions or deletion of event-free market sessions. SEC forms are trimmed and uppercased; amendments remain distinct records, and base-form flags/reaction eligibility include /A variants. No cross-source total claims that a press release and related filing are independent corporate events.

observed_effective_count counts available records, including a real observed zero. total_count remains null for incomplete coverage. LIMITED, UNAVAILABLE and STALE coverage, within_observed_range and coverage_reason distinguish limited observations from absent sources and dates outside observed bounds. A range boundary is not proof of completeness. The 20-item RSS snapshot and main SEC submissions snapshot cannot establish exhaustive historical event coverage. Events outside the market-price range are retained in Silver and reported separately.

## Reactions

Eligible events: every NVIDIA announcement and SEC base forms 8-K, 10-K and 10-Q, including amendments. For effective session t, the reference is adjusted close at calendar session t−1. Windows 1D, 3D and 5D end at t, t+2 and t+4 respectively. Each return is target adjusted close / reference adjusted close − 1.

READY means calculable; PENDING_PRICES means required future prices are not yet available. Missing historical reference and invalid source data receive explicit non-ready statuses and null returns. Daily close-to-close reactions for intraday events include movements before publication. Overlapping windows, concurrent news and market-wide influences prevent causal attribution. Related source records remain separately identifiable; no automatic event linking is performed.

## Generation and dashboard consumption

A full rebuild is appropriate for this small local dataset. A generation records calculation/calendar versions, Silver generation/revision, source coverage, input fingerprint and execution lineage. Build both Gold collections under an isolated generation ID, validate them, recheck Silver, and publish through one conditional pipeline-state update. No replica set or multi-document transaction is required.

Readers first capture etl_batches `_id: "pipeline-state"`, then filter both Gold collections by its active_gold_generation. Do not select the newest build timestamp or query all generations. Incomplete builds remain unexposed. Historical and failed generations are retained pending a separately approved retention policy. A repeat with identical inputs/version and a verified active generation skips rebuilding. Dry runs do not write control or business documents. The shared writer lock coordinates Silver and Gold; dirty/recovery/review state blocks publication.

## Approved baseline boundary

The Product Owner approved these implemented calculations. Baseline closure does not alter formulas or rebuild development Gold. The initial 1,758 summaries, 318 reactions and 106 eligible events are measured results for the existing snapshots, not hardcoded calculation inputs or future limits. Future runs must derive counts and readiness from actual validated data.
