> Current Gold definitions: [gold-metrics.md](gold-metrics.md) and physical contract 1.2 supersede preliminary Gold metric examples below. Silver mappings remain unchanged.

# Source-to-Silver data dictionary

**Status: Silver mappings are implemented and approved; Gold additions are implemented, validated and Product Owner approved. The six early Silver examples below are retained design projections; actual stored evidence is in the Silver and Gold validation reports.**

Observed structures/counts are in [data-profiling.md](data-profiling.md). This document owns mappings and example Silver projections; [mongodb-design.md](mongodb-design.md) owns collection/index/lineage rules. All mappings preserve the original Bronze bytes. A Bronze-only disposition is intentional retention without Silver duplication, not data deletion.

## Type and normalization conventions

- BSON string `YYYY-MM-DD` for civil session/filing/report dates: validate real calendar dates; never timezone-convert them as midnight instants. BSON UTC Date for accepted/published/modified/extracted/transformed instants. Preserve original date strings in Bronze.
- BSON double for supplied DOUBLE prices and calculated ratios; BSON long for source INT64 volume and file sizes; int for small counters; bool for validated 0/1 flags, null for unknown optional values. Decimal128 is not proposed without an explicit rounding requirement.
- Whitespace-only optional strings become null. Optional missing arrays become [] only when absence means no listed children; unknown measurements remain null. Primary identities and required timestamps cannot be invented.
- Price symbol NVDA and source names are approved configuration/provenance, not physical Parquet fields. Currency USD may be added only as an explicitly documented market configuration assumption; current examples omit it.
- All rows with valid identities are retained; optional anomalies carry quality_flags. Hard-invalid identity, required date or required price rows are reported in etl_errors and block that source before writes; quarantine means an error/locator record, not another payload collection. No silent type coercion, truncation or dropping of fields.

## Complete market mapping

| Source field | Source type | Silver field | BSON type | Rule | Required | Validation |
| --- | --- | --- | --- | --- | --- | --- |
| date | UTF8 string | session | string | Strict YYYY-MM-DD civil exchange date | yes | Valid date; unique with symbol; approved session calendar |
| open | double | open | double | Preserve provider value | yes | finite >0 and low<=open<=high |
| high | double | high | double | Preserve provider value | yes | finite >0; >=open,close,low |
| low | double | low | double | Preserve provider value | yes | finite >0; <=open,close,high |
| close | double | close | double | Preserve provider close, no inferred split adjustment | yes | finite >0 and within range |
| adj_close | double | adjusted_close | double | Preserve provider adjusted series | yes | finite >0; do not silently substitute close |
| volume | int64 | volume | long | Preserve integer shares | yes | >=0; zero flagged |
| Bronze path year/month/day | inferred reader partitions | bronze_locator.extraction_partition | document of int | Derive from extraction path only | optional | Compare metadata extraction date; never use as session |

Use BSON double for prices to preserve source floating-point semantics; Decimal128 would require an explicit conversion/rounding policy and would not recover lost source precision. Use session string for a civil date and BSON UTC date only for actual instants.

## Complete SEC recent mapping

