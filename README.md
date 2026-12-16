# NVIDIA Stock Prediction — Data Engineering MVP

The long-term research objective is next-trading-session NVIDIA stock direction prediction. The approved current strategy is to establish a functional Data Engineering pipeline with real external data first. AI/ML is deferred; additional sources are not assumed to improve future predictions.

## Current scope

The Product Owner has approved the implemented one-shot Python Bronze extractor. The future MVP has four containers: extractor, transformer, MongoDB and Streamlit dashboard. Transformer, MongoDB and dashboard are not implemented yet. FinBERT, sentiment API, ML service, training, predictions, model registry and scheduling are deferred. Apache Airflow is excluded.

Bronze implementation and real-source validation are complete and approved. The closure checkpoint establishes a local Git baseline after documentation, hygiene and regression checks. MongoDB, transformer, Silver/Gold, dashboard and scheduling still require separate authorization; no remote push is authorized. See [project status](docs/project-status.md).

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

Future transformer: read Bronze and manifests read-only, write normalized MongoDB Silver, then integrate/aggregate Gold. Future dashboard: read Gold and operational metadata. See [contract 1.0](contracts/bronze/README.md), [metadata schema](contracts/bronze/extraction-metadata.schema.json), and [manifest schema](contracts/bronze/batch-manifest.schema.json).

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
docker-compose.yml           extractor only
.env.example                 safe configuration template
```

Main owns architecture/contracts/root Compose/environment/docs/integration. Native extractor owns its service and unit tests; native QA owns integration/e2e tests and independent review. Other services require future authorization. All seven custom agents were natively validated in Phase 1/1.5. See [AGENTS.md](AGENTS.md), [decisions](docs/decisions.md) and [open questions](docs/open-questions.md).
