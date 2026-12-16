# MVP 1.0 architecture

Exactly five application services form a local unattended descriptive analytics platform. Python 3.12 ETL and locked dependencies run in ARM64-compatible Docker images. MongoDB remains authenticated standalone with existing named-volume persistence. No AI, predictions, sentiment or external orchestration is introduced.

```mermaid
flowchart LR
    P[Three external HTTPS sources] --> E[Extractor + scheduler]
    E --> B[Host Bronze bind mount]
    B -->|read only| T[Transformer + scheduler]
    T --> M[(MongoDB Silver, Gold, control)]
    E --> O[Bounded monitoring volume]
    T --> O
    O -->|read only| A[Analytics REST API]
    M -->|read-only account| A
    A --> D[Streamlit dashboard]
    D --> U[Browser]
```

Extractor remains independent of MongoDB. Transformer waits only for database health, not extraction completion. Analytics API joins backend/frontend networks; dashboard joins only frontend and has no database credentials or local data access. Published-generation filtering remains mandatory.

```mermaid
sequenceDiagram
    participant C as Extractor cron
    participant Q as Bounded source queue
    participant E as Existing extraction coordinator
    participant B as Bronze
    C->>Q: Enqueue due source(s), coalesce duplicates
    Q->>E: Attempt existing exclusive lock
    alt Manual extraction owns lock
        E-->>Q: Retain pending sources for retry
    else Lock available
        E->>E: HTTPS retries, source validation, checksum
        E->>B: Publish immutable new snapshot or reuse identical bytes
        E->>B: Atomically publish final batch manifest
        E-->>Q: Source results and bounded status update
    end
```

```mermaid
sequenceDiagram
    participant C as Transformer cron
    participant B as Finalized Bronze manifests
    participant S as Silver and control
    participant G as Gold generations
    C->>C: Acquire shared writer lock
    C->>B: Discover and verify referenced snapshots
    C->>S: Inspect identities, versions, review and recovery
    alt No useful work
        C->>C: Update monitoring only
    else Review required
        C->>C: Report blocked; never override review
    else Eligible work
        C->>S: Reuse idempotent Silver/recovery orchestration
        C->>S: Require clean consistent Silver
        C->>G: Build and verify isolated generation if needed
        C->>S: Atomic conditional publication pointer
    end
```

```mermaid
sequenceDiagram
    participant D as Data Pipeline page
    participant A as Read-only REST API
    participant O as Atomic monitoring files
    participant M as Published Gold and controls
    loop Page active, every 30 seconds
        D->>A: GET scheduling status
        A->>O: Read bounded validated status
        A-->>D: Health, next run, freshness, history
    end
    D->>A: GET pipeline/analytics projections
    A->>M: Capture active generation and query authorized collections
    A-->>D: Typed generation-consistent projections
```

Five long-running services are the scheduled deployment; ETL one-shot commands remain available. Scheduler status is bounded independently of immutable audit history. Startup checks and coalescing avoid uncontrolled catch-up after laptop sleep. Original source coverage, retrospective content availability and adjusted-price provenance limitations remain. See [scheduling operations](scheduling.md) and [validation evidence](scheduling-validation.md).
