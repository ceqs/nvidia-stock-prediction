# Approved architectural decisions

The Product Owner approved the Bronze extraction MVP and these decisions on 2026-12-16. The long-term NVIDIA direction-prediction research remains deferred; no improvement from additional sources is assumed.

| Decision | Implemented now | Future scope |
| --- | --- | --- |
| Four-container Data Engineering MVP | Extractor | Transformer, MongoDB and Streamlit dashboard |
| Lightweight Python ETL | Python 3.12, uv.lock, httpx, DuckDB Parquet validation, defusedxml | Cleaning, integration and analytical aggregation |
| Filesystem Bronze | Original files under ./data/bronze, bind-mounted at /data/bronze | Transformer mounts Bronze read-only |
| Immutable original snapshots | Preserve original downloaded bytes; never reserialize or overwrite completed snapshots | Host backup/retention policy needs review |
| SHA-256 content deduplication | Verify persisted bytes and reuse valid matching snapshots per source | Business-record deduplication belongs to Silver |
| Metadata sidecars | Portable paths, counts, date bounds, provenance and checksums | Downstream lineage references |
| Atomic extraction batch manifests | Contract 1.0; final manifests are the publication boundary | Future transformer consumes successful references |
| Independent source execution | Individual CLI adapters and isolated batch failures; process lock | Additional orchestration only when authorized |
| MongoDB for Silver and Gold | No MongoDB service or Bronze payload persistence | One instance/application database for Silver, Gold and operational controls |
| Manual extraction before scheduling | One-shot Docker Compose commands | Automatic scheduling pending downstream validation |
| AI and ML deferred | No AI/ML packages or services | Sentiment, training, predictions and model registry require future authorization |

## Approved sources

- Hugging Face AmirTrader/YahooFinance: original NVDA daily Parquet snapshot.
- SEC EDGAR: NVIDIA main submissions JSON, CIK 0001045810. Historical indexes and individual documents are not downloaded.
- NVIDIA Newsroom: original press-release RSS/XML feed. Historical HTML scraping is not implemented.

Tiingo/GDELT proposals are superseded for the MVP. SEC requests require genuine user-supplied identification, conservative serial pacing and Retry-After handling; contact details remain in ignored local configuration.

## Closure checkpoint

Preserve the validated implementation and real Bronze files. Recheck existing offline tests, Docker persistence, shared schemas and source-file integrity without additional live downloads. Explicitly review and stage intended files for the local baseline commit on the existing branch. No push, new branch or downstream implementation is authorized. Acceptance evidence and limitations are recorded in bronze-validation.md.