| Source field | Source type | Silver field | BSON type | Rule | Required | Validation |
| --- | --- | --- | --- | --- | --- | --- |
| accessionNumber | string | accession_number | string | Preserve hyphens/leading zeros | yes | regex10digits-2digits-6digits; unique |
| filingDate | date string | filing_date | string | Strict YYYY-MM-DD | yes | Valid date; do not derive from acceptance |
| reportDate | date string or empty | report_date | string/null | Empty=>null | optional | Valid when present; future-relative-to-filing is warning/form-aware |
| acceptanceDateTime | UTC ISO string | accepted_at | date | Parse timezone-aware UTC | yes | Valid instant; keep publication/availability distinct |
| act | string/empty | act | string/null | Trim; empty=>null | optional | Preserve code, no numeric cast |
| form | string | form | string | Trim/preserve original code | yes | Nonempty; do not merge legacy/modern labels silently |
| fileNumber | string/empty | file_number | string/null | Empty=>null | optional | Preserve punctuation/leading zeros |
| filmNumber | string/empty | film_number | string/null | Empty=>null | optional | Preserve leading zeros |
| items | string/empty | items_raw; item_codes | string/null; array<string>/null | Empty raw => []; split valid numeric codes; malformed nonempty => null + flag | optional | Every parsed code matches digit.dot2digits; anomalous EFFECT value preserved |
| core_type | string | core_type | string | Preserve observed extra array | optional | Nonempty when present; semantics not assumed equivalent to form |
| size | integer | filing_size_bytes | long | Preserve declared filing package size | yes | Nonnegative; not size of main JSON |
| isXBRL | 0/1 integer | is_xbrl | bool |0=>false,1=>true | yes | Reject unknown integer |
| isInlineXBRL |0/1 integer | is_inline_xbrl | bool |0=>false,1=>true | yes | True implies is_xbrl |
| isXBRLNumeric |0/1/null | is_xbrl_numeric | bool/null | Preserve null; convert0/1 | optional | Never convert null to false |
| primaryDocument | string | primary_document | string | Preserve source relative path | yes | Nonempty; safe URL construction if later used, no download |
| primaryDocDescription | string/empty | primary_document_description | string/null | Empty=>null | optional | Text, not identifier |
| derived form suffix /A | derived | is_amendment | bool | Exact suffix rule | yes | Amendment remains distinct accession; no inferred parent overwrite |


## SEC envelope mapping and explicit retention

Envelope fields describe the issuer or available archive, not extra filings. Proposed issuer summary lives once in `etl_processed_files.source_summary`; a Silver filing uses CIK and symbol, with a processing_id reference to that summary. This avoids copying contact fields or the whole root envelope 1,003 times.

| Source field | Observed source type | Silver field / retained location | BSON type | Transformation rule | Required/optional | Validation |
| --- | --- | --- | --- | --- | --- | --- |
| cik | str | cik | string | Zero-pad to 10 digits | required | Equals 0001045810 |
| entityType | str | processing_id -> source_summary.issuer.entity_type | string | Preserve | optional | String |
| sic | str | processing_id -> source_summary.issuer.sic | string | Preserve leading zeros | optional | String code |
| sicDescription | str | processing_id -> source_summary.issuer.sic_description | string | Preserve | optional | String |
| ownerOrg | str | Bronze only; no Silver field | — | Preserve original; omit from analytical model | not required in Silver | No derived values or contact copying |
| insiderTransactionForOwnerExists | int | Bronze only; no Silver field | — | Preserve original; omit from analytical model | not required in Silver | No derived values or contact copying |
| insiderTransactionForIssuerExists | int | Bronze only; no Silver field | — | Preserve original; omit from analytical model | not required in Silver | No derived values or contact copying |
| name | str | processing_id -> source_summary.issuer.name | string | Copy organization label | optional | Nonempty string |
| tickers | list | symbol; original list stays in Bronze | string | Use configured NVDA for validated NVIDIA CIK; do not emit unsupported envelope fields | required symbol | Never assume ticker/exchange arrays align by index |
| exchanges | list | Bronze only | — | Retain original envelope; not duplicated in physical contract 1.1 | optional | Labels do not prove an exchange-calendar implementation |
| ein | str | Bronze only; no Silver field | — | Preserve original; omit from analytical model | not required in Silver | No derived values or contact copying |
| lei | NoneType | Bronze only; no Silver field | — | Preserve original; omit from analytical model | not required in Silver | No derived values or contact copying |
| description | str | Bronze only; no Silver field | — | Preserve original; omit from analytical model | not required in Silver | No derived values or contact copying |
| website | str | Bronze only; no Silver field | — | Preserve original; omit from analytical model | not required in Silver | No derived values or contact copying |
| investorWebsite | str | Bronze only; no Silver field | — | Preserve original; omit from analytical model | not required in Silver | No derived values or contact copying |
| category | str | Bronze only | — | Retain original envelope; not duplicated in physical contract 1.1 | optional | String |
| fiscalYearEnd | str | Bronze only | — | Retain original envelope; not duplicated in physical contract 1.1 | optional | Valid month/day, allowing leap-day semantics |
| stateOfIncorporation | str | Bronze only | — | Retain original envelope; not duplicated in physical contract 1.1 | optional | String |
| stateOfIncorporationDescription | str | Bronze only | — | Retain original envelope; not duplicated in physical contract 1.1 | optional | String |
| addresses | dict | Bronze only; no Silver field | — | Preserve original; omit from analytical model | not required in Silver | No derived values or contact copying |
| phone | str | Bronze only; no Silver field | — | Preserve original; omit from analytical model | not required in Silver | No derived values or contact copying |
| flags | str | Bronze only; no Silver field | — | Preserve original; omit from analytical model | not required in Silver | No derived values or contact copying |
| formerNames | list | Bronze only; no Silver field | — | Preserve original; omit from analytical model | not required in Silver | No derived values or contact copying |
| filings | dict | One document per recent index; history refs in source_summary | document | See recent and files mappings | required | recent object, equal array lengths |

