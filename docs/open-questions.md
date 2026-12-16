# Open questions and current limitations

## Current limitations

- RSS historical coverage is limited to the available feed items; no historical HTML scraping.
- SEC historical indexes and individual filing documents are not downloaded; the main submissions JSON is not a complete archive.
- Third-party Hugging Face market dataset freshness is not guaranteed.
- Market session coverage is reconciled against NASDAQ calendar 5.7.2: 1,758 sessions, no missing/unexpected dates. Financial value correctness, adjustment vintage and SEC/RSS historical completeness remain unverified.
- Extraction and transformation are manual one-shot operations; scheduling remains pending and unauthorized.

## Future decisions

- Silver correction precedence, optional-anomaly handling and recovery are implemented and tested. Ambiguous reversion resolution and advanced availability policies still require review. Gold is implemented under the newly approved calculation contract; see Gold validation.
- Host backup, retention and disaster recovery policy; no automatic deletion is authorized.
- Scheduling design after manual extraction and downstream transformation validation.
- AI/ML target, evaluation and historical information availability for future versions.

## Resolved for Bronze

The Product Owner approved the extraction MVP. Genuine SEC identification was supplied through ignored local configuration and successfully used in the original live validation. No source-access blocker remained at acceptance. Closure does not repeat live downloads or disclose local identity information.

## Resolved for MongoDB infrastructure

Approved one authenticated standalone database, eight collections, Docker named-volume persistence, least-privilege application roles, date/type conventions and NASDAQ calendar selection. Version-controlled physical contract and reconciliation mechanism are implemented. Calendar reconciliation is independently reproduced; database and regression evidence is recorded in [mongodb-validation.md](mongodb-validation.md).

## Remaining operational decisions

Backup/restore exercise and retention policy; production secrets/TLS; future image patch upgrades; deliberate populated-schema migrations and conflicting-index changes. Reconciliation does not rewrite existing invalid documents or remove extra indexes/users. Changing an application username requires explicit review/removal of the former account; changing an admin password requires an authenticated database password change, not merely editing .env. Local standalone operation is not high availability.

## Resolved for Silver

The authorized real load produced 2,781 documents, with exact expected anomaly counts and no rejected records. Replay skips the three completed identities and preserves every Silver field. Shared-lock interruption recovery, strict BSON encoding, source corrections and dry-run immutability passed isolated tests. No current source-access or implementation blocker remains. See [Silver validation](silver-validation.md).

## Remaining Silver operational limits

All supported writers must share the same local lock volume. Required-field errors block their source rather than partially accepting it; invalid finalized manifests block discovery. Sources are bounded and prevalidated in memory. Direct Silver readers must respect dirty/review state. Automatic reversion resolution, distributed execution, destructive replacement and retention are not implemented. Gold consumes a clean Silver revision through the reviewed shared-lock and generation publication workflow.

## Gold limitations and remaining decisions

Daily metrics and reaction windows are descriptive. Provider adjustments may reflect later information; publication time is not proof of historical content availability. Intraday event reactions include pre-event movements; correlated filings/releases and overlapping windows are not independent causal experiments. Limited SEC/RSS snapshots cannot establish zero total historical events.

Full rebuilds and in-memory inputs suit the current dataset. All writers must share one local lock volume; direct/manual database writes outside this protocol can race with the final publication boundary. Failed/historical generations are retained and require a future explicit retention policy. The dashboard must capture and filter one published generation; dashboard implementation is deferred. No automatic source-freshness SLA or complete-coverage claim is introduced.

Strict Silver contracts require event timestamps. A defensive malformed event is flagged and reported as unmapped rather than assigned a fabricated timestamp. Combined dry-run Gold describes currently persisted ready Silver, not hypothetical Silver writes. Post-publication audit failures are repaired on a verified subsequent invocation; the publication pointer remains authoritative.

## Resolved for manual pipeline baseline

The Product Owner approved MongoDB, Silver and Gold. Their implementation acceptance is no longer an open question. Initial dataset counts are acceptance evidence only and must be recomputed for later source snapshots. Repository closure authorizes a local commit, without changing calculations or existing data. Dashboard requirements and implementation remain a subsequent review/authorization step; the operational and analytical limitations above remain applicable.
