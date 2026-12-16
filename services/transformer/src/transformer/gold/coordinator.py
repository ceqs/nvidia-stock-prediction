"""Standalone MongoDB full generation build and conditional atomic publication."""
import json
import re
import uuid
from bson import Int64
from pymongo.errors import PyMongoError
from transformer.errors import ProcessingError
from transformer.services.transformation_coordinator import writer_lock, now
from transformer.gold.aggregation import build_gold, digest, fingerprint

SILVER = ('silver_market_prices', 'silver_sec_filings', 'silver_announcements')
GOLD = ('gold_daily_summary', 'gold_market_reactions')


def ready(state):
    if not state or state.get('silver_dirty') or state.get('recovery_execution_id') or state.get('review_required') or not state.get('active_silver_generation') or not state.get('active_transformation_version'):
        raise ProcessingError('GOLD_SILVER_NOT_READY')


def read_inputs(db, state):
    query = {'silver_generation': state['active_silver_generation'], 'transformation_version': state['active_transformation_version']}
    rows = [list(db[name].find(query).sort('_id', 1)) for name in SILVER]
    ledgers = list(db.etl_processed_files.find({'transformation_version': state['active_transformation_version']}).sort('_id', 1))
    return [*rows, ledgers]


def content_hash(documents):
    return digest(sorted(documents, key=lambda row: row['_id']))


def publication_filter(state):
    return {'_id': 'pipeline-state', **{key: state.get(key) for key in ('cas_revision', 'silver_revision',
        'active_transformation_version', 'active_silver_generation', 'active_gold_generation')},
        'silver_dirty': False, 'review_required': False, 'recovery_execution_id': None}


def valid_generation(db, generation, input_fingerprint, version):
    if not generation:
        return False
    execution = db.etl_batches.find_one({'stage': 'gold', 'gold_generation_id': generation})
    stats = (execution or {}).get('gold_summary')
    if not stats or execution.get('input_fingerprint') != input_fingerprint or execution.get('calculation_version') != version:
        return False
    for name, count, checksum in zip(GOLD, ('daily_count', 'reaction_count'), ('daily_sha256', 'reactions_sha256')):
        actual = list(db[name].find({'generation_id': generation}).sort('_id', 1))
        if len(actual) != stats.get(count) or content_hash(actual) != stats.get(checksum):
            return False
    return True


def run_gold(config, db, dry_run=False, calculation_version='1.0.0', after_write=None, before_publish=None):
    with writer_lock(config.state_root):
        return _run_gold(config, db, dry_run, calculation_version, after_write, before_publish)


