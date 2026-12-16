# Independent Bronze acceptance review

QA ownership: `tests/integration/`, `tests/e2e/`. Production fixes were implemented by the extractor owner; QA did not modify production or shared contracts.

## Executed evidence

- Independent integration suite: **42 passed**.
- Combined service and integration suite plus default e2e selection: **79 passed, 1 skipped**. The skipped case is deliberately opt-in Docker execution, not a provider failure.
- Command: `services/extractor/.venv/bin/python -m pytest services/extractor/tests tests/integration tests/e2e -q`.
- Offline HTTP requests use `httpx.MockTransport`. Successful SEC fixtures temporarily bypass contact validation using a reserved `.invalid` address only inside the mock transport; rejection tests exercise the real validator. No fixture contact is sent to SEC.
- Real provider smoke results and actual Docker execution evidence are owned by the main-agent acceptance report. They must not be inferred from these offline passes.

## Findings resolved before acceptance

1. Deduplication initially reused a sidecar whose optional `validation` object had been corrupted into a string. Added a failing regression; extractor now rejects the invalid pair.
2. A date-only `extracted_at` ending in `Z` passed Python's permissive ISO parser despite failing the date-time contract. Added a failing regression; extractor now requires a full UTC timestamp.
3. Main-agent review identified potential SEC identity gaps. Independent tests confirmed placeholder organization/domain, consecutive local-part dots, and a trailing-hyphen domain label could reach the transport. Added no-network regressions; extractor now rejects these inputs. Mailbox ownership/deliverability is not programmatically proven.

All regressions passed on the final offline run. No remaining blocking issue was identified within this review's scope.

## Acceptance coverage

| Requested scenario | Independent evidence |
| --- | --- |
| Successful Parquet, JSON, XML | Three-format batch, readable synthetic Parquet, exact response-byte equality |
| Invalid Parquet, JSON, XML and HTML with HTTP 200 | Parameterized content failures and isolated healthy-source completion |
| HTTP errors and connection timeout | 403/404/500/503 responses; exhausted ConnectTimeout attempts |
| Retries and Retry-After | Retry then success, exponential delays, excessive wait budget failure |
| Duplicate and UNCHANGED handling | Reused raw/sidecar references, distinct final batch history, unchanged original files |
| Metadata and manifest generation | Draft 2020-12 schemas with FormatChecker, exact source cardinality, aggregate status, SHA-256/size/count/date checks |
| Partial source failure | Failed source plus independently completed sources in one manifest |
| Atomic publication and interruption | No-overwrite file publication, final manifest only after referenced pairs, interrupted metadata publication creates no final manifest |
| Byte preservation | Original Parquet/JSON/XML bytes equal persisted bytes; independently computed SHA-256 |
| Persistence after container removal | Opt-in `tests/e2e/test_docker_persistence.py`: two real `--rm` containers with synthetic HTTP, host reads and UNCHANGED reuse |
| Missing/invalid SEC identification | No transport invocation for missing, malformed, reserved or recognized placeholder contacts |
| Overlap protection | Second execution rejected while filesystem lock held, before network or final publication |
| Additional adversarial checks | Corrupt raw and sidecars; XML external entities; symlink escape; download limit; signed HTTPS redirect metadata hygiene; HTTP downgrade rejection |

## Limits

Tests validate behavior with bounded fixtures; they do not establish complete provider history, operational service-level guarantees, host backups, resistance to malicious concurrent filesystem mutation, or cross-host distributed locking. Only current single-host extraction is in scope. User review remains required before Silver/Gold implementation.