All nested address and former-name leaves below remain Bronze-only. Types are observations, not promises for future snapshots. Their values are intentionally not reproduced.

| Source field | Source type | Silver field | BSON type | Rule | Required/optional | Validation |
| --- | --- | --- | --- | --- | --- | --- |
| addresses.mailing/business.street1 | string | Bronze only | — | No analytical/contact duplication | not required | Retain raw object |
| addresses.mailing/business.street2 | null | Bronze only | — | No analytical/contact duplication | not required | Retain raw object |
| addresses.mailing/business.city | string | Bronze only | — | No analytical/contact duplication | not required | Retain raw object |
| addresses.mailing/business.stateOrCountry | string | Bronze only | — | No analytical/contact duplication | not required | Retain raw object |
| addresses.mailing/business.zipCode | string | Bronze only | — | No analytical/contact duplication | not required | Retain raw object |
| addresses.mailing/business.stateOrCountryDescription | string | Bronze only | — | No analytical/contact duplication | not required | Retain raw object |
| addresses.mailing/business.isForeignLocation | mailing integer; business null | Bronze only | — | No analytical/contact duplication | not required | Retain raw object |
| addresses.mailing/business.foreignStateTerritory | null | Bronze only | — | No analytical/contact duplication | not required | Retain raw object |
| addresses.mailing/business.country | null | Bronze only | — | No analytical/contact duplication | not required | Retain raw object |
| addresses.mailing/business.countryCode | null | Bronze only | — | No analytical/contact duplication | not required | Retain raw object |
| formerNames[].name | string | Bronze only | — | Preserve issuer history | not required | Not a filing/event record |
| formerNames[].from | string | Bronze only | — | Preserve issuer history | not required | Not a filing/event record |
| formerNames[].to | string | Bronze only | — | Preserve issuer history | not required | Not a filing/event record |
| filings.files[].name | string | processing_id -> source_summary.historical_files[].name | string | Retain reference, do not fetch | optional | Nonempty filename / nonnegative count / ordered valid bounds as appropriate |
| filings.files[].filingCount | integer | processing_id -> source_summary.historical_files[].filingCount | long | Declared count, never observed count | optional | Nonempty filename / nonnegative count / ordered valid bounds as appropriate |
| filings.files[].filingFrom | date string | processing_id -> source_summary.historical_files[].filingFrom | string | Strict civil date | optional | Nonempty filename / nonnegative count / ordered valid bounds as appropriate |
| filings.files[].filingTo | date string | processing_id -> source_summary.historical_files[].filingTo | string | Strict civil date | optional | Nonempty filename / nonnegative count / ordered valid bounds as appropriate |

## Complete RSS item mapping

