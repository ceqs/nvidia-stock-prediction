"""Single-writer, replayable Bronze-to-Silver coordinator."""
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import re
import uuid
from bson import Int64
from pymongo.errors import PyMongoError
from transformer.bronze.manifest_reader import SOURCES, discover
from transformer.errors import ProcessingError, LockBusy
from transformer.repositories.silver_repository import apply_record
from transformer.silver.parsers import transform_snapshot

COUNTERS = ('records_read', 'inserted', 'updated', 'unchanged', 'rejected', 'stale', 'duplicates', 'failed')


def now():
    return datetime.now(timezone.utc)


@contextmanager
def writer_lock(state_root):
    state_root.mkdir(parents=True, exist_ok=True)
    with (state_root / 'transformer.lock').open('a') as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise LockBusy() from None
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def summary_counts(results, discovery):
    counts = {name: Int64(sum(result[name] for result in results)) for name in COUNTERS}
    counts.update(discovered_manifests=discovery.discovered_manifests,
        successful_references=discovery.successful_references, unique_snapshots=len(discovery.snapshots),
        historical_failed_results=discovery.historical_failed_results,
        processed_snapshots=sum(r['processed_snapshots'] for r in results),
        skipped_snapshots=sum(r['skipped_snapshots'] for r in results), errors=sum(r['errors'] for r in results))
    return counts


def log_error(db, execution_id, source, code, processing_id=None, severity='ERROR'):
    fingerprint = hashlib.sha256(json.dumps([source, code, processing_id]).encode()).hexdigest()
    document = {'_id': execution_id + ':' + fingerprint, 'execution_id': execution_id,
        'error_fingerprint': fingerprint, 'stage': 'silver', 'source': source, 'error_code': code,
        'severity': severity, 'retryable': code in ('DATABASE_WRITE_FAILED',), 'message': code,
        'first_seen_at': now(), 'last_seen_at': now(), 'occurrences': 1, 'processing_id': processing_id,
        'resolved_at': None}
    db.etl_errors.update_one({'_id': document['_id']}, {'$setOnInsert': document}, upsert=True)


def ledger(snapshot, version, execution_id, existing):
    metadata = snapshot.metadata
    observations = snapshot.observations
    identity = snapshot.processing_id(version)
    return {'_id': identity, 'processing_id': identity, 'source': snapshot.source, 'sha256': metadata['sha256'],
        'transformation_version': version, 'schema_version': '1.0', 'extraction_batch_id': metadata['batch_id'],
        'file_path': metadata['file_path'], 'metadata_path': snapshot.metadata_path, 'source_url': metadata['source_url'],
        'file_size_bytes': Int64(metadata['file_size_bytes']), 'source_extracted_at': snapshot.acquired_at,
        'state': 'WRITING', 'first_seen_at': existing['first_seen_at'] if existing else now(), 'last_attempt_at': now(),
        'completed_at': None, 'attempt_count': (existing['attempt_count'] if existing else 0) + 1,
        'first_execution_id': existing['first_execution_id'] if existing else execution_id,
        'last_execution_id': execution_id, 'record_count': Int64(metadata['record_count']), 'written_records': Int64(0),
        'rejected_records': Int64(0), 'superseded_records': Int64(0), 'error_code': None,
        'source_date_min': metadata['source_date_min'], 'source_date_max': metadata['source_date_max'],
        'first_manifest_path': observations[0]['path'], 'last_manifest_path': observations[-1]['path'],
        'last_manifest_sha256': observations[-1]['sha256'], 'last_observed_batch_id': observations[-1]['batch_id'],
        'last_observed_at': observations[-1]['observed_at'], 'applicability': 'CURRENT'}


def run(config, db, sources=None, version='1.0.0', dry_run=False, after_write=None):
    selected = list(sources or SOURCES)
    if set(selected) - set(SOURCES) or not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ProcessingError('INVALID_EXECUTION_CONFIGURATION')
    with writer_lock(config.state_root):
        return _run(config, db, selected, version, dry_run, after_write)


