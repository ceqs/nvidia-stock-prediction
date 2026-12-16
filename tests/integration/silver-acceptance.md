# Independent Silver acceptance checks

QA owns the synthetic Bronze publication factory and isolated real-container tests. They do not generate application documents from the production schema, weaken validators or load synthetic records into development MongoDB.

## Execute

From repository root after installing the existing extractor development environment and configuring Docker:

```sh
RUN_SILVER_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_silver_pipeline.py -q
```

The host harness uses existing pytest/DuckDB dependencies. It builds the transformer image in a unique `mongo-qa-*` Compose project, starts only that project's MongoDB, and mounts per-test Bronze fixtures read-only. Each test resets only this disposable database; teardown removes only the unique project's resources. Actual local Bronze can also be loaded into this isolated database for acceptance, without modifying original files or development collections. The runtime transformer uses its application credentials; administrative test setup/assertions stay separate.

Without RUN_SILVER_TESTS=1 these Docker tests are skipped. The normal Bronze offline suite remains independent. Test stdout should never contain environment credentials; the shared MongoProject harness sanitizes command failures.

## Scenario coverage

| Requirement | Independent assertion |
| --- | --- |
| Manifest discovery/schema validation | Only final valid manifest references are processed; malformed manifests fail, temporary publications and orphan files are ignored. |
| Duplicate references / UNCHANGED | Unprocessed UNCHANGED content runs; multiple manifest references create one processing identity. |
| Partial extraction / historical failures | Successful references process independently; historical failed SEC entries are summarized without becoming new ETL errors. |
| Missing/corrupt/checksum/metadata/path failures | No successful ledger or partial business rows for a failed source. |
| Parquet | Physical columns, original price precision, adjusted close separation, Long volume and civil dates are asserted. |
| SEC | Aligned arrays, CIK/accession identities, nullable report/XBRL fields, malformed optional item codes and separate amendments. |
| RSS | GUID identity, URL normalization, publication/modification separation, null subtitles, CDATA/HTML sanitization and categories. |
| Business identity / duplicate input records | MongoDB upserts and source duplicate accounting produce one business row. |
| Idempotency | Complete Silver document snapshots stay byte-equivalent across repeated execution; completed processing identities are skipped. |
| Corrections / stale replay | A100→B110→C110 advances acquisition authority without extra payload revision; forced old-ledger replay cannot restore100. |
| New transformation version | New logical processing ledger identity without duplicate business rows. |
| Interrupted writes / abandoned processing | Injected SystemExit after first/last durable business write and after completed file ledger leaves recoverable state; incomplete filtered recovery is blocked; full replay converges. A preclaim abandoned RUNNING execution is closed as INTERRUPTED. New input during recovery must not hide incomplete writes. |
| Concurrent execution | A second process holding the same filesystem lock causes rejection before any MongoDB changes. |
| Dry run | All eight collection contents remain identical, both before first processing and after completion. Overlapping A/B snapshots predict the actual insert/update/unchanged counts. |
| Bronze immutability | Read-only container write attempt fails; host fixture hashes remain unchanged. |
| Rolling source disappearance | A newer shorter RSS feed does not delete historical Silver records. |
| Readiness / Gold boundary | Successful reconciliation clears dirty and marks Gold refresh pending; active Gold generation stays unchanged and Gold remains empty. |
| Bad required price values | NaN, negative volume, invalid OHLC and invalid dates fail explicitly with recorded errors rather than silent row loss. |
| Ambiguous provider reversion | Reappearance of superseded content is non-successful review state and cannot roll back accepted corrections. |
| Actual source acceptance | Isolated load verifies1,758/1,003/20 rows, seven manifests/11 successful references/three snapshots/two historical failures, plus all observed optional-field anomaly counts. |

Service-level offline tests complement these real database tests. Existing27 MongoDB infrastructure tests and79 Bronze offline tests plus the Bronze Docker persistence test remain separate regression checks. Actual test results are recorded by main in docs/silver-validation.md; this matrix is not execution evidence by itself.
