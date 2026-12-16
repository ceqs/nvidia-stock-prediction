# Independent Gold acceptance matrix

Scope: authorized Silver-to-Gold implementation, calculation contract 1.0.0.
The QA suite owns a randomly named Compose project and its volume. It never
inserts synthetic records into the development database. The test project reads
existing Bronze files only for its isolated Silver seeding step. Gold runs with
an empty Bronze mount to prove that analytical inputs come from MongoDB Silver.

## Execution

From the repository root, after the transformer and MongoDB definitions have
been integrated:

```sh
RUN_GOLD_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_gold_pipeline.py -q
```

The module builds the current transformer image, starts its own authenticated
MongoDB instance, waits for health, and removes only its disposable resources.
Run it separately from other suites that build the same application image.
Without the explicit opt-in, Docker tests are skipped.

## Acceptance coverage

| Requirement | Independent assertion |
| --- | --- |
| Financial arithmetic | All 80 synthetic sessions compared against Python arithmetic and `statistics.mean`/`statistics.stdev`; 1/5/20 returns, SMA 5/20/60, sample volatility 20, volume change/mean20 and intraday range |
| Warm-up and unavailable values | Null for insufficient observations, invalid adjusted prices, zero denominators and missing consecutive sessions; no undefined metric silently replaced with zero |
| Time direction | Changing future input prices cannot change earlier backward-looking metrics |
| Calendar | Explicit known NASDAQ pre-open/intraday/at-close/after-close, weekend, Thanksgiving, early close and DST boundaries |
| Event aggregation | Three SEC records plus two announcements retain independent counts; base-form amendment indicators; all forms remain in daily counts, only eligible forms receive reactions |
| Coverage | Unavailable source differs from zero observed events; limited historical feeds never become a proven total count |
| Reactions | Independently indexed preceding close and 1st/3rd/5th closes; explicit missing-reference and pending-future statuses |
| Publication | Initial pointer, repeat skip, altered active document forces rebuild, unique database identities, failed writes retain prior pointer, retry retains historical generations, post-pointer audit interruption is reconciled without a new generation |
| Stale generation | Changed Silver revision or business content between build and publication prevents publication |
| Safety gates | Shared writer lock, dirty Silver, recovery and review gates prevent Gold writes |
| Dry run | Serialized contents of all eight collections identical before and after dry run |
| Silver preservation | Complete serialized Silver collections unchanged by Gold and repeated combined execution |
| Actual existing data | Isolated Silver load produces 1,758/1,003/20 documents; Gold preserves all market sessions; reactions computed from observed eligible filings and announcements, never a hardcoded production count |
| Known real events | Independently recomputed November 12, November 23 and December 1 adjusted returns; six December 1 announcements; November 23 late Form 4 assigned November 24 |
| End-to-end idempotency | Repeated Gold and combined Silver/Gold retain identical business documents and active generation |

## Evidence boundaries

Test collection is not execution evidence. Record the actual pytest result in
the consolidated validation report after running this opt-in suite. Tests may
expose production defects; do not weaken assertions merely to produce a pass.
The development Gold publication and full Bronze before/after hash comparison
are owned by the main agent's authorized acceptance run, separate from the
isolated tests. The post-pointer crash test reconstructs its exact durable boundary by marking
the active generation execution RUNNING with an unpublished audit flag. It
verifies read-only dry-run and writable audit recovery without rebuilding Gold.
This complements the independent partial-write callback interruption test.

## Executed validation — December 16, 2026

The command above completed against the final implementation with **33 passed
in 117.80 seconds**, exit code 0. The suite rebuilt its transformer image and
removed its disposable Docker project and volume afterward. The initial run
had 32 passes and one QA fixture failure: a mongosh document round trip changed
numeric BSON types before the duplicate-key check. The final test uses a
server-side copy, preserving BSON types; database validation was not weakened.

The isolated real-input case produced 1,758 daily summaries and 318 reactions:
62 Form 8-K + 6 Form 10-K + 18 Form 10-Q + 20 announcements, each with three
windows. Independently aligned source counts identify one final SEC Form 144
accepted after market close on December 14, 2026, whose effective December 15
session has no available price row. It is counted as outside market coverage,
not silently discarded or forced into December 14. This leaves 1,002 effective
SEC filing references on available daily market rows and all 20 announcements.

The complete existing Silver business documents remained identical through
Gold generation, repeated Gold and combined-stage execution. Both dry runs
preserved all eight collections. Synthetic fault tests passed for partial
writes, stale revision/content, shared lock contention, readiness gates and
post-pointer audit recovery. This evidence concerns the isolated project;
development publication evidence is recorded separately by the main agent.