| Source field | Source type | Silver field | BSON type | Rule | Required | Validation |
| --- | --- | --- | --- | --- | --- | --- |
| title | text | title | string | Decode XML entities, trim | yes | Nonempty; render plain text |
| link | URL text | canonical_url; source_url | string each | Preserve original; conservatively normalize identity separately | yes | HTTPS URL; no automatic removal of semantically meaningful query parameters |
| guid; @isPermaLink | text; attribute string | guid; guid_is_permalink | string; bool | Preserve GUID; parse true/false | GUID preferred | GUID or stableURL required; conflict quarantined |
| pubDate | RFC822 text | published_at | date | timezone-aware conversion to UTC | yes | Parseable; preserve original string in provenance if needed |
| modDate | RFC822 text | source_modified_at | date/null | UTC conversion | optional | >=published_at; do not overwrite publication time |
| contentType | text | content_type | string | Preserve 'releases' | optional | Nonempty if supplied |
| subtitle | text/empty | subtitle | string/null | Empty=>null; plain text | optional | No inferred replacement |
| description | plain text | description | string/null | XML decode and trim, no article copying into docs | optional | Safe text; no execute/HTML render |
| content | HTML string with literal CDATA wrapper | content_ref; optional body_text | document; string | Retain Bronze pointer; if later body_text retention is approved remove exact wrapper then sanitize/drop active content and normalize block/table whitespace | content_ref yes; body_text deferred | No silent truncation; deterministic sanitizer version and content hash; no scripts fetched |
| categories/category | nested list text | categories | array<string> | Iterate all children; trim/dedup exact strings | optional | Present parent empty text is not missing child data |
| relatedPages | currently empty nested node | related_pages | array<document> | Empty=>[]; future child schema requires review | optional | Flag new child shapes; never silently drop unknown structures |
| media:content @url,@fileSize,@type | namespaced element attributes | media | array<document{url:string,size_bytes:long?,mime_type:string?}> | Iterate every element; parse numeric fileSize | optional | HTTPS URL; nonnegative integer size; do not download media |
| enclosure @url,@length,@type | repeated element attributes | enclosures | array<document{url:string,size_bytes:long?,mime_type:string?}> | Iterate all (one item has2); length=>long | optional | HTTPS URL; nonnegative size; no media download |


## RSS channel and nested attribute mapping

`media:content` and unqualified `content` are different fields. Retain every repeated enclosure/media element; do not key a dictionary solely by tag and lose repeats. Conservative URL canonicalization lowercases scheme/host and removes a fragment; preserves path case and query parameters unless a reviewed allowlist identifies tracking-only parameters. No network request is made while normalizing.

| Source field | Source type | Silver field / retained location | BSON type | Rule | Required/optional | Validation |
| --- | --- | --- | --- | --- | --- | --- |
| channel.title | text | processing_id -> source_summary.channel.title | string | Preserve feed title | optional | Parse/type check when present |
| channel.link | URL text | processing_id -> source_summary.channel.link | string | Preserve feed link | optional | Parse/type check when present |
| channel.description | text | processing_id -> source_summary.channel.description | string | Preserve feed label | optional | Parse/type check when present |
| channel.language | text | processing_id -> source_summary.channel.language | string | Preserve language code | optional | Parse/type check when present |
| channel.pubDate | RFC822 text | processing_id -> source_summary.channel.pubDate | date | Parse UTC; not an item date | optional | Parse/type check when present |
| channel.lastBuildDate | RFC822 text | processing_id -> source_summary.channel.lastBuildDate | date | Parse UTC; feed freshness only | optional | Parse/type check when present |
| channel.generator | text | processing_id -> source_summary.channel.generator | string | Preserve generator label | optional | Parse/type check when present |
| rss/@version | attribute string | processing_id -> source_summary.format_version | string | Require supported RSS version | required parse gate | 2.0 currently |
| xmlns:media | namespace URI | Parser mapping, not Silver data | — | Bind namespace URI, not literal prefix | optional | Recognize http://search.yahoo.com/mrss/ |
| media:content/@url; enclosure/@url | attribute string | media[].url; enclosures[].url | string | Preserve URI; do not fetch | required per child | Valid HTTPS URI |
| media:content/@fileSize; enclosure/@length | numeric text | media[].size_bytes; enclosures[].size_bytes | long/null | Strict integer parse | optional per child | >=0; invalid => null + flag |
| media:content/@type; enclosure/@type | attribute string | media[].mime_type; enclosures[].mime_type | string/null | Preserve MIME label | optional per child | Nonempty if present |
| categories/category text | repeated text | categories[] | string | Iterate/trim and exact-dedup strings | optional | Nonempty child text |
| relatedPages children | none in current snapshot | related_pages[] | document | Empty => []; new shapes require schema review | optional | Never silently ignore new child fields |

