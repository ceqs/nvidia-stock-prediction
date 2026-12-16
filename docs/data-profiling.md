# Actual Bronze data profiling

**Status: design proposal pending Product Owner review. No transformer or MongoDB implementation has been created.**


## Scope and reproducibility

Baseline: `77e3fee6cf2ede2ec7fd5eb5b07b61366ec1b4d6`. Profiled every available record with the existing isolated Python 3.12 environment, DuckDB, JSON and safe XML parsing. Transformer, MongoDB and QA agents independently inspected actual files; main independently calculated representative Gold values. No additional datasets were downloaded or dependencies installed. Official database/calendar documentation was consulted only for design semantics.

The following are observations of the supplied snapshots, not independent verification of market facts, issuer claims or historical completeness. Source files, sidecars and manifests remain immutable. The main agent writes the consolidated documentation.

| Source | Format | Records / expected initial Silver documents | Observed event-date bounds | Business-key duplicates | Exact row/item duplicates |
| --- | --- | ---: | --- | ---: | ---: |
| Hugging Face | Parquet | 1,758 | 2019-12-16–2026-12-14 | 0 session dates | 0 |
| SEC | JSON | 1,003 | Filing dates 2020-12-11–2026-12-14 | 0 accessions | 0 |
| NVIDIA | RSS/XML | 20 | 2026-11-08T21:02Z–2026-12-01T10:00Z | 0 GUIDs / links | 0 |

Expected Silver counts assume the proposed retain-with-quality-flags policy; none of the observed anomalies invalidates a business identity. These are counts of current business documents, not proposed MongoDB writes already performed.

## Exact inputs

All paths below are relative to `data/bronze/`; all originate in extraction batch `a1a0dae7-876b-40fe-a595-908e39164554`. Sidecars use the same path plus `.metadata.json`.

| Source | Bytes | SHA-256 | Original extracted_at UTC | Relative path |
| --- | ---: | --- | --- | --- |
| huggingface | 90001 | `3cc0a70405cc9ba223ed99224d1897044f7ccfaacb5a612fd9ba7f2c4941cac5` | 2026-12-16T12:58:49.839Z | `huggingface/year=2026/month=12/day=16/NVDA_20261216T125849Z_a1a0dae7-876b-40fe-a595-908e39164554.parquet` |
| sec | 160155 | `12d25885a06980ee6790624db94d5076ae7ea01e266d306e958b354c2d8a4034` | 2026-12-16T12:58:50.946Z | `sec/year=2026/month=12/day=16/NVDA_20261216T125850Z_a1a0dae7-876b-40fe-a595-908e39164554.json` |
| nvidia | 540796 | `c3abf617d9e1e86b4ba6683544d97519e8c679b41d779e83dec701ce52c39dd8` | 2026-12-16T12:58:51.439Z | `nvidia/year=2026/month=12/day=16/NVDA_20261216T125851Z_a1a0dae7-876b-40fe-a595-908e39164554.xml` |

## Market Parquet — full scan

Physical Parquet schema: date is BYTE_ARRAY/UTF8 (logical string); open/high/low/close/adj_close are DOUBLE; volume is INT64. There are exactly seven physical fields. DuckDB default Hive inference adds day/month/year from the directory path (16/12/2026); these are extraction partitions, not source columns or session components. Future reads must disable Hive inference: `read_parquet(path, hive_partitioning=false)`. Independently inspect `parquet_schema(path)` when validating schema evolution.

| Physical field | Null / empty | Observed minimum | Observed maximum |
| --- | ---: | --- | --- |
| date | 0 / 0 | 2019-12-16 | 2026-12-14 |
| open | 0 / 0 | 5.002500057220459 | 242.10000610351562 |
| high | 0 / 0 | 5.248499870300293 | 243.3699951171875 |
| low | 0 / 0 | 4.517000198364258 | 238.92999267578125 |
| close | 0 / 0 | 4.909999847412109 | 239.24000549316406 |
| adj_close | 0 / 0 | 4.871882915496826 | 238.85824584960938 |
| volume | 0 / 0 | 65,528,500 | 1,543,911,000 |

All price values are finite and positive; all volumes are positive integral values. Zero invalid OHLC rows: low <= open/close <= high and low <= high. Zero duplicate dates/full rows and zero weekend observations; chronological ordering observed. Proposed business key is `(symbol, session)` within this single accepted market source. Source DOUBLE values should remain BSON double, volume BSON long; do not imply additional precision by converting binary floats into invented exact cents.