def _run_gold(config, db, dry_run=False, calculation_version='1.0.0', after_write=None, before_publish=None):
    if not re.fullmatch(r'\d+\.\d+\.\d+', calculation_version):
        raise ProcessingError('INVALID_CALCULATION_VERSION')
    state = db.etl_batches.find_one({'_id': 'pipeline-state'})
    ready(state)
    inputs = read_inputs(db, state)
    fp = fingerprint(*inputs, state, calculation_version)
    active = state.get('active_gold_generation')
    if state.get('active_calculation_version') == calculation_version and valid_generation(db, active, fp, calculation_version):
        if not dry_run:
            # The pointer is authoritative if publication committed before the audit update.
            build = db.etl_batches.find_one({'stage': 'gold', 'gold_generation_id': active})
            if build['status'] != 'COMPLETED' or not build['gold_summary'].get('published'):
                db.etl_batches.update_one({'_id': build['_id']}, {'$set': {'status': 'COMPLETED',
                    'completed_at': now(), 'gold_summary.published': True,
                    'succeeded_count': build['gold_summary']['daily_count'] + build['gold_summary']['reaction_count']}})
            if state.get('gold_refresh_pending'):
                reconciled = db.etl_batches.update_one(publication_filter(state), {'$set': {
                    'gold_refresh_pending': False, 'updated_at': now()}, '$inc': {'cas_revision': Int64(1)}})
                if reconciled.matched_count != 1:
                    raise ProcessingError('GOLD_STALE_PUBLICATION')
        return {'status': 'COMPLETED', 'action': 'SKIPPED', 'dry_run': dry_run, 'generation_id': active,
            'input_fingerprint': fp, 'reason': 'VALID_GENERATION_WITH_IDENTICAL_INPUTS'}
    execution_id, generation = str(uuid.uuid4()), 'gold:' + str(uuid.uuid4())
    started = now()
    # BSON stores milliseconds; use the identical precision for persisted content hashes.
    started = started.replace(microsecond=started.microsecond // 1000 * 1000)
    daily, reactions, summary = build_gold(*inputs, state, generation, execution_id, started, calculation_version)
    stats = {key: summary[key] for key in ('daily_count', 'reaction_count', 'eligible_sec_count', 'eligible_announcement_count')}
    stats.update(daily_sha256=content_hash(daily), reactions_sha256=content_hash(reactions), published=False)
    result = {'status': 'COMPLETED', 'action': 'DRY_RUN' if dry_run else 'PUBLISHED', 'dry_run': dry_run,
        'execution_id': execution_id, 'generation_id': generation, 'calculation_version': calculation_version, **summary}
    if dry_run:
        return result
    db.etl_batches.update_many({'kind': 'execution', 'stage': 'gold', 'status': 'RUNNING'}, {'$set': {'status': 'INTERRUPTED', 'completed_at': now()}})
    document = {'_id': execution_id, 'kind': 'execution', 'stage': 'gold', 'requested_sources': ['huggingface','sec','nvidia'],
        'transformation_version': state['active_transformation_version'], 'calculation_version': calculation_version,
        'status': 'RUNNING', 'started_at': started, 'completed_at': None, 'input_fingerprint': fp,
        'planned_count': len(daily) + len(reactions), 'succeeded_count': 0, 'failed_count': 0, 'skipped_count': 0,
        'silver_generation': state['active_silver_generation'], 'gold_generation_id': generation, 'gold_summary': stats}
    db.etl_batches.insert_one(document)
    published = False
    try:
        written = 0
        for name, rows in zip(GOLD, (daily, reactions)):
            for offset in range(0, len(rows), 500):
                chunk = rows[offset:offset + 500]
                db[name].insert_many(chunk, ordered=True)
                written += len(chunk)
                if after_write:
                    after_write(name, written)
        if not valid_generation(db, generation, fp, calculation_version):
            raise ProcessingError('GOLD_GENERATION_INTEGRITY_FAILED')
        if before_publish:
            before_publish()
        latest = db.etl_batches.find_one({'_id': 'pipeline-state'})
        ready(latest)
        if fingerprint(*read_inputs(db, latest), latest, calculation_version) != fp:
            raise ProcessingError('GOLD_INPUT_CHANGED')
        matched = db.etl_batches.update_one(publication_filter(state), {'$set': {
            'active_gold_generation': generation, 'active_calculation_version': calculation_version,
            'gold_refresh_pending': False, 'updated_at': now()}, '$inc': {'cas_revision': Int64(1)}})
        if matched.matched_count != 1:
            raise ProcessingError('GOLD_STALE_PUBLICATION')
        published = True
        stats['published'] = True
        db.etl_batches.update_one({'_id': execution_id}, {'$set': {'status': 'COMPLETED', 'completed_at': now(),
            'succeeded_count': written, 'gold_summary': stats, 'summary': json.dumps(result, default=str)}})
        return result
    except Exception as error:
        code = error.code if isinstance(error, ProcessingError) else 'GOLD_GENERATION_FAILED'
        # If the pointer committed, a later audit failure must never invalidate a valid published generation.
        if published:
            return {**result, 'audit_warning': 'GOLD_PUBLICATION_AUDIT_UPDATE_FAILED'}
        # Silver may have advanced, invalidating the captured publication CAS.
        # Mark the previous pointer stale without touching a newer publisher's pointer.
        db.etl_batches.update_one({'_id': 'pipeline-state', 'active_gold_generation': state.get('active_gold_generation')},
            {'$set': {'gold_refresh_pending': True, 'updated_at': now()}})
        db.etl_batches.update_one({'_id': execution_id}, {'$set': {'status': 'FAILED', 'completed_at': now(),
            'failed_count': 1, 'summary': code}})
        error_hash = digest([execution_id, code])
        db.etl_errors.insert_one({'_id': execution_id + ':' + error_hash, 'execution_id': execution_id,
            'error_fingerprint': error_hash, 'stage': 'gold', 'error_code': code, 'severity': 'ERROR',
            'retryable': True, 'message': code, 'first_seen_at': now(), 'last_seen_at': now(), 'occurrences': 1})
        raise ProcessingError(code) from None