**MVP text proposal:** retain title, subtitle, plain description and content_ref now; do not duplicate full article bodies into Silver by default. Full HTML stays in immutable Bronze. Deterministic body_text extraction is specified as a future opt-in retention decision, with sanitizer version, content hash and size guard. This retains a path for future ML without introducing NLP or text storage unnecessary to the dashboard. No HTML is rendered unsanitized and no media is downloaded.

## Shared derived and lineage fields (all three Silver collections)

Fields below are proposed, not source-supplied values. Examples omit not-yet-known runtime fields rather than inventing execution evidence.

| Field | BSON type | Required | Rule / meaning |
| --- | --- | --- | --- |
| _id | string | yes | Deterministic namespaced business identifier; see MongoDB design |
| schema_version; silver_generation | string | yes | Versioned document contract and controlled Silver rebuild identifier |
| source; symbol | string | yes | Approved source and NVDA mapping |
| source_sha256 | string | yes | Verified original file hash; not the row hash |
| source_extracted_at | date | yes | Original sidecar extracted_at; never overwrite with later UNCHANGED observation time |
| processing_id | string | yes | Deterministic source+SHA+transformation_version key, encoded unambiguously |
| bronze_locator | document | yes | Market session key; SEC accession plus original zero-based array index; RSS GUID plus item index |
| transformation_version | string | yes | Immutable logic/config/parser contract fingerprint label; explicit activation |
| transformation_run_id | string | yes | Execution which last applied this record |
| normalized_hash | string | yes | SHA256 of canonical normalized payload, excluding run times/provenance/revision |
| revision | long | yes | Increase only when canonical payload changes within an active logic generation; replay must not increment |
| quality_flags | array<string> | yes | Stable error/warning codes; [] when none |
| created_at; updated_at | date | yes | Actual transformation times, not event dates; no invented values in examples |
| content_ref | document | announcements yes | Verified snapshot hash + original item locator + field name; original content retained in Bronze |

Raw path, sidecar path, original extraction batch ID and source_url resolve through processing_id to etl_processed_files; subsequent extraction sightings belong to bounded run observations. Never accumulate all sightings or full revisions in unbounded Silver arrays. Snapshot processing ledger permits reconstruction from Bronze. Optional known availability at historical prediction time remains unknown; source_extracted_at only establishes local observation.

## Six representative Silver projections

The following are proposed transformed documents based on actual records, not inserts. Runtime IDs/hashes/creation times listed above are deliberately omitted; their generation rules are defined, not fabricated. BSON Date and Long use Extended JSON wrappers. Values and source locators are observed; field names, normalization, flags and IDs are proposals. Optional descriptions and article bodies are omitted to avoid reproducing content.

### Market prices

