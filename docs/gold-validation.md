> Baseline closure: MongoDB, Silver and Gold are now Product Owner approved. This report preserves its original phase-specific evidence and counts. Current populated state and closure regression/integrity results are in [project status](project-status.md#manual-pipeline-baseline-closure--2026-12-16). Earlier no-commit or empty-collection statements describe that original checkpoint.

# Gold implementation validation — 2026-12-16

## Result

**PASSED.** Authorized real Silver-to-Gold publication completed on standalone MongoDB with authentication and strict validation enabled. MongoDB remains running and healthy. No source download, new container, dashboard, scheduling, AI/ML, commit or push occurred.

Published generation: `gold:3528d7a7-1b16-411d-be9a-1052d34cd962`. Calculation version: `1.0.0`. Build execution: `1402c022-75ea-4413-bff6-91262f9e47c6`. Started 2026-12-16 14:44:09.019 UTC; completed 14:44:10.222 UTC. Full input fingerprint: `84e6fb9426f0be426c7ff9fcf04ecd8a88f27e618bf99333e04d2b1756aa72e8`. Physical contract 1.2 reconciled successfully without deleting data or changing roles/indexes.

Native custom agents selected: transformer (`/root/gold_impl`) implemented the service and unit tests; mongodb (`/root/gold_db`) reviewed publication and implemented approved additive BSON fields; qa (`/root/gold_qa`) independently implemented and ran isolated integration tests. Main coordinated contracts, reviewed fixes, ran regressions and real acceptance, and consolidated documentation.

## Automated evidence

| Suite | Passed | Execution |
| --- | ---: | --- |
| Extractor unit and offline Bronze integration | 79 | 0.91 s |
| Transformer service (Silver and Gold) | 35 | 1.60 s, final code |
| MongoDB infrastructure | 27 | Combined run below |
| Bronze Docker persistence | 1 | MongoDB + persistence: 28 passed in 28.72 s |
| Silver isolated Docker regression | 32 | 106.18 s |
| Gold isolated Docker QA | 33 | 117.80 s, final image |
| Total | **207** | All passed |

Initial QA found a fixture copying BSON Double as Int32; server-side cloning fixed the fixture without weakening validation. Review also corrected refresh-pending handling after stale publication and recovery of publication committed before audit finalization. Final suites exercise those fixes. Synthetic fixtures remained in disposable isolated Docker projects, cleaned after tests; development volumes were not reset.

Compose configuration and final transformer image build succeeded. Existing Python 3.12/uv lock already includes pandas_market_calendars 5.7.2; no additional dependency or container was needed. Calendar respects NASDAQ regular sessions, early closes, holidays and NY daylight saving time.

## Real execution and collection counts

Dry-run returned 1,758 daily rows and 318 reactions. Before/after SHA-256 fingerprints of complete sorted BSON documents matched for all eight collections: zero business/control mutations. First writable run published the generation above. Second Gold run returned SKIPPED and left all eight collection hashes identical. Combined all stage skipped three Silver identities and the same Gold generation; only one Silver execution audit was appended.

| Collection | Total physical documents | Active Gold generation |
| --- | ---: | ---: |
| silver_market_prices | 1758 | — |
| silver_sec_filings | 1003 | — |
| silver_announcements | 20 | — |
| gold_daily_summary | 1758 | 1758 |
| gold_market_reactions | 318 | 318 |
| etl_batches | 5 | — |
| etl_processed_files | 3 | — |
| etl_errors | 0 | — |

No duplicate business identities or missing market sessions. One development Gold generation exists; no unnecessary second generation was created. Historical failed extraction results remain observations, not Gold errors. The combined Silver run discovered seven manifests, eleven successful references, three unique snapshots and two historical failed SEC results; inserted/updated/rejected/failed counts were all zero.

## Event and reaction reconciliation

| Eligible source/form | Events | Three-window reactions |
| --- | ---: | ---: |
| SEC 8-K | 62 | 186 |
| SEC 10-K | 6 | 18 |
| SEC 10-Q | 18 | 54 |
| NVIDIA announcements | 20 | 60 |
| Total | 106 | 318 |

Base-form eligibility includes amendments; none of these eligible actual records adds an /A variant beyond the displayed distribution. All other SEC forms remain counted in daily summaries when within available market sessions.

| Window | READY | PENDING_PRICES | Other statuses |
| --- | ---: | ---: | ---: |
| 1D | 106 | 0 | 0 |
| 3D | 106 | 0 | 0 |
| 5D | 104 | 2 | 0 |

The pending 5D reactions belong to accessions 0001045810-26-000100 and 0001045810-26-000101, effective December 10, with target December 16. Prices end December 14; returns remain null. No fabricated future prices.

All 20 RSS records reconcile to daily counts. Of 1,003 SEC filings, 1,002 align within available market sessions. One Form 144 accepted December 14 at 21:26:08 UTC maps to December 15, beyond the price range. It remains in Silver and outside-market counts. No record was silently lost. Daily counts are independently grouped per source; source totals do not claim independent corporate events.

## Independent calculation validation

Main independently recalculated the entire dataset using standard-library statistics and a separately built NASDAQ close-time schedule, without importing production Gold calculations. **22,050 numeric/count comparisons passed**, with relative tolerance 1e-12 and absolute tolerance 1e-10. All 318 reaction keys, reference/target sessions and statuses matched. All values are finite or null. QA independently checked synthetic values, known calendar boundaries and actual data.

| Actual session | Adjusted daily ratio | Display percent | Observed SEC / RSS |
| --- | ---: | ---: | --- |
| 2026-11-12 | -0.04340068587357826 | -4.340069% | 1 / 1 |
| 2026-11-23 | 0.31482510149469656 | 31.482510% | 1 / 1 |
| 2026-12-01 | 0.027007491010426765 | 2.700749% | 0 / 6 |

November 12 CEO transition: original announcement 13:48 UTC and accession 0001045810-26-000082 at 13:52:41 UTC both map to November 12. November 23 CEO reinstatement: announcement 13:55 UTC and accession 0001045810-26-000090 at 13:57:54 UTC both map to November 23. The November 23 Form 4 accession 0001696841-26-000016 accepted at 21:54:28 UTC is after the 21:00 UTC close and maps to November 24. It contributes to daily counts, not reaction eligibility.

All six December 1 press releases were published at 10:00 UTC, before the 14:30 UTC market open, and map to December 1. Original timestamps and separate modification timestamps are preserved; publication does not prove historical content availability.

## Five actual daily document projections

The following fields were read from persisted active-generation documents. Display JSON uses relaxed Extended JSON; database type checks below distinguish Long, Double and Date.

```json
[
  {
    "generation_id": "gold:3528d7a7-1b16-411d-be9a-1052d34cd962",
    "session": "2019-12-16",
    "close": 5.628749847412109,
    "adjusted_close": 5.581717014312744,
    "volume": 320976000,
    "adjusted_return": null,
    "return5_adjusted": null,
    "return20_adjusted": null,
    "sma5_adjusted": null,
    "sma20_adjusted": null,
    "sma60_adjusted": null,
    "volatility20": null,
    "volume_change": null,
    "average_volume20": null,
    "intraday_range": 0.014563987197882818,
    "sec_observed": 0,
    "announcements_observed": 0
  },
  {
    "generation_id": "gold:3528d7a7-1b16-411d-be9a-1052d34cd962",
    "session": "2026-11-12",
    "close": 166.19000244140625,
    "adjusted_close": 165.9248046875,
    "volume": 747707600,
    "adjusted_return": -0.04340068587357826,
    "return5_adjusted": -0.08485688896309795,
    "return20_adjusted": -0.23495829753152375,
    "sma5_adjusted": 174.54502868652344,
    "sma20_adjusted": 200.93135681152344,
    "sma60_adjusted": 215.7458183288574,
    "volatility20": 0.033207859923730404,
    "volume_change": 1.2042304757929192,
    "average_volume20": 196617350,
    "intraday_range": 0.12144889083523812,
    "sec_observed": 1,
    "announcements_observed": 1
  },
  {
    "generation_id": "gold:3528d7a7-1b16-411d-be9a-1052d34cd962",
    "session": "2026-11-23",
    "close": 165.0500030517578,
    "adjusted_close": 164.78662109375,
    "volume": 782593300,
    "adjusted_return": 0.31482510149469656,
    "return5_adjusted": 0.057064177403097105,
    "return20_adjusted": -0.23587963564056713,
    "sma5_adjusted": 148.35888214111327,
    "sma20_adjusted": 178.62401008605957,
    "sma60_adjusted": 208.3470740000407,
    "volatility20": 0.08624430218575115,
    "volume_change": 0.23550768338905215,
    "average_volume20": 322231765,
    "intraday_range": 0.08722466421116835,
    "sec_observed": 1,
    "announcements_observed": 1
  },
  {
    "generation_id": "gold:3528d7a7-1b16-411d-be9a-1052d34cd962",
    "session": "2026-12-01",
    "close": 156.6699981689453,
    "adjusted_close": 156.4199981689453,
    "volume": 233019800,
    "adjusted_return": 0.027007491010426765,
    "return5_adjusted": -0.05077246483526576,
    "return20_adjusted": -0.22463623035739988,
    "sma5_adjusted": 152.63405151367186,
    "sma20_adjusted": 164.18259239196777,
    "sma60_adjusted": 202.4265941619873,
    "volatility20": 0.0874696421589845,
    "volume_change": -0.17619570512716265,
    "average_volume20": 367800590,
    "intraday_range": 0.028081944675616144,
    "sec_observed": 0,
    "announcements_observed": 6
  },
  {
    "generation_id": "gold:3528d7a7-1b16-411d-be9a-1052d34cd962",
    "session": "2026-12-14",
    "close": 123.62000274658203,
    "adjusted_close": 123.62000274658203,
    "volume": 213261600,
    "adjusted_return": -0.0306594218626276,
    "return5_adjusted": -0.05539843081764817,
    "return20_adjusted": -0.2396832454804826,
    "sma5_adjusted": 127.88000183105468,
    "sma20_adjusted": 143.61127586364745,
    "sma60_adjusted": 189.93187166849773,
    "volatility20": 0.08620985167953875,
    "volume_change": -0.22056386076391188,
    "average_volume20": 334719285,
    "intraday_range": 0.04815016393819873,
    "sec_observed": 5,
    "announcements_observed": 0
  }
]
```

## Five actual reaction document projections

```json
[
  {
    "generation_id": "gold:3528d7a7-1b16-411d-be9a-1052d34cd962",
    "event_source": "sec",
    "event_id": "sec:0001045810:0001045810-26-000082",
    "event_type": "8-K",
    "event_at": {
      "$date": "2026-11-12T13:52:41Z"
    },
    "source_modified_at": null,
    "timing_bucket": "PRE_OPEN",
    "anchor_session": "2026-11-12",
    "base_session": "2026-11-11",
    "base_adjusted_close": 173.45277404785156,
    "window_id": "1D",
    "end_session": "2026-11-12",
    "end_adjusted_close": 165.9248046875,
    "adjusted_return": -0.04340068587357826,
    "status": "READY",
    "missing_reason": null,
    "causal_attribution": false
  },
  {
    "generation_id": "gold:3528d7a7-1b16-411d-be9a-1052d34cd962",
    "event_source": "nvidia",
    "event_id": "nvidia:cbd7d968d7a9a1e5ab484b120074dbffe566b5244ca194b0e6dfe50fa6dff4e5",
    "event_type": "PRESS_RELEASE",
    "event_at": {
      "$date": "2026-11-12T13:48:00Z"
    },
    "source_modified_at": {
      "$date": "2026-11-12T13:57:42Z"
    },
    "timing_bucket": "PRE_OPEN",
    "anchor_session": "2026-11-12",
    "base_session": "2026-11-11",
    "base_adjusted_close": 173.45277404785156,
    "window_id": "3D",
    "end_session": "2026-11-16",
    "end_adjusted_close": 155.89083862304688,
    "adjusted_return": -0.10124908939167365,
    "status": "READY",
    "missing_reason": null,
    "causal_attribution": false
  },
  {
    "generation_id": "gold:3528d7a7-1b16-411d-be9a-1052d34cd962",
    "event_source": "sec",
    "event_id": "sec:0001045810:0001045810-26-000090",
    "event_type": "8-K",
    "event_at": {
      "$date": "2026-11-23T13:57:54Z"
    },
    "source_modified_at": null,
    "timing_bucket": "PRE_OPEN",
    "anchor_session": "2026-11-23",
    "base_session": "2026-11-20",
    "base_adjusted_close": 125.3296890258789,
    "window_id": "1D",
    "end_session": "2026-11-23",
    "end_adjusted_close": 164.78662109375,
    "adjusted_return": 0.31482510149469656,
    "status": "READY",
    "missing_reason": null,
    "causal_attribution": false
  },
  {
    "generation_id": "gold:3528d7a7-1b16-411d-be9a-1052d34cd962",
    "event_source": "nvidia",
    "event_id": "nvidia:3b38f7127b86a94d21615b502548591ed8ebcc2f5ad8905de0f99c7b40776984",
    "event_type": "PRESS_RELEASE",
    "event_at": {
      "$date": "2026-11-23T13:55:00Z"
    },
    "source_modified_at": {
      "$date": "2026-11-23T14:09:03Z"
    },
    "timing_bucket": "PRE_OPEN",
    "anchor_session": "2026-11-23",
    "base_session": "2026-11-20",
    "base_adjusted_close": 125.3296890258789,
    "window_id": "5D",
    "end_session": "2026-11-30",
    "end_adjusted_close": 152.30657958984375,
    "adjusted_return": 0.21524740684862365,
    "status": "READY",
    "missing_reason": null,
    "causal_attribution": false
  },
  {
    "generation_id": "gold:3528d7a7-1b16-411d-be9a-1052d34cd962",
    "event_source": "sec",
    "event_id": "sec:0001045810:0001045810-26-000100",
    "event_type": "8-K",
    "event_at": {
      "$date": "2026-12-09T21:39:34Z"
    },
    "source_modified_at": null,
    "timing_bucket": "AT_OR_AFTER_CLOSE",
    "anchor_session": "2026-12-10",
    "base_session": "2026-12-09",
    "base_adjusted_close": 132.82000732421875,
    "window_id": "5D",
    "end_session": "2026-12-16",
    "end_adjusted_close": null,
    "adjusted_return": null,
    "status": "PENDING_PRICES",
    "missing_reason": "FUTURE_TARGET_SESSION",
    "causal_attribution": false
  }
]
```

## Actual pipeline state

```json
{
  "_id": "pipeline-state",
  "active_calculation_version": "1.0.0",
  "active_gold_generation": "gold:3528d7a7-1b16-411d-be9a-1052d34cd962",
  "active_silver_generation": "silver:1.0.0",
  "active_transformation_version": "1.0.0",
  "cas_revision": 3,
  "kind": "pipeline_state",
  "review_required": false,
  "schema_version": "1.0",
  "silver_dirty": false,
  "silver_revision": 1,
  "source_states": {},
  "updated_at": {
    "$date": "2026-12-16T14:44:10.221Z"
  },
  "gold_refresh_pending": false,
  "recovery_execution_id": null
}
```

The singleton schema_version 1.0 is a document revision marker retained from initialization, not the physical validator contract version. Validators are contract 1.2. source_states remains the prior empty singleton map; each generation carries derived source coverage and immutable source lineage. Silver is clean, recovery null, refresh false and active generation valid.

## BSON types and integrity

All 1,758 daily session keys are strings; prices are Double, volumes Long, build times Date and lineage Silver revisions Long. Daily return is null for the first session and Double for 1,757. Volatility is null for the first 20 sessions and Double for 1,738. Reaction event times are Date, reference prices Double, and 316 target prices/returns Double; the two pending target prices/returns are null.

Full sorted-document fingerprints before/after Gold and combined execution match for all three Silver collections and the processing ledger, including business values, timestamps and lineage. Gold hashes remain identical after replay/all. All 35 protected files (14 Bronze filesystem files including its lock, extractor code and Bronze contracts) match their initial SHA-256 values; the three raw snapshots, three sidecars and seven manifests are unchanged. Ignored local .env is byte-identical. No additional downloads occurred.

## Publication, idempotency and recovery

Isolated tests verified shared-lock exclusion, dirty/recovery/review gates, stale revision and silent input mutation rejection, corruption detection, unique identities, retained prior pointer after partial writes, fresh-generation retry, and post-publication audit repair. No multi-document transaction or replica set is used. Dry-run never repairs audits or changes control records. The actual repeat skipped the intact generation and all stage preserved all business and processing-ledger hashes.

## Actual generation control evidence

```json
[
  {
    "_id": "1402c022-75ea-4413-bff6-91262f9e47c6",
    "stage": "gold",
    "status": "COMPLETED",
    "started_at": {
      "$date": "2026-12-16T14:44:09.019Z"
    },
    "completed_at": {
      "$date": "2026-12-16T14:44:10.222Z"
    },
    "input_fingerprint": "84e6fb9426f0be426c7ff9fcf04ecd8a88f27e618bf99333e04d2b1756aa72e8",
    "gold_generation_id": "gold:3528d7a7-1b16-411d-be9a-1052d34cd962",
    "gold_summary": {
      "daily_count": 1758,
      "reaction_count": 318,
      "eligible_sec_count": 86,
      "eligible_announcement_count": 20,
      "daily_sha256": "7fa5ac870eb1fa48b908714cf56ffc1c921c347ca6108dc456edb93977ee7015",
      "reactions_sha256": "7c09fd4c485fe35b3223e93a1a4a0fd59b7de359411c0a565f62d3220d2cccc1",
      "published": true
    }
  }
]
```

## Reproduction and inspection

Run from the repository root with the existing ignored .env; never overwrite it or print expanded Compose configuration.

```sh
docker compose config --quiet
docker compose exec -T mongodb mongosh --quiet --nodb /opt/nvidia-mongodb/reconcile.js
docker compose build transformer
docker compose run --rm transformer --stage gold --dry-run
docker compose run --rm transformer --stage gold
docker compose run --rm transformer --stage gold
docker compose run --rm transformer --stage all
docker compose ps

services/extractor/.venv/bin/python -m pytest services/extractor/tests tests/integration/test_bronze_acceptance.py -q
services/transformer/.venv/bin/python -m pytest services/transformer/tests -q
RUN_MONGODB_TESTS=1 RUN_DOCKER_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_mongodb_infrastructure.py tests/e2e/test_docker_persistence.py -q
RUN_SILVER_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_silver_pipeline.py -q
RUN_GOLD_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_gold_pipeline.py -q
```

If local service environments are absent, use uv sync --frozen --group dev --python 3.12 within each service; do not install globally.

MongoDB Compass: connect to mongodb://127.0.0.1:27017 with authentication database nvidia_analytics and the local dashboard read-only username/password entered privately in the authentication form. Read pipeline-state in etl_batches, copy active_gold_generation once, then use:

```json
{"generation_id": "gold:3528d7a7-1b16-411d-be9a-1052d34cd962"}
```

For event investigation add session to daily filters, or event_source/event_id/window_id to reaction filters. Do not query all physical generations as current analytics.

Authenticated mongosh inspection without exposing credentials:

```sh
docker compose exec -T mongodb mongosh --quiet --nodb /dev/stdin <<'JS'
const connection = new Mongo('mongodb://127.0.0.1:27017');
const app = connection.getDB('nvidia_analytics');
if (!app.auth(process.env.MONGODB_DASHBOARD_USERNAME, process.env.MONGODB_DASHBOARD_PASSWORD)) throw Error('Authentication failed');
const state = app.etl_batches.findOne({_id: 'pipeline-state'});
printjson(state);
const filter = {generation_id: state.active_gold_generation};
printjson({daily: app.gold_daily_summary.countDocuments(filter), reactions: app.gold_market_reactions.countDocuments(filter)});
printjson(app.gold_daily_summary.find({...filter, session: {$in: ['2026-11-12', '2026-11-23', '2026-12-01']}}, {_id: 0, session: 1, adjusted_return: 1, sec: 1, announcements: 1}).toArray());
printjson(app.gold_market_reactions.find({...filter, status: 'PENDING_PRICES'}, {_id: 0, event_id: 1, window_id: 1, end_session: 1, status: 1}).toArray());
JS
```

## Limits and review boundary

Limited RSS/SEC history, unknown adjustment vintage and third-party price correctness remain limitations. Counts distinguish observed zero from unknown complete totals. Reactions are not causal; intraday close-to-close windows include pre-event movement. Historical content availability is not established by publication time. Supported writers must share the local lock; external manual database mutation is outside this coordination model. Full rebuilds/in-memory reads suit the current scale. Failed/historical generations remain until separately approved retention. Deprecated nullable schema compatibility metrics are not calculated. No unresolved implementation/test blocker remains; dashboard and scheduling await Product Owner review.

## Repository changes

Gold adds five service modules, service unit tests, isolated QA tests/acceptance matrix, the shared Gold contract, Gold metrics and this validation report. Main updates current scope, dictionary, design, status, decisions and open questions; MongoDB adds typed optional fields and service documentation. Existing uncommitted Silver/MongoDB work remains. Root Compose and dependencies did not need additional Gold-specific changes. Nothing was staged, committed or pushed during this task.

Final working tree (includes preserved work from earlier phases):

```text
 M .env.example
 M AGENTS.md
 M README.md
 M docker-compose.yml
 M docs/decisions.md
 M docs/open-questions.md
 M docs/project-status.md
?? contracts/mongodb/
?? contracts/transformation/
?? docs/data-dictionary.md
?? docs/data-profiling.md
?? docs/gold-metrics.md
?? docs/gold-validation.md
?? docs/mongodb-design.md
?? docs/mongodb-validation.md
?? docs/silver-validation.md
?? docs/transformation-design.md
?? services/mongodb/
?? services/transformer/
?? tests/e2e/test_gold_pipeline.py
?? tests/e2e/test_mongodb_infrastructure.py
?? tests/e2e/test_silver_pipeline.py
?? tests/integration/gold-acceptance.md
?? tests/integration/mongodb-acceptance.md
?? tests/integration/mongodb-fixtures.js
?? tests/integration/silver-acceptance.md
?? tests/integration/silver_fixture_factory.py
```