Adjusted close is below close on 1,749 rows and equal on nine; none is above close. Ratios range 0.9916435814526942–1.0. Preserve both fields. The name close means the vendor-supplied close; the file alone does not establish whether earlier OHLC/volume have already been split-adjusted, which corporate actions were included, or what was available historically. Never apply adj_close/close again to adj_close.

Two adjusted daily returns exceed +20%: 2023-05-25 +24.3696467504%; 2026-11-23 +31.4825101495%. Retain with an outlier flag; do not winsorize, invent corrections or claim financial causation.

### Session completeness boundary

Between the first and last date, 68 Monday–Friday dates are absent and no weekends are present. This is a weekday comparison, **not 68 missing trading sessions**. The gaps resemble holidays, including an exceptional closure candidate on 2025-01-09. No complete versioned exchange-calendar library is installed/validated for this design run; exact expected-session completeness remains an implementation acceptance gate. Do not silently fill market holidays, forward-fill missing prices or treat a missing expected session as the next available session. The official 2026 schedule corroborates the nine 2026 weekday gaps in the covered interval; it does not certify all earlier years.

Absent weekdays by year:
- 2019: 12-25.
- 2020: 01-01, 01-20, 02-17, 04-10, 05-25, 07-03, 09-07, 11-26, 12-25.
- 2021: 01-01, 01-18, 02-15, 04-02, 05-31, 07-05, 09-06, 11-25, 12-24.
- 2022: 01-17, 02-21, 04-15, 05-30, 06-20, 07-04, 09-05, 11-24, 12-26.
- 2023: 01-02, 01-16, 02-20, 04-07, 05-29, 06-19, 07-04, 09-04, 11-23, 12-25.
- 2024: 01-01, 01-15, 02-19, 03-29, 05-27, 06-19, 07-04, 09-02, 11-28, 12-25.
- 2025: 01-01, 01-09, 01-20, 02-17, 04-18, 05-26, 06-19, 07-04, 09-01, 11-27, 12-25.
- 2026: 01-01, 01-19, 02-16, 04-03, 05-25, 06-19, 07-03, 09-07, 11-26.

## SEC submissions — complete structure

The root contains 24 keys. `filings` has `recent` and `files`; `recent` contains 16 aligned parallel arrays, all length 1,003. Reconstruct document i from index i of **every present array after verifying lengths**. Never zip unequal arrays (which silently truncates), join on position across snapshots, or interpret array order as identity. Accessions are unique strings matching the digit/hyphen pattern; retain CIK as a zero-padded string.

The physical fields `core_type` and `isXBRLNumeric` exist even though they are not in the extractor's minimum required-array list. Retain them explicitly.

| Recent field | Observed element type | Null count | Empty-string count |
| --- | --- | ---: | ---: |
| accessionNumber | str | 0 | 0 |
| filingDate | str | 0 | 0 |
| reportDate | str | 0 | 316 |
| acceptanceDateTime | str | 0 | 0 |
| act | str | 0 | 586 |
| form | str | 0 | 0 |
| fileNumber | str | 0 | 584 |
| filmNumber | str | 0 | 586 |
| items | str | 0 | 940 |
| core_type | str | 0 | 0 |
| size | int | 0 | 0 |
| isXBRL | int | 0 | 0 |
| isInlineXBRL | int | 0 | 0 |
| isXBRLNumeric | int, NoneType | 904 | 0 |
| primaryDocument | str | 0 | 0 |
| primaryDocDescription | str | 0 | 318 |

No invalid nonempty dates and no duplicate accession/full rows. Filing-date range is 2020-12-11–2026-12-14; nonempty reportDate range is 2020-12-09–2026-12-09; acceptance range is 2020-12-11T22:25:17Z–2026-12-14T21:26:08Z. Filing-date rows are descending, with no weekend filing dates.