```json
[
  {
    "_id": "market:NVDA:2026-11-12",
    "symbol": "NVDA",
    "session": "2026-11-12",
    "open": 151.00999450683594,
    "high": 167.13999938964844,
    "low": 148.8000030517578,
    "close": 166.19000244140625,
    "adjusted_close": 165.9248046875,
    "volume": {
      "$numberLong": "747707600"
    },
    "source": "huggingface",
    "source_sha256": "3cc0a70405cc9ba223ed99224d1897044f7ccfaacb5a612fd9ba7f2c4941cac5",
    "source_extracted_at": {
      "$date": "2026-12-16T12:58:49.839Z"
    },
    "bronze_locator": {
      "date": "2026-11-12"
    },
    "transformation_version": "silver-v1-proposed",
    "quality_flags": []
  },
  {
    "_id": "market:NVDA:2026-11-23",
    "symbol": "NVDA",
    "session": "2026-11-23",
    "open": 167.0399932861328,
    "high": 171.5,
    "low": 156.92999267578125,
    "close": 165.0500030517578,
    "adjusted_close": 164.78662109375,
    "volume": {
      "$numberLong": "782593300"
    },
    "source": "huggingface",
    "source_sha256": "3cc0a70405cc9ba223ed99224d1897044f7ccfaacb5a612fd9ba7f2c4941cac5",
    "source_extracted_at": {
      "$date": "2026-12-16T12:58:49.839Z"
    },
    "bronze_locator": {
      "date": "2026-11-23"
    },
    "transformation_version": "silver-v1-proposed",
    "quality_flags": [
      "LARGE_DAILY_RETURN_REVIEW"
    ]
  }
]
```

### SEC filings

```json
[
  {
    "_id": "sec:0001045810:0001045810-26-000082",
    "symbol": "NVDA",
    "cik": "0001045810",
    "accession_number": "0001045810-26-000082",
    "filing_date": "2026-11-12",
    "report_date": "2026-11-11",
    "accepted_at": {
      "$date": "2026-11-12T13:52:41.000Z"
    },
    "form": "8-K",
    "is_amendment": false,
    "act": "34",
    "file_number": "000-23985",
    "film_number": "261543795",
    "items_raw": "5.02,9.01",
    "item_codes": [
      "5.02",
      "9.01"
    ],
    "core_type": "XBRL",
    "filing_size_bytes": {
      "$numberLong": "153008"
    },
    "is_xbrl": true,
    "is_inline_xbrl": true,
    "is_xbrl_numeric": false,
    "primary_document": "nvda-20261111.htm",
    "primary_document_description": "8-K",
    "source": "sec",
    "source_sha256": "12d25885a06980ee6790624db94d5076ae7ea01e266d306e958b354c2d8a4034",
    "source_extracted_at": {
      "$date": "2026-12-16T12:58:50.946Z"
    },
    "bronze_locator": {
      "accessionNumber": "0001045810-26-000082",
      "array_index": 24
    },
    "transformation_version": "silver-v1-proposed",
    "quality_flags": []
  },
  {
    "_id": "sec:0001045810:0001045810-26-000090",
    "symbol": "NVDA",
    "cik": "0001045810",
    "accession_number": "0001045810-26-000090",
    "filing_date": "2026-11-23",
    "report_date": "2026-11-22",
    "accepted_at": {
      "$date": "2026-11-23T13:57:54.000Z"
    },
    "form": "8-K",
    "is_amendment": false,
    "act": "34",
    "file_number": "000-23985",
    "film_number": "261581112",
    "items_raw": "5.02,9.01",
    "item_codes": [
      "5.02",
      "9.01"
    ],
    "core_type": "XBRL",
    "filing_size_bytes": {
      "$numberLong": "147395"
    },
    "is_xbrl": true,
    "is_inline_xbrl": true,
    "is_xbrl_numeric": false,
    "primary_document": "nvda-20261122.htm",
    "primary_document_description": "8-K",
    "source": "sec",
    "source_sha256": "12d25885a06980ee6790624db94d5076ae7ea01e266d306e958b354c2d8a4034",
    "source_extracted_at": {
      "$date": "2026-12-16T12:58:50.946Z"
    },
    "bronze_locator": {
      "accessionNumber": "0001045810-26-000090",
      "array_index": 20
    },
    "transformation_version": "silver-v1-proposed",
    "quality_flags": []
  }
]
```

