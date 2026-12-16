# Project Instructions

## Purpose and research integrity
- Long-term research (deferred beyond the Data Engineering MVP): investigate next-trading-session NVIDIA stock direction: UP for an increase and DOWN for a decrease. Resolve unchanged prices, price basis, prediction cutoff, and trading-calendar alignment during specification review.
- Compare historical market data alone against additions of financial news sentiment and corporate announcements. Evaluate objectively; do not assume additional sources improve performance.
- Write all documentation and source code in English.

## Approved Data Engineering MVP (current authorization)
- Product Owner approved the completed MVP 1.0. Current authorization is final repository hygiene, documentation consistency, regression validation and one local Git commit. Preserve all implementation and running data. Do not change application functionality, stop services, create/switch branches, tag, amend, or push.
- Exactly five application services: extractor, transformer, mongodb, analytics-api and dashboard. APScheduler runs inside ETL services; no external orchestrator or additional scheduler container. Existing one-shot commands remain supported. Dashboard remains REST-only; API remains database read-only.
- Sources: Hugging Face AmirTrader/YahooFinance NVDA Parquet, SEC EDGAR NVIDIA main submissions JSON (CIK 0001045810), NVIDIA Newsroom RSS/XML. Tiingo and GDELT are superseded for the MVP.
- Bronze is immutable original files under ./data/bronze mounted at /data/bronze, with sidecars and atomic batch manifests. Never store Bronze payloads in MongoDB or rewrite downloaded bytes.
- Transformer reads Bronze read-only and writes Silver to one MongoDB application database. The Gold stage consumes validated Silver, publishes a consistent generation and never reads Bronze for analytics; the dashboard reads only REST projections from analytics-api and receives no MongoDB credentials or Bronze mounts.
- FinBERT, sentiment-api, ml-service, prediction training/inference, model registry are deferred. Apache Airflow remains excluded.
- SEC requests require user-supplied genuine identifying SEC_USER_AGENT; never invent or transmit placeholder contacts. Do not persist contact headers or signed URLs in logs/metadata.
- Main owns Bronze contract 1.0, MongoDB physical contract 1.2, transformation contract 1.0.0, root Compose/environment/docs/integration. Transformer owns services/transformer. MongoDB agent owns services/mongodb initialization and definitions. Extractor owns services/extractor including unit tests and Dockerfile. QA owns tests/integration and tests/e2e; no production edits during reviews. Preserve all specialized agent configurations.
- Bronze, MongoDB, Silver, Gold, analytics API, dashboard and scheduling are complete. One final local MVP baseline commit is authorized after validation; no push, tag or branch changes.

## Spec-Driven Development
- Follow the approved scope and review checkpoints documented in README.md and docs/project-status.md. Use reviewed shared contracts; explicit Product Owner authorization supersedes the earlier planning phase sequence.
- For each phase, define objectives, deliverables, acceptance criteria, validation evidence, and explicit review checkpoints. Stop at required review gates before advancing.
- Treat proposed technologies, library versions, source coverage, endpoints, and formats as provisional until validated. Measure actual available coverage during authorized Bronze extraction; do not claim a three-to-five-year guarantee.
- Keep changes within the authorized phase and scope. Do not install dependencies, download data or models, create branches, commit, or push without authorization.

## Architecture and data
- Target five MVP services: extractor, transformer, mongodb, analytics-api and dashboard; sentiment-api and ml-service are deferred. Use Docker Compose, lightweight Python ETL, uv, one MongoDB instance, and one application database. Do not introduce Apache Airflow.
- Support local macOS development and CPU execution; keep infrastructure reproducible and lightweight.
- Use filesystem Bronze for original files and extraction metadata, implemented MongoDB Silver for cleaning/normalization/business deduplication, and Gold for integrated descriptive analytics. Sentiment enrichment, predictive features and predictions are deferred. Persistent control collections hold operational metadata.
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
| `analytics_api` | FastAPI Backend Engineer | `services/analytics-api/` |
| `dashboard` | Streamlit and Data Visualization Engineer | `services/dashboard/` |
| `qa` | Quality Assurance and Integration Engineer | `tests/integration/`, `tests/e2e/` |

- These are development agents, not application services. Future ownership does not authorize creating directories or starting implementation.
- The main agent owns requirements, specifications, architecture, shared contracts, repository-level configuration and documentation, Docker Compose, sequencing, integration, reviews, consolidated reporting, and conflict resolution.
- When requested, explicitly delegate independent tasks to the configured custom agents and collect all results before reporting. Use bounded parallel batches within runtime concurrency limits; do not substitute generic agents when validating custom-agent discovery.
- Each delegation must identify the approved task, scope, permitted files, shared contract versions where available, acceptance criteria, and whether work is read-only. Report unavailable custom-agent selection explicitly.
- Specialized agents must not spawn further agents or modify another agent's owned files without explicit main-agent coordination. Service-specific tests stay with their service owner; QA owns integration and end-to-end tests and must not edit production code during reviews.
- Report dependencies, contract changes, blockers, and ownership conflicts to the main agent before making cross-service edits. The main agent resolves the decision and coordinates affected owners before integration.
- Agent reports must include identity, assigned task, work performed, findings, files changed, validation evidence, dependencies/blockers, and recommendations. Separate verified results from assumptions and unverified runtime behavior.