- `isXBRL` and `isInlineXBRL`: 93 ones / 910 zeros each. `isXBRLNumeric`: three ones, 96 zeros, 904 nulls; missing must stay unknown, not false.
- `size` ranges 1,846–93,824,085 bytes and refers to a filing submission, not the 160,155-byte downloaded main JSON.
- Seven future reportDate values belong to DEF 14A (five) or PRE 14A (two); likely meeting-related semantics require review rather than automatic rejection.
- Acceptance UTC calendar day differs from filingDate in 123 records; conversion to America/New_York leaves ten differences. Preserve both, with a diagnostic flag; do not rewrite acceptance or filing dates to make them agree.
- One malformed `items` value: accession `9999999995-23-001582`, form EFFECT, `S-3,,2023-05-31 17:00:00`. Retain `items_raw`; proposed normalized `item_codes=null` plus `INVALID_ITEM_CODES`. Empty legitimate items map to an empty list, a distinct case.
- 29 `/A` forms are amendments with separate accessions, not duplicate/revised copies of an existing accession. No same-accession revision is observable in one snapshot. Do not infer the original amended accession from form alone.

### Form distribution (all 32 values)

| Form | Count |
| --- | ---: |
| 4 | 553 |
| 144 | 251 |
| 8-K | 62 |
| 10-Q | 18 |
| SC 13G/A | 13 |
| 13F-HR | 12 |
| 3 | 8 |
| DEF 14A | 7 |
| DEFA14A | 7 |
| UPLOAD | 7 |
| 10-K | 6 |
| 5 | 6 |
| SD | 6 |
| 144/A | 5 |
| 4/A | 4 |
| 424B5 | 4 |
| ARS | 4 |
| CORRESP | 4 |
| SCHEDULE 13G/A | 4 |
| PRE 14A | 3 |
| SCHEDULE 13G | 3 |
| 5/A | 2 |
| FWP | 2 |
| N-PX | 2 |
| PX14A6G | 2 |
| S-8 | 2 |
| EFFECT | 1 |
| NT 10-Q | 1 |
| S-3 | 1 |
| S-3/A | 1 |
| S-3ASR | 1 |
| SC 13G | 1 |

### Root and historical metadata

Nested root metadata includes tickers/exchanges arrays, mailing/business address objects, formerNames objects (`name/from/to`), and filings.files. Root `lei` is null; description/website/investorWebsite/flags are empty. No address or phone values are copied into these documents. The complete mapping/disposition of root and nested fields is in [data-dictionary.md](data-dictionary.md).

One historical reference declares `CIK0001045810-submissions-001.json`, filingCount 1,512, filingFrom 1998-03-06 and filingTo 2020-12-10. This referenced file was **not downloaded or validated**; 1,512 is declared coverage, not observed Silver input.

## NVIDIA RSS/XML — full scan

RSS 2.0 root; one channel. Namespace `media=http://search.yahoo.com/mrss/`. Channel fields: title, link, description, language, pubDate, lastBuildDate, generator. Language is en-us; channel pubDate and lastBuildDate are both 2026-12-15T18:56:10Z, not announcement timestamps.

| Item field | Items containing field | Empty text / structure | Observed handling concern |
| --- | ---: | --- | --- |
| title, link, guid, pubDate | 20 each | 0 | Unique titles, GUIDs and links; GUID equals link in all 20 |
| guid/@isPermaLink | 20 | 0 | true in all 20 |
| contentType | 20 | 0 | releases in all 20 |
| subtitle | 20 | 8 empty | Optional, empty becomes null |
| content | 20 | 0 | HTML text and literal outer CDATA wrapper after XML parsing |
| description | 20 | 0 | Plain text, 70–311 characters |
| modDate | 20 | 0 | All later than publication |
| categories/category | 20 | 0 children missing | One Press Releases category per item; parent.text is empty |
| relatedPages | 20 | 20 empty structures | Preserve empty array; do not invent URLs |
| enclosure | 13 | Attribute-only, not missing text | 14 elements total; one item has two |
| media:content | 16 | Attribute-only | url/fileSize/type; four items absent |

No duplicate GUIDs, links, titles, full items or exact content values. All publication/modification dates parse; all 20 modDate values exceed pubDate, none exceeds extraction. Modification range is 2026-11-08T21:38:45Z–2026-12-11T01:06:10Z. A later modification time is evidence of a reported modification, not evidence that the full earlier text is available.

All 20 parsed `content` strings still start/end with literal `<![CDATA[` / `]]>`. Remove one exact balanced outer wrapper before HTML parsing; the initial naive parser otherwise yielded zero text. Do not strip arbitrary substrings. Raw HTML lengths are 326–321,388 characters; a simple text preview after wrapper removal yields 259–32,114 characters. There are seven tables, 2,452 td elements and one image tag across content. No script/style tags were observed, but future sanitization must still exclude executable markup, preserve table text boundaries and never fetch linked assets. Do not use element.text as a universal nested-field accessor.