### Announcements

```json
[
  {
    "_id": "nvidia:cbd7d968d7a9a1e5ab484b120074dbffe566b5244ca194b0e6dfe50fa6dff4e5",
    "symbol": "NVDA",
    "guid": "https://nvidianews.nvidia.com/news/nvidia-announces-ceo-transition",
    "guid_is_permalink": true,
    "identity_key": "https://nvidianews.nvidia.com/news/nvidia-announces-ceo-transition",
    "canonical_url": "https://nvidianews.nvidia.com/news/nvidia-announces-ceo-transition",
    "source_url": "https://nvidianews.nvidia.com/news/nvidia-announces-ceo-transition",
    "title": "NVIDIA Announces CEO Transition",
    "published_at": {
      "$date": "2026-11-12T13:48:00Z"
    },
    "source_modified_at": {
      "$date": "2026-11-12T13:57:42Z"
    },
    "content_type": "releases",
    "subtitle": null,
    "categories": [
      "Press Releases"
    ],
    "content_ref": {
      "source_sha256": "c3abf617d9e1e86b4ba6683544d97519e8c679b41d779e83dec701ce52c39dd8",
      "item_index": 16,
      "field": "content"
    },
    "source": "nvidia",
    "source_sha256": "c3abf617d9e1e86b4ba6683544d97519e8c679b41d779e83dec701ce52c39dd8",
    "source_extracted_at": {
      "$date": "2026-12-16T12:58:51.439Z"
    },
    "bronze_locator": {
      "guid": "https://nvidianews.nvidia.com/news/nvidia-announces-ceo-transition",
      "item_index": 16
    },
    "transformation_version": "silver-v1-proposed",
    "quality_flags": [
      "MODIFIED_AFTER_PUBLICATION"
    ]
  },
  {
    "_id": "nvidia:c0b0f540e5fdb81a2155b0d35318527cab17b990f14c0cfdb78aa82f26391884",
    "symbol": "NVDA",
    "guid": "https://nvidianews.nvidia.com/news/nvidia-announces-upcoming-event-for-financial-community-6929322",
    "guid_is_permalink": true,
    "identity_key": "https://nvidianews.nvidia.com/news/nvidia-announces-upcoming-event-for-financial-community-6929322",
    "canonical_url": "https://nvidianews.nvidia.com/news/nvidia-announces-upcoming-event-for-financial-community-6929322",
    "source_url": "https://nvidianews.nvidia.com/news/nvidia-announces-upcoming-event-for-financial-community-6929322",
    "title": "NVIDIA Announces Upcoming Event for Financial Community",
    "published_at": {
      "$date": "2026-11-19T22:00:00Z"
    },
    "source_modified_at": {
      "$date": "2026-11-19T22:04:10Z"
    },
    "content_type": "releases",
    "subtitle": null,
    "categories": [
      "Press Releases"
    ],
    "content_ref": {
      "source_sha256": "c3abf617d9e1e86b4ba6683544d97519e8c679b41d779e83dec701ce52c39dd8",
      "item_index": 9,
      "field": "content"
    },
    "source": "nvidia",
    "source_sha256": "c3abf617d9e1e86b4ba6683544d97519e8c679b41d779e83dec701ce52c39dd8",
    "source_extracted_at": {
      "$date": "2026-12-16T12:58:51.439Z"
    },
    "bronze_locator": {
      "guid": "https://nvidianews.nvidia.com/news/nvidia-announces-upcoming-event-for-financial-community-6929322",
      "item_index": 9
    },
    "transformation_version": "silver-v1-proposed",
    "quality_flags": [
      "MODIFIED_AFTER_PUBLICATION"
    ]
  }
]
```

November 23 announcement values are used in the Gold event example in transformation-design.md; a second short November 19 announcement was selected here to avoid duplicating a lengthy title.

## Versioning and schema evolution acceptance

