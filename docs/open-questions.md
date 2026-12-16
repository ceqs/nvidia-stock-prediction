# Open questions and current limitations

## Current limitations

- RSS historical coverage is limited to the available feed items; no historical HTML scraping.
- SEC historical indexes and individual filing documents are not downloaded; the main submissions JSON is not a complete archive.
- Third-party Hugging Face market dataset freshness is not guaranteed.
- Historical completeness and financial data correctness remain unverified. Measured snapshot coverage is recorded in bronze-validation.md.
- Extraction is manual; automatic scheduling is pending and not authorized in this closure task.

## Future decisions

- MongoDB Silver/Gold schemas, business deduplication, trading-calendar/availability rules and analytical acceptance criteria.
- Host backup, retention and disaster recovery policy; no automatic deletion is authorized.
- Scheduling design after manual extraction and downstream transformation validation.
- AI/ML target, evaluation and historical information availability for future versions.

## Resolved for Bronze

The Product Owner approved the extraction MVP. Genuine SEC identification was supplied through ignored local configuration and successfully used in the original live validation. No source-access blocker remained at acceptance. Closure does not repeat live downloads or disclose local identity information.
