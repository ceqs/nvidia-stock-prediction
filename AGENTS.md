# Project Instructions

## Purpose and research integrity
- Long-term research (deferred beyond the Data Engineering MVP): investigate next-trading-session NVIDIA stock direction: UP for an increase and DOWN for a decrease. Resolve unchanged prices, price basis, prediction cutoff, and trading-calendar alignment during specification review.
- Compare historical market data alone against additions of financial news sentiment and corporate announcements. Evaluate objectively; do not assume additional sources improve performance.
- Write all documentation and source code in English.

## Approved Data Engineering MVP (current authorization)
- Product Owner approved the Data Engineering MVP and accepted the Bronze extraction implementation. Current authorization is documentation closure, repository hygiene, existing offline/Docker persistence checks and one local Git baseline commit; do not perform additional live downloads during closure.
- Current deliverable is only the filesystem Bronze extractor. Future MVP containers: extractor, transformer, mongodb and dashboard. Do not implement the other three services in this task.
- Sources: Hugging Face AmirTrader/YahooFinance NVDA Parquet, SEC EDGAR NVIDIA main submissions JSON (CIK 0001045810), NVIDIA Newsroom RSS/XML. Tiingo and GDELT are superseded for the MVP.
- Bronze is immutable original files under ./data/bronze mounted at /data/bronze, with sidecars and atomic batch manifests. Never store Bronze payloads in MongoDB or rewrite downloaded bytes.
- Future transformer reads Bronze read-only and writes Silver/Gold to one MongoDB application database; dashboard reads Gold and operational metadata.
- FinBERT, sentiment-api, ml-service, prediction training/inference, model registry and automatic scheduling are deferred. Apache Airflow remains excluded.
- SEC requests require user-supplied genuine identifying SEC_USER_AGENT; never invent or transmit placeholder contacts. Do not persist contact headers or signed URLs in logs/metadata.
- Main owns contracts/bronze version 1.0, root Compose/environment/docs/integration. Extractor owns services/extractor including unit tests and Dockerfile. QA owns tests/integration and tests/e2e; no production edits during reviews. Preserve all specialized agent configurations.
- Bronze is approved. Create the authorized local baseline commit on the existing branch, then stop. MongoDB, transformer, Silver/Gold, dashboard and scheduling need separate authorization. Do not push or create branches.

## Spec-Driven Development
- Follow the approved scope and review checkpoints documented in README.md and docs/project-status.md. Use reviewed shared contracts; explicit Product Owner authorization supersedes the earlier planning phase sequence.
- For each phase, define objectives, deliverables, acceptance criteria, validation evidence, and explicit review checkpoints. Stop at required review gates before advancing.
- Treat proposed technologies, library versions, source coverage, endpoints, and formats as provisional until validated. Measure actual available coverage during authorized Bronze extraction; do not claim a three-to-five-year guarantee.
- Keep changes within the authorized phase and scope. Do not install dependencies, download data or models, create branches, commit, or push without authorization.

## Architecture and data
- Target four MVP services: extractor, transformer, mongodb, and dashboard; sentiment-api and ml-service are deferred. Use Docker Compose, lightweight Python ETL, uv, one MongoDB instance, and one application database. Do not introduce Apache Airflow.
- Support local macOS development and CPU execution; keep infrastructure reproducible and lightweight.
- Use filesystem Bronze for original files and extraction metadata; future MongoDB Silver for cleaning/normalization/business deduplication and Gold for integrated analytics. Sentiment enrichment, predictive features and predictions are deferred. Future control collections hold operational metadata.
- Preserve lineage and batch tracking. Design idempotent processing, error handling, retries, and data quality validation across services.
- Use UTC timestamps and distinguish event time, source publication time, and availability/ingestion time. Prevent future information from entering features; use time-aware evaluation and fit preprocessing only on training data.
- Version features and models and record data, configuration, and evaluation provenance for reproducibility.
- Keep credentials, downloaded datasets, generated models, and local runtime artifacts out of Git. Preserve uv.lock, .env.example, and intentional test fixtures; examples and fixtures must contain no real secrets.

## Coordination and ownership
- The main agent is Lead Software Architect, Technical Coordinator, shared contract owner, integration owner, Docker Compose owner, and technical reviewer.
- Project-scoped custom development agents are defined in `.codex/agents/*.toml`. Configuration presence is not proof of runtime discovery or successful invocation.
- Establish and review shared contracts before parallel implementation. Route cross-service changes through the main agent.
- Do not create or spawn specialized agents until the relevant phase is explicitly authorized.
- Validate changes with checks appropriate to their scope. Report evidence, limitations, unresolved decisions, and working tree status at review checkpoints.

### Custom agent ownership

| Configured name | Role | Future owned directories |
| --- | --- | --- |
| `extractor` | Data Extraction Engineer | `services/extractor/` |
| `transformer` | Data Transformation and Feature Engineering Engineer | `services/transformer/` |
| `mongodb` | MongoDB Database Engineer | `services/mongodb/` |
| `sentiment` | NLP and Sentiment Analysis Engineer | `services/sentiment-api/` |
| `machine_learning` | Machine Learning Engineer and Data Scientist | `services/ml-service/` |
| `dashboard` | Streamlit and Data Visualization Engineer | `services/dashboard/` |
| `qa` | Quality Assurance and Integration Engineer | `tests/integration/`, `tests/e2e/` |

- These are development agents, not application services. Future ownership does not authorize creating directories or starting implementation.
- The main agent owns requirements, specifications, architecture, shared contracts, repository-level configuration and documentation, Docker Compose, sequencing, integration, reviews, consolidated reporting, and conflict resolution.
- When requested, explicitly delegate independent tasks to the configured custom agents and collect all results before reporting. Use bounded parallel batches within runtime concurrency limits; do not substitute generic agents when validating custom-agent discovery.
- Each delegation must identify the approved task, scope, permitted files, shared contract versions where available, acceptance criteria, and whether work is read-only. Report unavailable custom-agent selection explicitly.
- Specialized agents must not spawn further agents or modify another agent's owned files without explicit main-agent coordination. Service-specific tests stay with their service owner; QA owns integration and end-to-end tests and must not edit production code during reviews.
- Report dependencies, contract changes, blockers, and ownership conflicts to the main agent before making cross-service edits. The main agent resolves the decision and coordinates affected owners before integration.
- Agent reports must include identity, assigned task, work performed, findings, files changed, validation evidence, dependencies/blockers, and recommendations. Separate verified results from assumptions and unverified runtime behavior.