Each expected source field has an explicit mapping or Bronze-only disposition above. Detect required-field removal/type change before writes. Unequal SEC arrays fail the entire source snapshot; added arrays must be profiled/length-checked and logged as unmapped until reviewed, never silently truncated. Unknown RSS namespaces/nested shapes are retained in Bronze and flagged; required identity/time errors quarantine the affected item. Stable known optional fields may be absent and become null/[] under the stated semantics. Record schema fingerprints and parser/config versions in the processing ledger.

## Physical contract implementation

The MongoDB infrastructure task implements [physical contract 1.0](../contracts/mongodb/README.md), with exact required/optional BSON fields in [definitions.js](../services/mongodb/definitions.js). Prior examples remain illustrative projections, not complete insert fixtures. The approved identity is GUID-first (including opaque GUIDs), with conservative normalized URL fallback when absent. Existing malformed optional values and nulls are supported; no source rows have been loaded. The approved NASDAQ calendar reconciliation is recorded in [validation](mongodb-validation.md).

## Silver implementation alignment (version 1.0.0)

The implemented service stores physical contract 1.1 documents with the source mappings above. The processing ledger retains bounded Parquet schema, SEC issuer classification/history references, and RSS channel summaries. Envelope fields without a physical-contract mapping remain in original Bronze; they are not silently copied into arbitrary MongoDB properties. Source acquisition and event instants are normalized to BSON millisecond precision for consistent comparisons. The transformer validates NASDAQ session membership using pandas_market_calendars 5.7.2; it computes no Gold metrics.

Canonical business hashes exclude runtime and source-file locator fields. Stored examples from the actual load, including three records per source, are in [Silver validation](silver-validation.md); earlier projections in this document remain design illustrations. Actual full source article bodies are not duplicated in Silver.

## Implemented Gold additions (calculation version 1.0.0)

| Target fields | BSON type | Meaning |
| --- | --- | --- |
| generation_id, calculation_version, calendar_version | string | Published generation and reproducibility versions |
| session, anchor_session, base_session, end_session | civil string; nullable where contract allows | Market, effective, reference and reaction target sessions |
| open, high, low, close, adjusted_close | Double / null as permitted | Preserved Silver price basis, no rounding |
| volume | Long / null | Source trading volume |
| market_id, adjustment_provenance | string / nullable provenance | Silver market reference and provider adjustment provenance |
| adjusted_return, return5_adjusted, return20_adjusted | Double / null | Consecutive-calendar-session adjusted returns |
| sma5_adjusted, sma20_adjusted, sma60_adjusted | Double / null | Backward-looking adjusted means |
| volatility20 | Double / null | Sample standard deviation of 20 simple returns, not annualized |
| volume_change, average_volume20, intraday_range | Double / null | Volume ratio change, 20-session mean, normalized price range |
| sma50_adjusted, volatility20_annualized | null | Deprecated required schema compatibility fields |
| sec, announcements | object | Independently aggregated observed counts, flags, Silver references and coverage |
| observed_effective_count | int | Number of observed source records aligned to session |
| total_count | int / null | Null when exhaustive reporting coverage is unknown |
| record_ids | array of strings | Source-specific Silver document references |
| within_observed_range | bool / null | Observed event-session bounds; not a completeness guarantee |
| event_source, event_id, window_id | string | Source identity and 1D/3D/5D reaction identity |
| event_at, source_modified_at | Date / nullable modification | Original event instant, separate later modification |
| base_adjusted_close, end_adjusted_close, adjusted_return | Double / null | Reaction reference, target and cumulative adjusted ratio |
| lineage | object | Build execution, full input fingerprint, Silver revision/generation/version |
| gold_summary | object in execution control | Typed output counts/hashes, event eligibility counts and publication outcome |

Unaligned timestamps are reported with quality metadata rather than guessed. Non-ready reactions have explicit statuses and null returns. Precise formulas, timing buckets, coverage semantics and causality limitations are centralized in the metric guide.
