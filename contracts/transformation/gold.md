# Silver-to-Gold contract 1.0.0

The existing Python transformer has independent `silver`, `gold` and sequential `all` stages. Gold uses [physical MongoDB contract 1.2](../mongodb/README.md), the existing transformer credentials and shared writer lock. It reads no raw files for analytics. No Gold-specific container or external extraction is introduced.

## Inputs and outputs

Read current Silver rows by active_silver_generation and active_transformation_version, plus source processing ledgers and pipeline state. Require clean Silver, no active recovery, no review requirement and nonempty market data. The existing unique business identities remain authoritative. Input fingerprint covers the complete consumed Silver/ledger contents, relevant state, calculation version and pinned calendar version.

Build one gold_daily_summary per available NVDA market session and one gold_market_reactions per eligible source event/window, all scoped by a fresh generation ID. Exact financial, temporal and coverage rules are in [gold-metrics.md](../../docs/gold-metrics.md). Ratios are unrounded Double values, volume is Long, instants are UTC Dates and sessions are civil strings. Strict validators and existing unique indexes remain enabled. Legacy nullable SMA50/annualized-volatility fields are null compatibility placeholders.

## Publication protocol

```mermaid
sequenceDiagram
    participant T as Transformer
    participant S as Silver and control
    participant G as Gold generations
    T->>T: Acquire shared writer lock
    T->>S: Check readiness and capture input fingerprint
    T->>G: Verify current generation contents
    alt Same inputs/version and valid generation
        T-->>T: Skip rebuild
    else Refresh required
        T->>S: Record RUNNING Gold execution
        T->>G: Write new isolated generation in batches
        T->>G: Verify counts and persisted content hashes
        T->>S: Re-read Silver and verify fingerprint/readiness
        T->>S: Conditional atomic publication pointer update
        T->>S: Finalize execution audit
    end
    T->>T: Release writer lock
```

The publication predicate binds captured cas_revision, silver_revision, transformation version, Silver generation and prior Gold pointer, and requires clean, non-recovery, non-review state. Success sets active_gold_generation and active_calculation_version, clears gold_refresh_pending and increments cas_revision. It does not modify Silver or publish an incomplete generation. All supported writers must share the same state volume; this is a local single-writer protocol, not distributed locking.

## Recovery and idempotency

A failure before publication preserves the previous pointer, leaves refresh pending and records a sanitized execution failure. Incomplete generations remain physical but invisible to compliant readers. Retry builds a fresh isolated generation, without deleting historical or failed data. A process killed during build leaves a RUNNING execution that can be classified INTERRUPTED under the next exclusive writer. Publication is the commit boundary; audit failure after publication must not roll back a valid pointer. Read persisted generation hashes/counts, not an audit status alone, to establish integrity.

A valid active generation with unchanged input fingerprint and calculation version is reused. Corruption or incompleteness prevents that shortcut. Gold never changes Silver business records, source processing identities or Bronze. The full rebuild strategy prioritizes reproducibility over premature incremental complexity.

## Dry run and combined stage

Dry-run validates readiness, reads inputs, builds proposed results and reports counts without writing business or control records. It may acquire the filesystem writer lock. `--stage all` executes Silver and then Gold under shared coordination, stopping if Silver fails or remains unready. In combined dry-run, Gold can only analyze the currently persisted ready Silver, not hypothetical unpersisted Silver changes; the summary explicitly states this limitation.

Dashboard readers capture active_gold_generation once and filter both collections by that ID. They must never infer publication from latest timestamps or sum across generations. Retention and dashboard implementation require separate authorization.
