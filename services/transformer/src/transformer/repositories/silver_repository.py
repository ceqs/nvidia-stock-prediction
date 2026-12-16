"""Guarded per-document persistence; no transactions or destructive replacement."""
from datetime import datetime, timezone
from bson import Int64
from pymongo.errors import DuplicateKeyError
from transformer.errors import ProcessingError
from transformer.silver.parsers import canonical_hash

COLLECTIONS = {'huggingface': 'silver_market_prices', 'sec': 'silver_sec_filings', 'nvidia': 'silver_announcements'}


def business_key(record):
    fields = {'huggingface': ('symbol', 'session'), 'sec': ('cik', 'accession_number'), 'nvidia': ('source', 'identity_key')}[record['source']]
    return {field: record[field] for field in fields}


def apply_record(db, record, snapshot, version, generation, execution_id, dry_run=False, preview_cache=None):
    collection = db[COLLECTIONS[snapshot.source]]
    cache_key = (COLLECTIONS[snapshot.source], tuple(business_key(record).items()))
    existing = preview_cache[cache_key] if preview_cache is not None and cache_key in preview_cache else collection.find_one(business_key(record))
    timestamp = snapshot.acquired_at
    normalized_hash = canonical_hash(record)
    now = datetime.now(timezone.utc)
    if existing:
        previous = existing['source_extracted_at']
        if previous.tzinfo is None:
            previous = previous.replace(tzinfo=timezone.utc)
        if timestamp < previous:
            return 'stale', False
        if timestamp == previous and existing['source_sha256'] != snapshot.metadata['sha256']:
            raise ProcessingError('AMBIGUOUS_SNAPSHOT_ORDER')
        changed = normalized_hash != existing['normalized_hash']
        if not changed and timestamp == previous and existing['transformation_version'] == version:
            return 'unchanged', False
        if snapshot.source == 'nvidia' and changed and existing.get('source_modified_at') and record.get('source_modified_at'):
            old_mod = existing['source_modified_at']
            if old_mod.tzinfo is None:
                old_mod = old_mod.replace(tzinfo=timezone.utc)
            if record['source_modified_at'] < old_mod:
                raise ProcessingError('MODIFICATION_TIMESTAMP_REGRESSION')
        document = {**record, '_id': existing['_id'], 'created_at': existing['created_at'],
            'revision': Int64(int(existing['revision']) + int(changed))}
        status = 'updated' if changed else 'unchanged'
    else:
        document = {**record, 'created_at': now, 'revision': Int64(1)}
        status = 'inserted'
    document.update(schema_version='1.0', transformation_version=version, silver_generation=generation,
        normalized_hash=normalized_hash, updated_at=now, processing_id=snapshot.processing_id(version),
        source_sha256=snapshot.metadata['sha256'], source_extracted_at=timestamp, transformation_run_id=execution_id)
    if dry_run:
        if preview_cache is not None:
            preview_cache[cache_key] = document
        return status, False
    try:
        if existing:
            guard = {'_id': existing['_id'], 'source_extracted_at': existing['source_extracted_at'],
                'normalized_hash': existing['normalized_hash'], 'transformation_version': existing['transformation_version']}
            # Unchanged payload advances authority, not business fields, created_at or revision.
            if status == 'unchanged':
                names = ('updated_at','processing_id','source_sha256','source_extracted_at','transformation_run_id','transformation_version','silver_generation','schema_version','bronze_locator','content_ref')
                operation = collection.update_one(guard, {'$set': {k: document[k] for k in names if k in document}})
            else:
                operation = collection.replace_one(guard, document)
            if operation.matched_count != 1:
                raise ProcessingError('CONCURRENT_RECORD_CHANGE')
        else:
            collection.insert_one(document)
    except DuplicateKeyError:
        raise ProcessingError('CONCURRENT_BUSINESS_IDENTITY') from None
    return status, True
