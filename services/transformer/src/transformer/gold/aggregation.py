"""Pure generation building from bounded Silver inputs; no Bronze access."""
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
from bson import Int64, json_util
from transformer.errors import ProcessingError
from transformer.gold.calendar import TradingCalendar, CALENDAR_VERSION
from transformer.gold.metrics import financial_metrics, number, ratio

SOURCES = ('huggingface', 'sec', 'nvidia')


def digest(value):
    return hashlib.sha256(json.dumps(json.loads(json_util.dumps(value)), sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def fingerprint(prices, filings, announcements, processed_files, state, calculation_version):
    return digest({'inputs': [[*sorted(rows, key=lambda x: x['_id'])] for rows in (prices, filings, announcements, processed_files)],
        'silver_generation': state['active_silver_generation'], 'silver_revision': state['silver_revision'],
        'transformation_version': state['active_transformation_version'], 'source_states': state.get('source_states', {}),
        'calculation_version': calculation_version, 'calendar_version': CALENDAR_VERSION})


def build_gold(prices, filings, announcements, processed_files, state, generation_id, execution_id, built_at, calculation_version='1.0.0'):
    if not prices:
        raise ProcessingError('GOLD_NO_MARKET_PRICES')
    stamps = [r['session'] for r in prices] + [r.get('accepted_at') for r in filings] + [r.get('published_at') for r in announcements]
    dates = [v.date().isoformat() if isinstance(v, datetime) else v for v in stamps if isinstance(v, (str, datetime))]
    calendar = TradingCalendar(min(dates), max(dates))
    fp = fingerprint(prices, filings, announcements, processed_files, state, calculation_version)
    lineage = {'build_execution_id': execution_id, 'input_fingerprint': fp,
        'silver_generation': state['active_silver_generation'], 'silver_revision': Int64(state['silver_revision']),
        'transformation_version': state['active_transformation_version']}
    common = {'generation_id': generation_id, 'symbol': 'NVDA', 'calculation_version': calculation_version,
        'calendar_version': CALENDAR_VERSION, 'built_at': built_at, 'lineage': lineage}
    groups = {source: defaultdict(list) for source in ('sec', 'nvidia')}
    events, invalid_events = [], []
    seen = set()
    for source, rows, timestamp_key in [('sec', filings, 'accepted_at'), ('nvidia', announcements, 'published_at')]:
        for row in rows:
            identity = (source, row['_id'])
            if identity in seen:
                raise ProcessingError('GOLD_DUPLICATE_EVENT_ID')
            seen.add(identity)
            timestamp = row.get(timestamp_key)
            anchor, bucket = calendar.assign(timestamp)
            form = row.get('form', '').strip().upper()
            event = {'source': source, 'row': row, 'timestamp': timestamp, 'anchor': anchor, 'bucket': bucket,
                     'form': form, 'base_form': form.removesuffix('/A')}
            if anchor is None:
                invalid_events.append({'source': source, 'record_id': row['_id'], 'reason': 'MISSING_OR_INVALID_EVENT_TIMESTAMP'})
                continue
            groups[source][anchor].append(event)
            if source == 'nvidia' or event['base_form'] in ('8-K', '10-K', '10-Q'):
                events.append(event)
    coverage = {}
    for source, rows, date_key in [('huggingface', prices, 'session'), ('sec', filings, 'accepted_at'), ('nvidia', announcements, 'published_at')]:
        ledgers = [r for r in processed_files if r['source'] == source and r.get('state') == 'COMPLETED']
        latest = max(ledgers, key=lambda r: r['source_extracted_at']) if ledgers else {}
        observed = sorted(r[date_key].date().isoformat() if isinstance(r.get(date_key), datetime) else r[date_key] for r in rows if r.get(date_key))
        coverage[source] = {'coverage': 'LIMITED' if rows or ledgers else 'UNAVAILABLE',
            'source_date_min': observed[0] if observed else None, 'source_date_max': observed[-1] if observed else None,
            'processing_id': latest.get('processing_id'), 'source_sha256': latest.get('sha256'),
            'source_extracted_at': latest.get('source_extracted_at'), 'latest_success_at': latest.get('completed_at'),
            'latest_manifest_path': latest.get('last_manifest_path'), 'latest_manifest_sha256': latest.get('last_manifest_sha256')}
    lineage['source_states'] = coverage
    def counts(source, day):
        selected = groups[source].get(day, [])
        bounds = sorted(groups[source])
        within = bounds[0] <= day <= bounds[-1] if bounds else None
        result = {'observed_effective_count': len(selected), 'total_count': None,
            'coverage': coverage[source]['coverage'], 'record_ids': [e['row']['_id'] for e in selected],
            'within_observed_range': within, 'coverage_reason': 'UNAVAILABLE_SOURCE' if coverage[source]['coverage'] == 'UNAVAILABLE' else ('INCOMPLETE_HISTORY' if within else 'OUTSIDE_OBSERVED_RANGE')}
        if source == 'sec':
            result.update(form_counts=dict(Counter(e['form'] for e in selected)),
                has_8k=any(e['base_form'] == '8-K' for e in selected), has_10k=any(e['base_form'] == '10-K' for e in selected),
                has_10q=any(e['base_form'] == '10-Q' for e in selected), has_amendment=any(e['form'].endswith('/A') for e in selected))
        else:
            result['has_announcement'] = bool(selected)
        return result
    by_session = {r['session']: r for r in prices}
    if len(by_session) != len(prices) or any(r.get('symbol') != 'NVDA' or r['session'] not in calendar.positions for r in prices):
        raise ProcessingError('GOLD_INVALID_MARKET_IDENTITY')
    daily = []
    for row in sorted(prices, key=lambda r: r['session']):
        day = row['session']
        metrics = financial_metrics(row, by_session, calendar)
        daily.append({**common, '_id': digest([generation_id, 'daily', row['symbol'], day]), 'session': day,
            **{k: float(row[k]) if number(row.get(k), True) else None for k in ('open', 'high', 'low', 'close', 'adjusted_close')}, 'volume': Int64(row['volume']) if row.get('volume') is not None else None,
            'market_id': row['_id'], 'adjustment_provenance': row.get('adjustment_provenance'),
            'price_status': 'AVAILABLE' if number(row.get('adjusted_close'), True) else 'QUALITY_BLOCKED',
            **metrics, 'sec': counts('sec', day), 'announcements': counts('nvidia', day), 'coverage': coverage,
            'quality_flags': ['INCOMPLETE_SOURCE_COVERAGE'] + (['UNALIGNED_SOURCE_EVENTS'] if invalid_events else []) + (['INVALID_MARKET_PRICE'] if not all(number(row.get(k), True) for k in ('open','high','low','close','adjusted_close')) else [])})
    reactions = []
    last_market = max(by_session)
    for event in events:
        row, anchor = event['row'], event['anchor']
        base = calendar.offset(anchor, -1)
        reference = by_session.get(base, {}).get('adjusted_close')
        for window in (1, 3, 5):
            end = calendar.offset(anchor, window - 1)
            target = by_session.get(end, {}).get('adjusted_close')
            status, reason = 'READY', None
            if reference is None:
                status, reason = 'MISSING_REFERENCE', 'REFERENCE_SESSION_UNAVAILABLE'
            elif not number(reference, True):
                status, reason = 'INVALID_SOURCE', 'INVALID_REFERENCE_PRICE'
            elif target is None:
                status, reason = ('PENDING_PRICES', 'FUTURE_TARGET_SESSION') if end and end > last_market else ('INVALID_SOURCE', 'TARGET_SESSION_MISSING')
            elif not number(target, True):
                status, reason = 'INVALID_SOURCE', 'INVALID_TARGET_PRICE'
            flags = ['DESCRIPTIVE_NOT_CAUSAL', 'PUBLICATION_TIME_NOT_PROVEN_AVAILABILITY']
            if event['bucket'] == 'INTRADAY':
                flags.append('INCLUDES_PRE_EVENT_PRICE_MOVEMENT')
            reactions.append({**common, '_id': digest([generation_id, event['source'], row['_id'], window]),
                'event_source': event['source'], 'event_id': row['_id'], 'window_id': f'{window}D',
                'lineage': {**lineage, 'contributing_ids': [row['_id']], 'source_states': {**coverage, event['source']: {**coverage[event['source']],
                    'source_sha256': row.get('source_sha256', coverage[event['source']]['source_sha256']),
                    'source_extracted_at': row.get('source_extracted_at', coverage[event['source']]['source_extracted_at']),
                    'processing_id': row.get('processing_id', coverage[event['source']]['processing_id'])}}},
                'event_at': event['timestamp'], 'event_type': event['form'] if event['source'] == 'sec' else 'PRESS_RELEASE',
                'event_title': row.get('title'),
                'timing_bucket': event['bucket'], 'anchor_session': anchor, 'base_session': base, 'end_session': end,
                'base_adjusted_close': float(reference) if number(reference, True) else None,
                'end_adjusted_close': float(target) if number(target, True) else None,
                'adjusted_return': ratio(target, reference) if status == 'READY' else None,
                'status': status, 'window_sessions': window, 'missing_reason': reason,
                'source_modified_at': row.get('source_modified_at'), 'related_event_ids': [], 'causal_attribution': False, 'quality_flags': flags})
    summary = {'daily_count': len(daily), 'reaction_count': len(reactions), 'eligible_sec_count': sum(e['source'] == 'sec' for e in events),
        'eligible_announcement_count': sum(e['source'] == 'nvidia' for e in events),
        'eligible_sec_by_form': dict(Counter(e['form'] for e in events if e['source'] == 'sec')),
        'reaction_status_counts': dict(Counter(r['status'] for r in reactions)),
        'unmapped_events': invalid_events, 'effective_event_counts': {s: sum(map(len, groups[s].values())) for s in groups},
        'outside_market_counts': {s: sum(len(v) for day, v in groups[s].items() if day not in by_session) for s in groups},
        'input_fingerprint': fp}
    return daily, reactions, summary
