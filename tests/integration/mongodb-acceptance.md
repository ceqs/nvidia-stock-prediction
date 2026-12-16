# MongoDB independent acceptance suite

Run from the repository root after Docker is available:

```sh
RUN_MONGODB_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_mongodb_infrastructure.py -q
```

The suite uses existing pytest and Python standard-library dependencies. It runs mongosh inside the actual MongoDB image. Without `RUN_MONGODB_TESTS=1`, all MongoDB checks skip and do not access Docker.

## Isolation and secret handling

Each run generates a `mongo-qa-<random>` Compose project, three independent random passwords, a temporary mode-0600 environment file, and a free localhost test port. Credentials enter subprocess environments and mongosh reads them from `process.env`; they do not appear in command arguments, fixtures, logs or assertions. Command failure output is redacted before pytest reports it.

Only this unique project's MongoDB service is started. Its project-scoped named volume receives synthetic fixtures; the development database and Bronze files are never targets. The fixture removes only its own project and named volume in teardown, including on failures. Do not copy its `down --volumes` operation into development commands.

## Coverage

| Requirement | Automated check |
| --- | --- |
| ARM64, startup, health and database | Actual server build architecture, Compose healthy state, eight application collections |
| BSON validators | Every collection accepts an independently authored valid fixture and rejects wrong ID type, missing required field and extra raw-payload property |
| Nullable anomalies | Null SEC report date, numeric-XBRL flag and item codes; malformed optional items retained with quality flag; empty/null subtitles; modification timestamp preserved |
| Unique identities | All eight collections reject duplicate logical identity; explicit expected unique-key inventory |
| Versioned processing | Same source/hash with another transformation version is allowed |
| Authentication | Administrative access; anonymous reads and incorrect password rejected |
| Transformer permissions | Find/insert/update all approved collections; delete, collection creation/drop, validator changes and validation bypass denied |
| Dashboard permissions | Find Gold and approved monitoring only; writes and Silver/error reads denied |
| Standalone publication primitive | Successful compare-and-set followed by rejection of a stale revision |
| Idempotency and persistence | Two reconciliations preserve counts; forced container recreation preserves fixture counts and pointer |
| Existing-volume reconciliation | Missing unique index and disabled validator are restored |
| Unsafe index change | Conflicting index causes explicit reconciliation failure without deleting records or replacing the index |

`mongodb-fixtures.js` is independent of the production schema generator. BSON numeric constructors make the required Double, Int32 and Long types explicit. Synthetic content contains no original source payloads or credentials.

These infrastructure checks do not implement or prove transformation calculations, calendar assignment, stale-snapshot guards, ETL crash recovery or a complete Gold publication workflow. They exercise only the database primitives required by that future work. The development collections remain empty.

Existing Bronze regression commands remain separate:

```sh
services/extractor/.venv/bin/python -m pytest services/extractor/tests tests/integration -q
RUN_DOCKER_TESTS=1 services/extractor/.venv/bin/python -m pytest tests/e2e/test_docker_persistence.py -q
```

Actual execution results are consolidated in `docs/mongodb-validation.md` by the main agent.