### Publication-day distribution (UTC)

| Publication date | Retained announcements |
| --- | ---: |
| 2026-11-08 | 1 |
| 2026-11-09 | 1 |
| 2026-11-10 | 1 |
| 2026-11-12 | 1 |
| 2026-11-16 | 3 |
| 2026-11-17 | 3 |
| 2026-11-19 | 1 |
| 2026-11-23 | 1 |
| 2026-11-30 | 2 |
| 2026-12-01 | 6 |

## Manifest reconciliation and lineage

Seven finalized manifests have 11 successful references (Hugging Face four, SEC three, NVIDIA four) to exactly three unique raw/sidecar pairs. Two SEC results are FAILED with null file references. Detailed manifest identities are preserved in [bronze-validation.md](bronze-validation.md). A naïve insert per reference would produce 7,032 price rows, 3,009 filings and 80 announcements. Expected deduplicated Silver remains 1,758 / 1,003 / 20.

| Batch prefix | Batch status | Successful source results |
| --- | --- | --- |
| a1a0dae7 | COMPLETED | All three COMPLETED |
| 23632b56 | COMPLETED | Hugging Face UNCHANGED |
| a3e4bd70 | COMPLETED | SEC UNCHANGED |
| 6bffd9b5 | COMPLETED | NVIDIA UNCHANGED |
| e42dd16e | COMPLETED | All three UNCHANGED |
| e24da447 | PARTIAL | Hugging Face/NVIDIA UNCHANGED; SEC FAILED |
| 0c1d3bec | FAILED | None; SEC FAILED |

Sidecar batch IDs describe original snapshot creation. Later extraction manifests describe successful observations and failures, not new snapshot bytes. Processing identity is separate; an UNCHANGED reference can still require transformation. Preserve all three notions: source event time, original extraction/observation time and transformation time.

## Dashboard and future research relevance

Dashboard: prices, adjusted returns, volume, rolling statistics; filing forms/dates/item codes and accepted timestamps; announcement IDs/publication/modification dates/categories/plain descriptions; explicit source freshness and coverage. Future ML may need both supplied prices, adjustment ratio, volume, original text references, all independent dates, amendment flags, quality flags and lineage. **No ML features or training are implemented.** The current file vintage cannot establish what text or price adjustments were available at a historical cutoff; assigning modified RSS text to pubDate would introduce hindsight.

## Review gates

Calendar completeness; price adjustment provenance; retain-with-flags versus quarantine thresholds; optional source fields; text retention and canonicalization; correction/reversion policy; event coverage and timestamp semantics require review. Collection/index proposals are in [mongodb-design.md](mongodb-design.md); processing/Gold formulas and QA scenarios are in [transformation-design.md](transformation-design.md).

## Runtime review evidence

| Native custom type | Execution identifier | Scope | Result |
| --- | --- | --- | --- |
| transformer | /root/silver_profile | Full actual-source profiling and mappings | Completed; read-only |
| mongodb | /root/mongo_design | Actual-input database and persistence design | Completed; read-only |
| qa | /root/silver_qa | Independent counts, manifests, quality and recovery analysis | Completed; read-only |

All three were launched using explicit custom type selection and ran concurrently. Main consolidated their recommendations; no application implementation was delegated. Protected-file SHA-256 comparison covered 36 existing Bronze, extractor, contract and Compose files with no changes. Six Silver and five Gold example projections are supplied across the linked documents. Design behavior remains unimplemented and untested; read-only profiling and document validation are the evidence for this task.

Final document review independently matched all six Silver identity/value projections and all five Gold return projections to the files. Three daily summaries reproduced moving averages and sample volatility within 1e-10. All embedded JSON examples parse. These numerical checks do not replace the pending full exchange-calendar audit.

## Subsequent approved calendar and infrastructure update

The prior calendar-review statements describe the Prompt 09 checkpoint. The Product Owner subsequently approved pandas_market_calendars NASDAQ and supplied a version 5.7.2 reconciliation. Main independently reproduced all 1,758 dates with no missing/unexpected sessions and 68 weekday closures. See [MongoDB validation](mongodb-validation.md). Existing example calendar flags are retained as historical design projections, not current validation status. MongoDB infrastructure is now implemented; all transformation algorithms and actual loading remain deferred.