def _run(config, db, selected, version, dry_run, after_write):
    execution_id = str(uuid.uuid4())
    state = db.etl_batches.find_one({'_id': 'pipeline-state'})
    if state is None:
        raise ProcessingError('PIPELINE_STATE_MISSING')
    recovery_id = state.get('recovery_execution_id')
    recovery = db.etl_batches.find_one({'_id': recovery_id}) if recovery_id else None
    if state['silver_dirty'] and (not recovery or recovery['transformation_version'] != version or not set(recovery['requested_sources']).issubset(selected)):
        raise ProcessingError('RECOVERY_SCOPE_REQUIRED')
    active = state.get('active_transformation_version')
    changing_version = active is not None and active != version
    if changing_version and set(selected) != set(SOURCES):
        raise ProcessingError('VERSION_REPROCESS_REQUIRES_ALL_SOURCES')
    if active and tuple(map(int, version.split('.'))) < tuple(map(int, active.split('.'))):
        raise ProcessingError('VERSION_DOWNGRADE_REQUIRES_REVIEW')
    generation = recovery['silver_generation'] if recovery else (state.get('active_silver_generation') if active == version else None) or 'silver:' + version
    discovery = discover(config.bronze_root, config.contract_root, selected)
    results = {source: {'source': source, 'status': 'COMPLETED', **{name: Int64(0) for name in COUNTERS},
                'processed_snapshots': 0, 'skipped_snapshots': 0, 'errors': 0} for source in selected}
    errors = list(discovery.errors)
    runtime_codes = []
    if not discovery.snapshots:
        errors.append({'source': selected[0] if len(selected) == 1 else None, 'code': 'NO_ELIGIBLE_SNAPSHOT'})
    parsed = {}
    identities = {s.processing_id(version): s for s in discovery.snapshots}
    if recovery and not set(recovery['planned_inputs']).issubset(identities):
        raise ProcessingError('RECOVERY_INPUT_MISSING')
    # Detect a newly observed older hash after a newer distinct snapshot. Old manifests alone do not count as reversion.
    for source in selected:
        available = [s for s in discovery.snapshots if s.source == source]
        if available:
            newest = max(available, key=lambda s: s.acquired_at)
            latest = max(available, key=lambda s: s.observations[-1]['observed_at'])
            if latest.acquired_at < newest.acquired_at and latest.observations[-1]['observed_at'] > newest.observations[-1]['observed_at']:
                errors.append({'source': source, 'code': 'AMBIGUOUS_PROVIDER_REVERSION'})
    for snapshot in discovery.snapshots:
        identity = snapshot.processing_id(version)
        try:
            parsed[identity] = transform_snapshot(snapshot)
        except ProcessingError as error:
            results[snapshot.source]['records_read'] += Int64(snapshot.metadata['record_count'])
            results[snapshot.source]['rejected'] += Int64(error.rejected or 1)
            errors.append({'source': snapshot.source, 'code': error.code})
    blocked_sources = {e['source'] for e in errors if e['source']}
    global_error = any(e['source'] is None for e in errors)
    pending = [identity for identity, snap in identities.items() if identity in parsed and snap.source not in blocked_sources and not global_error
               and (db.etl_processed_files.find_one({'_id': identity}) or {}).get('state') != 'COMPLETED']
    if changing_version and errors:
        pending = []
    for error in errors:
        for source in ([error['source']] if error['source'] else selected):
            results[source]['errors'] += 1
            results[source]['failed'] += Int64(1)
            results[source]['status'] = 'REVIEW_REQUIRED' if error['code'].startswith('AMBIGUOUS') else 'FAILED'
    planned = recovery['planned_inputs'] if recovery else pending
    run_doc = {'_id': execution_id, 'kind': 'execution', 'stage': 'silver', 'requested_sources': selected,
        'transformation_version': version, 'status': 'RUNNING', 'started_at': now(), 'completed_at': None,
        'input_fingerprint': hashlib.sha256(json.dumps(sorted(identities)).encode()).hexdigest(),
        'planned_count': len(planned), 'succeeded_count': 0, 'failed_count': len(errors), 'skipped_count': 0,
        'planned_inputs': planned, 'silver_generation': generation, 'retry_of': recovery_id,
        'extraction_batch_ids': sorted({o['batch_id'] for s in discovery.snapshots for o in s.observations})}
    if not dry_run:
        db.etl_batches.update_many({'kind':'execution','status':'RUNNING'}, {'$set': {'status':'INTERRUPTED','completed_at':now()}})
        db.etl_batches.insert_one(run_doc)
        for error in errors:
            log_error(db, execution_id, error['source'], error['code'])
        if any(e['code'].startswith('AMBIGUOUS') for e in errors):
            db.etl_batches.update_one({'_id':'pipeline-state'}, {'$set': {'review_required': True, 'updated_at': now()}})
        if pending and not state['silver_dirty']:
            claim = db.etl_batches.update_one({'_id':'pipeline-state','silver_dirty':False, 'cas_revision': state['cas_revision']},
                {'$set': {'silver_dirty':True, 'recovery_execution_id':execution_id, 'updated_at':now()}, '$inc': {'cas_revision':Int64(1)}})
            if claim.matched_count != 1:
                raise ProcessingError('CONCURRENT_PIPELINE_CHANGE')
            recovery_id = execution_id
    writes = 0
    preview_cache = {} if dry_run else None
    for identity, snapshot in identities.items():
        result = results[snapshot.source]
        if recovery and identity not in planned and identity in pending:
            runtime_codes.append('NEW_INPUT_DEFERRED_DURING_RECOVERY')
            result['status'] = 'PARTIAL'
            result['errors'] += 1
            result['failed'] += Int64(1)
            if not dry_run:
                log_error(db, execution_id, snapshot.source, 'NEW_INPUT_DEFERRED_DURING_RECOVERY', identity)
            continue
        if identity not in parsed or snapshot.source in blocked_sources or global_error or (changing_version and errors):
            continue
        existing = db.etl_processed_files.find_one({'_id': identity})
        if existing and existing['state'] == 'COMPLETED':
            result['skipped_snapshots'] += 1
            continue
        data = parsed[identity]
        result['records_read'] += Int64(data.records_read)
        result['duplicates'] += Int64(data.duplicates)
        file_stats = {name: 0 for name in COUNTERS}
        if not dry_run:
            document = ledger(snapshot, version, execution_id, existing)
            document['source_summary'] = data.source_summary
            db.etl_processed_files.replace_one({'_id':identity}, document, upsert=True)
        try:
            for record in data.records:
                status, wrote = apply_record(db, record, snapshot, version, generation, execution_id, dry_run, preview_cache=preview_cache)
                result[status] += Int64(1)
                file_stats[status] += 1
                if wrote:
                    writes += 1
                    if after_write:
                        after_write(record, writes)
            if not dry_run:
                db.etl_processed_files.update_one({'_id':identity}, {'$set': {'state':'COMPLETED', 'completed_at':now(),
                    'written_records':Int64(file_stats['inserted']+file_stats['updated']), 'superseded_records':Int64(file_stats['stale']),
                    'applicability':'SUPERSEDED' if file_stats['stale'] == len(data.records) and data.records else 'CURRENT'}})
            result['processed_snapshots'] += 1
        except (ProcessingError, PyMongoError) as error:
            code = error.code if isinstance(error, ProcessingError) else 'DATABASE_WRITE_FAILED'
            runtime_codes.append(code)
            result['errors'] += 1
            result['failed'] += Int64(1)
            result['status'] = 'FAILED'
            if not dry_run:
                db.etl_processed_files.update_one({'_id':identity}, {'$set': {'state':'FAILED','error_code':code}})
                log_error(db, execution_id, snapshot.source, code, identity)
    for result in results.values():
        for name in COUNTERS:
            result[name] = Int64(result[name])
    successful = sum(r['processed_snapshots'] + r['skipped_snapshots'] > 0 for r in results.values())
    failures = sum(r['errors'] for r in results.values())
    status = 'PARTIAL' if failures and successful else ('FAILED' if failures else 'COMPLETED')
    counts = summary_counts(list(results.values()), discovery)
    for result in results.values():
        if not result['errors'] and not result['processed_snapshots']:
            result['status'] = 'SKIPPED'
    summary = {'execution_id':execution_id, 'transformation_version':version, 'dry_run':dry_run,
        'status':status, **counts, 'source_results':list(results.values()), 'error_codes':sorted(set([e['code'] for e in errors] + runtime_codes))}
    if not dry_run:
        unresolved = [identity for identity in planned if (db.etl_processed_files.find_one({'_id':identity}) or {}).get('state') != 'COMPLETED']
        if recovery_id and not unresolved and not any(e['code'].startswith('AMBIGUOUS') for e in errors):
            updates = {'silver_dirty':False, 'recovery_execution_id':None, 'updated_at':now(),
                'active_transformation_version':version, 'active_silver_generation':generation}
            if planned:
                updates['gold_refresh_pending'] = True
            cleared = db.etl_batches.update_one({'_id':'pipeline-state','recovery_execution_id':recovery_id,'silver_dirty':True},
                {'$set':updates, '$inc': {'silver_revision':Int64(1), 'cas_revision':Int64(1)}})
            if cleared.matched_count != 1:
                raise ProcessingError('CONCURRENT_PIPELINE_CHANGE')
            if recovery and recovery['status'] == 'RUNNING':
                db.etl_batches.update_one({'_id':recovery['_id']}, {'$set': {'status':'INTERRUPTED','completed_at':now()}})
        db.etl_batches.update_one({'_id':execution_id}, {'$set': {'status':status,'completed_at':now(),
            'succeeded_count':counts['processed_snapshots'],'failed_count':failures,'skipped_count':counts['skipped_snapshots'],
            'execution_summary':counts,'source_results':list(results.values()), 'summary': json.dumps(summary, default=str)}})
    return summary
