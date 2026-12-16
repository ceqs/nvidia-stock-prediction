> Baseline closure: MongoDB, Silver and Gold are now Product Owner approved. This report preserves its original phase-specific evidence and counts. Current populated state and closure regression/integrity results are in [project status](project-status.md#manual-pipeline-baseline-closure--2026-12-16). Earlier no-commit or empty-collection statements describe that original checkpoint.

# Bronze-to-Silver validation — 2026-12-16

## Outcome

Implemented and validated the third container: one-shot Python Bronze-to-Silver transformation. Actual existing Bronze snapshots were loaded into development MongoDB only after offline and isolated Docker tests passed. **2,781 real Silver documents** are preserved for inspection. Gold remains empty; no Gold computation/publication, dashboard, scheduling, AI/ML, source downloads, commits or pushes occurred.

The development MongoDB container remains healthy. All 35 protected files, including all 14 Bronze files, extractor code/tests/dependencies and Bronze contracts, retain their original SHA-256. The complete existing ignored .env file is unchanged. Existing uncommitted MongoDB work and Prompt 09 documentation were retained.

## Native agents and ownership

| Custom type | Execution identifier | Responsibility |
| --- | --- | --- |
| transformer | /root/silver_impl | services/transformer application, source normalization, persistence, CLI, Dockerfile, lockfile, service tests and README |
| mongodb | /root/silver_db_review | Independent persistence/recovery review; approved additive physical contract 1.1 |
| qa | /root/silver_impl_qa | Independent synthetic fixtures, isolated integration tests, actual-input acceptance and failure review |

All three were explicitly selected native custom types and worked concurrently after shared interfaces were established. Main owned root Compose, transformation contract, integration, final development execution and documentation consolidation.

## Architecture and build

Python 3.12.16 in an ARM64 Docker image, locked uv dependencies: PyMongo 4.20.3, DuckDB 1.5.6, defusedxml 0.7.1, jsonschema 4.26.0 and pandas_market_calendars 5.7.2. The calendar dependency brings pandas/NumPy; no AI/ML libraries are introduced. The lightweight modules combine shared source parsing and guarded repository behavior rather than duplicate nearly identical classes per source.

Final image ID: `sha256:113950ecfc15a0445041fd9f5b94db462d717d7894b0d7cf5fee059966d3ec09`, verified linux/arm64. `docker compose build transformer`, Compose validation and CLI help succeeded. Gold is not a supported stage.

Compose has exactly extractor, mongodb and transformer. Transformer waits for MongoDB health, connects to mongodb:27017/nvidia_analytics with its existing application account, mounts ./data/bronze at /data/bronze read-only and Bronze schemas read-only. A separate transformer_state named volume provides the shared POSIX writer lock. It receives no admin or SEC credentials and cannot trigger extraction.

See [shared transformation contract](../contracts/transformation/README.md), [service operations](../services/transformer/README.md), [data dictionary](data-dictionary.md) and [physical contract](../contracts/mongodb/README.md). Contract 1.1 adds optional typed execution summaries, source results, Gold-refresh flag and recovery-plan pointer; existing strict validation, indexes and role boundaries remain active.

## Pre-load checks and dry run

MongoDB was healthy; every Silver/Gold business collection was empty. Existing controls held only the pipeline singleton. No unexpected pre-existing business data was present or removed. Original raw sizes and SHA-256 values matched all three sidecars.

Actual discovery: **7 finalized manifests, 11 successful references, 3 unique snapshots, 2 historical failed SEC extraction results**. Values are measured, not production constants. Historical failures were counted as observations and did not fail transformation. An UNCHANGED reference did not prevent first-time processing.

Dry-run completed and predicted 2,781 inserts, zero updates/rejections/errors. Before/after canonical full-document hashes matched for **all eight collections**, including controls. Its console-only execution identifier was not persisted as an execution record. The test suite also verifies dry-run operation estimates across overlapping historical corrections.

## Actual first and second executions

Both commands were `docker compose run --rm transformer --stage silver`; both exited 0 with COMPLETED status.

### First execution

Execution ID: `bd6d097b-2e5a-4aee-8e35-53269b7f8518`. UTC start: 2026-12-16T14:20:36.345000; completion: 2026-12-16T14:20:37.399000. Version: `1.0.0`.

| Source | Records read for processing | Inserted | Updated | Unchanged comparisons | Rejected | Failed | Snapshots skipped |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| huggingface | 1758 | 1758 | 0 | 0 | 0 | 0 | 0 |
| sec | 1003 | 1003 | 0 | 0 | 0 | 0 | 0 |
| nvidia | 20 | 20 | 0 | 0 | 0 | 0 | 0 |
### Second execution

Execution ID: `7c82cdb0-ca10-4d23-93ab-b040f7862720`. UTC start: 2026-12-16T14:21:29.169000; completion: 2026-12-16T14:21:29.172000. Version: `1.0.0`.

| Source | Records read for processing | Inserted | Updated | Unchanged comparisons | Rejected | Failed | Snapshots skipped |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| huggingface | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| sec | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| nvidia | 0 | 0 | 0 | 0 | 0 | 0 | 1 |

Second-run record counters are zero because all three completed processing identities were skipped. The service still revalidates input integrity and parses source structure before skipping; these counters describe processing work, not physical file reads. It did not perform 2,781 unnecessary unchanged upserts.

Canonical hashes of complete Silver documents match between the two runs, including creation/update timestamps, revision, lineage and business fields. Pipeline state, processed-file ledger contents, errors and both Gold collections also match. Only the second execution audit was appended. Independent business-key grouping found zero duplicate groups in all three Silver collections.

## Final eight-collection counts

| Collection | Documents |
| --- | ---: |
| silver_market_prices | 1758 |
| silver_sec_filings | 1003 |
| silver_announcements | 20 |
| gold_daily_summary | 0 |
| gold_market_reactions | 0 |
| etl_batches | 3 |
| etl_processed_files | 3 |
| etl_errors | 0 |

The three etl_batches documents are two real execution records plus the pipeline singleton. Three completed file-processing identities correspond to the actual snapshots under version 1.0.0. There are no transformation error documents. Gold collections were never populated.

## Actual BSON validation and full-source comparisons

Database `$type` aggregation verified:

| Collection / fields | Actual stored BSON types |
| --- | --- |
| All 1,758 market rows: open/high/low/close/adjusted_close | double |
| All market volume and revision values | long |
| Market session; SEC CIK/accession/filing_date | string |
| Source extraction, SEC acceptance, RSS publication/modification | date |
| SEC filing_size_bytes | long |
| SEC report_date | string or null (316 null) |
| SEC is_xbrl_numeric | bool or null (904 null) |
| Announcement identity_key | string |
| Announcement subtitle | string or null (8 null) |

Main independently compared every original market row's date/OHLC/adjusted close/volume against stored values; every filing's CIK/accession/form/filing/report/acceptance/package-size/primary-document and locator; and every RSS item's identity/title/publication/modification/subtitle/content reference. All **1,758 / 1,003 / 20** comparisons passed. No records were fabricated or validators bypassed to reach the expected counts.

## Data quality treatment

- 316 empty SEC report dates became null; 904 unknown numeric-XBRL flags remain null.
- The one malformed optional item-code value is retained in items_raw with null item_codes and INVALID_ITEM_CODES. It is not a rejected filing.
- All 29 amendment filings remain separate accessions.
- Seven report dates later than filing dates remain with REPORT_DATE_AFTER_FILING_DATE, rather than a blanket rejection of form-dependent dates.
- Eight empty RSS subtitles became null. All 20 publication/modification timestamp pairs remain separate, with modification later than publication.
- Literal CDATA wrappers and embedded HTML are normalized safely; scripts/styles are excluded. Full article body stays in Bronze, referenced by hash/item locator. No sentiment/classification is performed.
- Prices are not rounded; close and provider-adjusted close remain separate. NASDAQ calendar membership is validated; no returns, moving averages or volatility are calculated.

## Nine actual stored-document examples

These are **projections of actual stored documents**, not synthetic fixtures or complete insert templates. Three records per source are shown, including November 12 and November 23, 2026. Runtime IDs, source hashes and values below were read from MongoDB. Omitted fields still remain stored according to the dictionary. BSON Long/Date use Extended JSON; wrapper objects are not stored literally.

### Market prices

```json
[
  {
    "_id": "market:NVDA:2026-11-12",
    "symbol": "NVDA",
    "session": "2026-11-12",
    "open": {
      "$numberDouble": "151.00999450683594"
    },
    "high": {
      "$numberDouble": "167.13999938964844"
    },
    "low": {
      "$numberDouble": "148.8000030517578"
    },
    "close": {
      "$numberDouble": "166.19000244140625"
    },
    "adjusted_close": {
      "$numberDouble": "165.9248046875"
    },
    "volume": {
      "$numberLong": "747707600"
    },
    "adjustment_provenance": "AmirTrader/YahooFinance:adj_close",
    "source_sha256": "3cc0a70405cc9ba223ed99224d1897044f7ccfaacb5a612fd9ba7f2c4941cac5",
    "processing_id": "24f91806c509df8cdee9800a2cb3831de51d741d10ddecb40c4f4c5496fafca2",
    "source_extracted_at": {
      "$date": {
        "$numberLong": "1797425929839"
      }
    },
    "revision": {
      "$numberLong": "1"
    },
    "transformation_version": "1.0.0"
  },
  {
    "_id": "market:NVDA:2026-11-23",
    "symbol": "NVDA",
    "session": "2026-11-23",
    "open": {
      "$numberDouble": "167.0399932861328"
    },
    "high": {
      "$numberDouble": "171.5"
    },
    "low": {
      "$numberDouble": "156.92999267578125"
    },
    "close": {
      "$numberDouble": "165.0500030517578"
    },
    "adjusted_close": {
      "$numberDouble": "164.78662109375"
    },
    "volume": {
      "$numberLong": "782593300"
    },
    "adjustment_provenance": "AmirTrader/YahooFinance:adj_close",
    "source_sha256": "3cc0a70405cc9ba223ed99224d1897044f7ccfaacb5a612fd9ba7f2c4941cac5",
    "processing_id": "24f91806c509df8cdee9800a2cb3831de51d741d10ddecb40c4f4c5496fafca2",
    "source_extracted_at": {
      "$date": {
        "$numberLong": "1797425929839"
      }
    },
    "revision": {
      "$numberLong": "1"
    },
    "transformation_version": "1.0.0"
  },
  {
    "_id": "market:NVDA:2026-12-01",
    "symbol": "NVDA",
    "session": "2026-12-01",
    "open": {
      "$numberDouble": "157.0399932861328"
    },
    "high": {
      "$numberDouble": "159.97999572753906"
    },
    "low": {
      "$numberDouble": "155.57000732421875"
    },
    "close": {
      "$numberDouble": "156.6699981689453"
    },
    "adjusted_close": {
      "$numberDouble": "156.4199981689453"
    },
    "volume": {
      "$numberLong": "233019800"
    },
    "adjustment_provenance": "AmirTrader/YahooFinance:adj_close",
    "source_sha256": "3cc0a70405cc9ba223ed99224d1897044f7ccfaacb5a612fd9ba7f2c4941cac5",
    "processing_id": "24f91806c509df8cdee9800a2cb3831de51d741d10ddecb40c4f4c5496fafca2",
    "source_extracted_at": {
      "$date": {
        "$numberLong": "1797425929839"
      }
    },
    "revision": {
      "$numberLong": "1"
    },
    "transformation_version": "1.0.0"
  }
]
```

### SEC filings

```json
[
  {
    "_id": "sec:0001045810:0001045810-26-000082",
    "cik": "0001045810",
    "accession_number": "0001045810-26-000082",
    "form": "8-K",
    "is_amendment": false,
    "filing_date": "2026-11-12",
    "report_date": "2026-11-11",
    "accepted_at": {
      "$date": {
        "$numberLong": "1794491561000"
      }
    },
    "filing_size_bytes": {
      "$numberLong": "153008"
    },
    "is_xbrl_numeric": false,
    "items_raw": "5.02,9.01",
    "item_codes": [
      "5.02",
      "9.01"
    ],
    "quality_flags": [],
    "source_sha256": "12d25885a06980ee6790624db94d5076ae7ea01e266d306e958b354c2d8a4034",
    "processing_id": "2451a6d4173c0ee9dab72a7b224fd03d483e02bc3e5b4ca01aeb25cfd8cd5086",
    "bronze_locator": {
      "array_index": {
        "$numberInt": "24"
      },
      "accessionNumber": "0001045810-26-000082"
    }
  },
  {
    "_id": "sec:0001045810:0001045810-26-000090",
    "cik": "0001045810",
    "accession_number": "0001045810-26-000090",
    "form": "8-K",
    "is_amendment": false,
    "filing_date": "2026-11-23",
    "report_date": "2026-11-22",
    "accepted_at": {
      "$date": {
        "$numberLong": "1795442274000"
      }
    },
    "filing_size_bytes": {
      "$numberLong": "147395"
    },
    "is_xbrl_numeric": false,
    "items_raw": "5.02,9.01",
    "item_codes": [
      "5.02",
      "9.01"
    ],
    "quality_flags": [],
    "source_sha256": "12d25885a06980ee6790624db94d5076ae7ea01e266d306e958b354c2d8a4034",
    "processing_id": "2451a6d4173c0ee9dab72a7b224fd03d483e02bc3e5b4ca01aeb25cfd8cd5086",
    "bronze_locator": {
      "array_index": {
        "$numberInt": "20"
      },
      "accessionNumber": "0001045810-26-000090"
    }
  },
  {
    "_id": "sec:0001045810:0001696841-26-000016",
    "cik": "0001045810",
    "accession_number": "0001696841-26-000016",
    "form": "4",
    "is_amendment": false,
    "filing_date": "2026-11-23",
    "report_date": "2026-11-19",
    "accepted_at": {
      "$date": {
        "$numberLong": "1795470868000"
      }
    },
    "filing_size_bytes": {
      "$numberLong": "27726"
    },
    "is_xbrl_numeric": false,
    "items_raw": null,
    "item_codes": [],
    "quality_flags": [],
    "source_sha256": "12d25885a06980ee6790624db94d5076ae7ea01e266d306e958b354c2d8a4034",
    "processing_id": "2451a6d4173c0ee9dab72a7b224fd03d483e02bc3e5b4ca01aeb25cfd8cd5086",
    "bronze_locator": {
      "array_index": {
        "$numberInt": "19"
      },
      "accessionNumber": "0001696841-26-000016"
    }
  }
]
```

### NVIDIA announcements

```json
[
  {
    "_id": "nvidia:cbd7d968d7a9a1e5ab484b120074dbffe566b5244ca194b0e6dfe50fa6dff4e5",
    "source": "nvidia",
    "identity_key": "https://nvidianews.nvidia.com/news/nvidia-announces-ceo-transition",
    "guid": "https://nvidianews.nvidia.com/news/nvidia-announces-ceo-transition",
    "canonical_url": "https://nvidianews.nvidia.com/news/nvidia-announces-ceo-transition",
    "published_at": {
      "$date": {
        "$numberLong": "1794491280000"
      }
    },
    "source_modified_at": {
      "$date": {
        "$numberLong": "1794491862000"
      }
    },
    "subtitle": null,
    "categories": [
      "Press Releases"
    ],
    "content_ref": {
      "source_sha256": "c3abf617d9e1e86b4ba6683544d97519e8c679b41d779e83dec701ce52c39dd8",
      "item_index": {
        "$numberInt": "16"
      },
      "field": "content"
    },
    "source_sha256": "c3abf617d9e1e86b4ba6683544d97519e8c679b41d779e83dec701ce52c39dd8",
    "processing_id": "252362082e9dc02cdf9a535dc1359b69d70744b226f2dbfa6d0c3a905c1ad80a",
    "quality_flags": []
  },
  {
    "_id": "nvidia:c0b0f540e5fdb81a2155b0d35318527cab17b990f14c0cfdb78aa82f26391884",
    "source": "nvidia",
    "identity_key": "https://nvidianews.nvidia.com/news/nvidia-announces-upcoming-event-for-financial-community-6929322",
    "guid": "https://nvidianews.nvidia.com/news/nvidia-announces-upcoming-event-for-financial-community-6929322",
    "canonical_url": "https://nvidianews.nvidia.com/news/nvidia-announces-upcoming-event-for-financial-community-6929322",
    "published_at": {
      "$date": {
        "$numberLong": "1795125600000"
      }
    },
    "source_modified_at": {
      "$date": {
        "$numberLong": "1795125850000"
      }
    },
    "subtitle": null,
    "categories": [
      "Press Releases"
    ],
    "content_ref": {
      "source_sha256": "c3abf617d9e1e86b4ba6683544d97519e8c679b41d779e83dec701ce52c39dd8",
      "item_index": {
        "$numberInt": "9"
      },
      "field": "content"
    },
    "source_sha256": "c3abf617d9e1e86b4ba6683544d97519e8c679b41d779e83dec701ce52c39dd8",
    "processing_id": "252362082e9dc02cdf9a535dc1359b69d70744b226f2dbfa6d0c3a905c1ad80a",
    "quality_flags": []
  },
  {
    "_id": "nvidia:3b38f7127b86a94d21615b502548591ed8ebcc2f5ad8905de0f99c7b40776984",
    "source": "nvidia",
    "identity_key": "https://nvidianews.nvidia.com/news/nvidia-board-reinstates-jensen-huang-as-president-ceo-and-board-director",
    "guid": "https://nvidianews.nvidia.com/news/nvidia-board-reinstates-jensen-huang-as-president-ceo-and-board-director",
    "canonical_url": "https://nvidianews.nvidia.com/news/nvidia-board-reinstates-jensen-huang-as-president-ceo-and-board-director",
    "published_at": {
      "$date": {
        "$numberLong": "1795442100000"
      }
    },
    "source_modified_at": {
      "$date": {
        "$numberLong": "1795442943000"
      }
    },
    "subtitle": null,
    "categories": [
      "Press Releases"
    ],
    "content_ref": {
      "source_sha256": "c3abf617d9e1e86b4ba6683544d97519e8c679b41d779e83dec701ce52c39dd8",
      "item_index": {
        "$numberInt": "8"
      },
      "field": "content"
    },
    "source_sha256": "c3abf617d9e1e86b4ba6683544d97519e8c679b41d779e83dec701ce52c39dd8",
    "processing_id": "252362082e9dc02cdf9a535dc1359b69d70744b226f2dbfa6d0c3a905c1ad80a",
    "quality_flags": []
  }
]
```

## Processing history and actual control examples

The initial execution processed three file identities; the second skipped those same identities. Original extraction batch references remain independent of transformation run IDs. Acquisition timestamps come from original sidecars, not later UNCHANGED observations.

### Pipeline singleton

The saved state is clean Silver, pending Gold refresh, no recovery plan and no active Gold generation. It is not equivalent to published Gold.

```json
{
  "_id": "pipeline-state",
  "active_calculation_version": null,
  "active_gold_generation": null,
  "active_silver_generation": "silver:1.0.0",
  "active_transformation_version": "1.0.0",
  "cas_revision": {
    "$numberLong": "2"
  },
  "kind": "pipeline_state",
  "review_required": false,
  "schema_version": "1.0",
  "silver_dirty": false,
  "silver_revision": {
    "$numberLong": "1"
  },
  "source_states": {},
  "updated_at": {
    "$date": {
      "$numberLong": "1797430837398"
    }
  },
  "gold_refresh_pending": true,
  "recovery_execution_id": null
}
```

### Completed market snapshot ledger

```json
{
  "_id": "24f91806c509df8cdee9800a2cb3831de51d741d10ddecb40c4f4c5496fafca2",
  "source": "huggingface",
  "sha256": "3cc0a70405cc9ba223ed99224d1897044f7ccfaacb5a612fd9ba7f2c4941cac5",
  "transformation_version": "1.0.0",
  "extraction_batch_id": "a1a0dae7-876b-40fe-a595-908e39164554",
  "file_path": "huggingface/year=2026/month=12/day=16/NVDA_20261216T125849Z_a1a0dae7-876b-40fe-a595-908e39164554.parquet",
  "metadata_path": "huggingface/year=2026/month=12/day=16/NVDA_20261216T125849Z_a1a0dae7-876b-40fe-a595-908e39164554.parquet.metadata.json",
  "source_extracted_at": {
    "$date": {
      "$numberLong": "1797425929839"
    }
  },
  "state": "COMPLETED",
  "attempt_count": {
    "$numberInt": "1"
  },
  "first_execution_id": "bd6d097b-2e5a-4aee-8e35-53269b7f8518",
  "last_execution_id": "bd6d097b-2e5a-4aee-8e35-53269b7f8518",
  "record_count": {
    "$numberLong": "1758"
  },
  "written_records": {
    "$numberLong": "1758"
  },
  "rejected_records": {
    "$numberLong": "0"
  },
  "completed_at": {
    "$date": {
      "$numberLong": "1797430836997"
    }
  },
  "last_observed_batch_id": "e24da447-5c7c-4927-9993-0154e7f62e22",
  "last_observed_at": {
    "$date": {
      "$numberLong": "1797426141738"
    }
  }
}
```

### Initial execution audit

```json
{
  "_id": "bd6d097b-2e5a-4aee-8e35-53269b7f8518",
  "kind": "execution",
  "stage": "silver",
  "requested_sources": [
    "huggingface",
    "sec",
    "nvidia"
  ],
  "transformation_version": "1.0.0",
  "status": "COMPLETED",
  "started_at": {
    "$date": {
      "$numberLong": "1797430836345"
    }
  },
  "completed_at": {
    "$date": {
      "$numberLong": "1797430837399"
    }
  },
  "planned_inputs": [
    "24f91806c509df8cdee9800a2cb3831de51d741d10ddecb40c4f4c5496fafca2",
    "2451a6d4173c0ee9dab72a7b224fd03d483e02bc3e5b4ca01aeb25cfd8cd5086",
    "252362082e9dc02cdf9a535dc1359b69d70744b226f2dbfa6d0c3a905c1ad80a"
  ],
  "silver_generation": "silver:1.0.0",
  "execution_summary": {
    "records_read": {
      "$numberLong": "2781"
    },
    "inserted": {
      "$numberLong": "2781"
    },
    "updated": {
      "$numberLong": "0"
    },
    "unchanged": {
      "$numberLong": "0"
    },
    "rejected": {
      "$numberLong": "0"
    },
    "stale": {
      "$numberLong": "0"
    },
    "duplicates": {
      "$numberLong": "0"
    },
    "failed": {
      "$numberLong": "0"
    },
    "discovered_manifests": {
      "$numberInt": "7"
    },
    "successful_references": {
      "$numberInt": "11"
    },
    "unique_snapshots": {
      "$numberInt": "3"
    },
    "historical_failed_results": {
      "$numberInt": "2"
    },
    "processed_snapshots": {
      "$numberInt": "3"
    },
    "skipped_snapshots": {
      "$numberInt": "0"
    },
    "errors": {
      "$numberInt": "0"
    }
  }
}
```

## Idempotency and recovery evidence

The isolated suite tested A=100 → B=110 → C=110 → forced A replay: B's corrected value and C's acquisition authority survive, revision increments only for the correction. New transformation versions have independent file identities without duplicate business rows. Rolling-feed disappearance does not delete historical records. Ambiguous provider reversion is explicitly flagged for review.

Injected interruptions covered a partial record write, the last acknowledged business write, and a completed file ledger before dirty-state clearing. The OS lock releases after process death; retry marks abandoned execution history interrupted, replays the original saved plan and clears dirty only after reconciliation. An incompatible source-filter retry is rejected. New work discovered during recovery is deferred rather than silently expanding the plan. Gold-refresh pending survives recovery even when retries find all records unchanged; active Gold generation remains untouched.

Concurrent writer attempts fail before writes. Dry-run uses the same lock but never writes application/control data. All supported writers must share that volume; this is a local single-writer model, not a distributed lease.

## Automated tests and resolved defects

| Suite/check | Actual result |
| --- | --- |
| Transformer offline unit tests | **22 passed in 1.24s** |
| Independent isolated Silver Docker suite | **32 passed in 101.04s** |
| Existing MongoDB Docker regression suite | **27 passed in 26.92s** |
| Existing Bronze offline regression suite | **79 passed in 0.81s** |
| Existing Bronze Docker persistence test | **1 passed in 0.97s** |
| Real development dry run | Completed; all eight collection hashes unchanged |
| Real development first load | Completed; 2,781 inserts, no errors/rejections |
| Real development second load | Completed; three skips, zero Silver updates |
| Three source-specific CLI dry runs | All completed; all eight collection hashes unchanged |
| Original source and .env integrity | All protected hashes unchanged |

The 32 isolated scenarios cover the requested manifest, source, quality, persistence, version, concurrency, recovery, dry-run and read-only-mount cases; see [QA matrix](../tests/integration/silver-acceptance.md). Tests used unique Docker projects, temporary Bronze fixtures and private test credentials. Real-source testing first loaded a separate isolated database. No synthetic data entered development collections; only test-owned resources were cleaned up.

Review fixed recovery-plan expansion, lost refresh signaling after last-write interruption, orphan execution history, dry-run overlap analysis and timestamp precision. The first real integration attempt exposed counter arithmetic converting BSON Long into Python int; counters are now explicitly encoded as Int64 before persistence. QA also fixed its missing mongosh assertion helper. Strict validation and authentication were retained throughout. The final complete suite passed after fixes; failed intermediate runs were isolated, before development loading.

## Exact execution and inspection commands

```sh
docker compose config --quiet
docker compose up -d mongodb
docker compose exec -T mongodb mongosh --quiet --nodb /opt/nvidia-mongodb/reconcile.js
docker compose build transformer
docker compose run --rm transformer --help
docker compose run --rm transformer --stage silver --dry-run
docker compose run --rm transformer --stage silver
docker compose run --rm transformer --stage silver

services/transformer/.venv/bin/python -m pytest services/transformer/tests -q
RUN_SILVER_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_silver_pipeline.py -q
RUN_MONGODB_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_mongodb_infrastructure.py -q
services/extractor/.venv/bin/python -m pytest services/extractor/tests tests/integration/test_bronze_acceptance.py -q
RUN_DOCKER_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_docker_persistence.py -q
```

For fresh local test environments, run the documented frozen uv sync in each service first. The current ignored .env already supplies credentials; do not overwrite it or print expanded Compose configuration.

Compass URI: `mongodb://127.0.0.1:27017/nvidia_analytics?directConnection=true`. Enter credentials privately in Authentication settings: application auth database nvidia_analytics, admin auth database admin. Use admin only for authorized metadata inspection; the dashboard account intentionally cannot read Silver. No credentials belong in the shared URI.

To inspect with the transformer account through mongosh:

```sh
docker compose exec mongodb mongosh --quiet --nodb
```

```javascript
const c = new Mongo('mongodb://127.0.0.1:27017/?directConnection=true');
const d = c.getDB('nvidia_analytics');
d.auth(process.env.MONGODB_TRANSFORMER_USERNAME, process.env.MONGODB_TRANSFORMER_PASSWORD);
d.silver_market_prices.countDocuments({});
d.silver_sec_filings.countDocuments({});
d.silver_announcements.countDocuments({});
d.silver_market_prices.find({session: {$in: ['2026-11-12', '2026-11-23']}});
d.silver_sec_filings.find({filing_date: {$in: ['2026-11-12', '2026-11-23']}});
d.silver_announcements.find({published_at: {$gte: ISODate('2026-11-12T00:00:00Z'), $lt: ISODate('2026-11-24T00:00:00Z')}});
d.etl_batches.findOne({_id: 'pipeline-state'});
d.etl_batches.find({kind: 'execution'}).sort({started_at: -1});
d.etl_processed_files.find({}, {source: 1, state: 1, transformation_version: 1, record_count: 1});
d.etl_errors.find({});
d.gold_daily_summary.countDocuments({});
d.gold_market_reactions.countDocuments({});
```

## Limitations and review boundary

The bounded sources are parsed/prevalidated in memory. An invalid required record blocks its source snapshot and reports a sanitized error; optional known anomalies remain valid records. A malformed finalized manifest blocks the run because its intended input set is untrusted. Source summary schemas intentionally preserve only mapped envelope fields; full originals remain in Bronze.

Direct Silver readers can see partially written data during a dirty recovery; future Gold must honor readiness/review state. Standalone MongoDB does not provide a multi-collection transaction. All supported transformer writers must share the same lock volume. Ambiguous reversions and modification regressions require review; there is no automatic conflict-resolution or destructive reset command. Version labels identify reviewed logic/configuration, not dynamically loaded code.

RSS/SEC historical limitations and third-party adjustment provenance remain. Calendar membership does not establish price correctness or historical point-in-time availability. No new data was downloaded, no collections/volumes belonging to the user were deleted, and no Gold computations were implemented. Backup/retention, distributed execution, Gold and dashboard await separate approval.

Git contains the retained pre-existing work plus transformer, shared-contract, Compose, database-control, test and documentation changes. HEAD remains `77e3fee6cf2ede2ec7fd5eb5b07b61366ec1b4d6`; no commits or pushes were made.

Final working tree status (includes retained prior uncommitted work):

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
?? docs/mongodb-design.md
?? docs/mongodb-validation.md
?? docs/silver-validation.md
?? docs/transformation-design.md
?? services/mongodb/
?? services/transformer/
?? tests/e2e/test_mongodb_infrastructure.py
?? tests/e2e/test_silver_pipeline.py
?? tests/integration/mongodb-acceptance.md
?? tests/integration/mongodb-fixtures.js
?? tests/integration/silver-acceptance.md
?? tests/integration/silver_fixture_factory.py
```
