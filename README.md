# NVIDIA Stock Prediction — Data Engineering MVP

The long-term research objective is next-trading-session NVIDIA stock direction prediction. The approved current strategy is to establish a functional Data Engineering pipeline with real external data first. AI/ML is deferred; additional sources are not assumed to improve future predictions.

## Current scope

The Product Owner has approved the implemented one-shot Python Bronze extractor. The future MVP has four containers: extractor, transformer, MongoDB and Streamlit dashboard. MongoDB infrastructure, Silver and Gold are approved; three operational Docker services provide the manual pipeline. Dashboard remains deferred. FinBERT, sentiment API, ML service, training, predictions, model registry and scheduling are deferred. Apache Airflow is excluded.

Bronze implementation and real-source validation are complete and approved at baseline `77e3fee6cf2ede2ec7fd5eb5b07b61366ec1b4d6`. The Product Owner authorized MongoDB storage infrastructure and database tests. The Product Owner approved the completed manual pipeline and authorized a local repository baseline. Dashboard and scheduling remain deferred. No remote push or new branch is authorized. See [project status](docs/project-status.md).

## Sources

| Source | Payload | Scope |
| --- | --- | --- |
| [AmirTrader/YahooFinance](https://huggingface.co/datasets/AmirTrader/YahooFinance) | NVDA daily Parquet | Original binary file; inspect schema, rows and date range |
| [SEC EDGAR submissions](https://data.sec.gov/submissions/CIK0001045810.json) | NVIDIA main JSON, CIK 0001045810 | Recent arrays only; no extra historical indexes or documents |
| [NVIDIA Newsroom](https://nvidianews.nvidia.com/cats/press_release.xml) | RSS 2.0/XML | Available feed items only; no historical HTML scraping |

Tiingo and GDELT are superseded for this MVP. Source snapshots do not guarantee three-to-five-year history. The RSS feed has limited retention; the SEC main JSON is not the full filings archive; Hugging Face is a third-party snapshot, not an assured current daily feed.

## Storage and contracts

The extractor stores original bytes under `./data/bronze`, bind-mounted at `/data/bronze`. No Bronze payloads go into MongoDB. Source directories use UTC extraction-date partitions and unique timestamp/batch filenames. Sidecars record SHA-256, source URL, sizes, counts and dates. Final atomic manifests under `_manifests/` are the consumer publication boundary.

Identical valid bytes reuse the existing snapshot and sidecar with an `UNCHANGED` result in a new manifest. No business record deduplication occurs here. Failed sources do not prevent others running. A process lock rejects overlapping runs against the same root. Interrupted runs can leave unreferenced files; consumers ignore anything not referenced by a final manifest. No automatic retention or deletion.

Transformer: read Bronze and manifests read-only and write normalized MongoDB Silver. The Gold stage reads validated Silver and publishes generation-scoped descriptive analytics. Future dashboard: read Gold and operational metadata. See [contract 1.0](contracts/bronze/README.md), [metadata schema](contracts/bronze/extraction-metadata.schema.json), and [manifest schema](contracts/bronze/batch-manifest.schema.json).

## Manual Docker execution

Requires Docker with Compose. Python 3.12 and locked uv dependencies run inside a native-compatible Linux image; no global Python installation is needed. From the repository root:

```sh
cp .env.example .env  # only when .env does not already exist
# Edit SEC_USER_AGENT in .env with your genuine project/organization and contact email.
docker compose build extractor
docker compose run --rm extractor --help
docker compose run --rm extractor --source all
docker compose run --rm extractor --source huggingface
docker compose run --rm extractor --source sec
docker compose run --rm extractor --source nvidia
```

The default is `--source all`. Each invocation terminates. Files remain on the host after `--rm` removes the container. Never overwrite an existing local `.env`. Do not paste the real SEC identity into tracked files or reports. Missing or placeholder SEC identity fails before any SEC request. Follow [SEC fair-access guidance](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data); this extractor sends serial requests with conservative spacing and respects Retry-After.

Exit codes: `0` all requested sources completed/unchanged; `2` partial success; `1` all failed; `3` lock contention or fatal storage/configuration failure. A source may be unavailable independently of implementation correctness.

Configurable variables are in `.env.example`. `HTTP_MAX_RETRIES` counts retries after the first request. If Retry-After exceeds the delay budget, extraction fails without retrying too soon. TLS verification remains enabled. No endpoint substitutions or automatic scheduling.

## Local offline tests

```sh
cd services/extractor
uv sync --frozen --group dev --python 3.12
uv run --frozen pytest tests ../../tests/integration -q
```

Offline tests use synthetic fixtures and mocked HTTP; they do not prove provider availability. Live and Docker checks are separate and opt-in. See [validation evidence](docs/bronze-validation.md) and [service guide](services/extractor/README.md).

## Repository structure

```text
.codex/agents/                seven retained specialist development agents
contracts/bronze/             schemas and shared consumer contract
docs/                         status, decisions and unresolved questions
services/extractor/           implementation, Dockerfile, uv.lock, unit tests
tests/integration/            independent acceptance tests
tests/e2e/                    opt-in Docker persistence checks
data/bronze/                 ignored host raw snapshots, sidecars and manifests
services/mongodb/            BSON schemas, indexes, roles and reconciliation
contracts/mongodb/           physical database contract 1.2
services/transformer/         one-shot Silver and Gold processing
contracts/transformation/     snapshot, correction and recovery contract
docker-compose.yml           extractor, MongoDB and transformer
.env.example                 safe configuration template
```

Main owns architecture/contracts/root Compose/environment/docs/integration. Native extractor owns its service and unit tests; native QA owns integration/e2e tests and independent review. Dashboard implementation requires future authorization. All seven custom agents were natively validated in Phase 1/1.5. See [AGENTS.md](AGENTS.md), [decisions](docs/decisions.md) and [open questions](docs/open-questions.md).

## MongoDB infrastructure

Official `mongo:8.0.40-noble`, native ARM64 on the validated host, authenticated standalone database `nvidia_analytics`. Data persists in the Compose-scoped `mongodb_data` named volume. Host access is `127.0.0.1:${MONGODB_PORT:-27017}`; internal access is `mongodb:27017`. The extractor has no MongoDB dependency, and starting MongoDB does not run extraction.

Supply the six MongoDB identity/password variables from `.env.example` in ignored `.env`; keep the existing SEC identification. Never overwrite an existing `.env`. This implementation generated strong local development passwords only for missing credentials; no actual values appear in tracked files. Use separate admin, transformer and dashboard credentials.

```sh
docker compose config --quiet
docker compose up -d mongodb
docker compose ps
docker compose logs mongodb
docker compose exec -T mongodb mongosh --quiet --nodb /opt/nvidia-mongodb/reconcile.js
docker compose run --rm extractor --help

# Isolated real-container tests; do not use down -v on the development project.
RUN_MONGODB_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_mongodb_infrastructure.py -q
```

MongoDB initialization creates empty business collections and the operational pipeline-state singleton. The authorized transformer subsequently populates Silver and Gold; see their validation reports for current counts. Initialization never drops collections or resets that singleton. Explicit reconciliation also works on existing volumes; inspect conflicts and plan migrations rather than deleting data.

See [MongoDB operations and Compass instructions](services/mongodb/README.md), [physical contract](contracts/mongodb/README.md), [design](docs/mongodb-design.md) and [validation](docs/mongodb-validation.md). Full Compose config output contains expanded local configuration; use `config --quiet` when sharing diagnostics.

## Bronze-to-Silver execution

The transformer uses Python 3.12 and locked uv dependencies. It reads only finalized manifest references and verifies original sizes/checksums. It connects with the collection-scoped transformer user; no administrative credentials are passed to it. Bronze and its contract mount read-only; a separate named volume coordinates one-shot writers. MongoDB must be healthy before the transformer runs. The extractor is never triggered by transformation.

```sh
docker compose exec -T mongodb mongosh --quiet --nodb /opt/nvidia-mongodb/reconcile.js
docker compose build transformer
docker compose run --rm transformer --help
docker compose run --rm transformer --stage silver --dry-run
docker compose run --rm transformer --stage silver
docker compose run --rm transformer --stage silver --source all
docker compose run --rm transformer --stage silver --source huggingface
docker compose run --rm transformer --stage silver --source sec
docker compose run --rm transformer --stage silver --source nvidia
```

Initial transformation version is 1.0.0. Content processing identity is source/checksum/version, separate from extraction batch and business identity. Completed snapshots are skipped; guarded business upserts preserve newer corrections. Interrupted work remains marked dirty until replay reconciles the saved plan. A successful Silver change marks Gold refresh pending but never publishes Gold.

See [transformer guide](services/transformer/README.md), [shared contract](contracts/transformation/README.md) and [actual Silver validation](docs/silver-validation.md). Gold execution is described below. Existing .env credentials are reused unchanged; only transformer credentials enter the transformer container.

## Silver-to-Gold execution

Gold consumes clean, validated Silver without downloading data or using Bronze for analytics. It preserves all market sessions, calculates adjusted-price indicators, independently aggregates source events and produces descriptive 1D/3D/5D reactions. A shared writer lock and conditional publication keep incomplete generations invisible. Only the pipeline-state active generation is readable as current analytics.

```sh
docker compose build transformer
docker compose run --rm transformer --stage gold --dry-run
docker compose run --rm transformer --stage gold
docker compose run --rm transformer --stage all
```

A valid unchanged generation is reused. The combined stage runs Silver first and Gold only when Silver is ready. No new container, scheduling, predictions or dashboard is introduced. See [metric definitions](docs/gold-metrics.md), [Gold execution evidence](docs/gold-validation.md) and [Gold contract](contracts/transformation/gold.md). Historical and incomplete generations are retained; readers must filter by the published generation.

## Approved initial dataset baseline

Three operational services (extractor, mongodb, transformer) process three heterogeneous sources (Parquet, JSON, RSS/XML). Bronze retains immutable host files; MongoDB persists Silver, Gold and processing control. Manual ETL supports idempotent snapshot processing and atomic Gold generation publication. Extractor and transformer are one-shot services; only MongoDB remains continuously running.

| Validated initial dataset result | Count |
| --- | ---: |
| Bronze business records across three unique source snapshots | 2,781 |
| Silver documents | 2,781 |
| Active Gold daily summaries | 1,758 |
| Active Gold market reactions | 318 |
| Total active Gold documents | 2,076 |
| Eligible source event records | 106 |
| Completed reactions (READY) | 316 |
| Pending reactions | 2 |
| Passing automated tests | 207 |

These are measured initial-dataset acceptance results, not application constants. Future processing must derive counts from actual inputs; never hardcode these values into business logic. Bronze counts are rows/items reconstructed from the three unique original files, not counts of files, metadata or repeated manifest references. See [baseline closure evidence](docs/project-status.md#manual-pipeline-baseline-closure--2026-12-16).
