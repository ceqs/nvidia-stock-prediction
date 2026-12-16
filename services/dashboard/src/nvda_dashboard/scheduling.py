"""REST monitoring presentation; unknown values never imply successful processing."""
import pandas as pd
import streamlit as st
from nvda_dashboard.components import cards, compact_stats
from nvda_dashboard.formatting import timestamp, numeric

PROCESSES = {
    'huggingface': 'Hugging Face Market Prices', 'sec': 'SEC EDGAR',
    'nvidia': 'NVIDIA Newsroom', 'silver': 'Silver Transformation',
    'gold': 'Gold Calculation and Publication',
}
INDICATORS = {'COMPLETED': '✓', 'UNCHANGED': '＝', 'FAILED': '✕', 'PARTIAL': '◐',
              'SKIPPED': '–', 'PENDING': '◷', 'RUNNING': '↻', 'REVIEW_REQUIRED': '!'}


def precise_timestamp(value):
    """Show operational heartbeat/check instants with second-level UTC precision."""
    if not value:
        return 'Unavailable'
    try:
        stamp = pd.Timestamp(value)
        stamp = stamp.tz_localize('UTC') if stamp.tzinfo is None else stamp.tz_convert('UTC')
        return stamp.strftime('%d %b %Y · %H:%M:%S UTC')
    except (ValueError, TypeError):
        return 'Unavailable'


def table_timestamp(value):
    """Compact UTC timestamps for monitoring tables; timezone stays in headers."""
    if not value:
        return 'Unavailable'
    try:
        stamp = pd.Timestamp(value)
        stamp = stamp.tz_localize('UTC') if stamp.tzinfo is None else stamp.tz_convert('UTC')
        return stamp.strftime('%Y-%m-%d %H:%M')
    except (ValueError, TypeError):
        return 'Unavailable'


def status_label(value):
    value = value or 'UNAVAILABLE'
    return f"{INDICATORS.get(value, '·')} {value.replace('_', ' ').title()}"


def duration(value):
    return f'{value / 1000:,.2f} s' if numeric(value) else 'Unavailable'


def pending(value):
    return 'Yes' if value is True else 'No' if value is False else 'Unknown'


def scheduling_rows(statuses):
    jobs = {job['id']: (service, job) for service in statuses for job in service.get('jobs', [])}
    rows = []
    for key, name in PROCESSES.items():
        service, job = jobs.get(key, ({}, {}))
        frequency = ('After Silver' if key == 'gold' else job.get('cron') or 'Unavailable')
        rows.append({'Process': name, 'Frequency': frequency,
                     'Last run (UTC)': table_timestamp(job.get('last_started_at')),
                     'Next run (UTC)': 'Dependent stage' if key == 'gold' else table_timestamp(job.get('next_run_at')),
                     'Status': status_label('DISABLED' if job.get('enabled') is False or service.get('enabled') is False else job.get('status')),
                     'Duration': duration(job.get('duration_ms'))})
    return rows


def freshness_rows(statuses):
    rows = []
    for service in statuses:
        if service.get('service') != 'extractor':
            continue
        for job in service.get('jobs', []):
            if job['id'] not in ('huggingface', 'sec', 'nvidia'):
                continue
            latest = job.get('latest_source_at')
            # Civil market dates have no timezone; instants are converted to UTC.
            record = latest if latest and len(latest) == 10 else table_timestamp(latest)
            rows.append({'Source': PROCESSES[job['id']],
                         'Last check (UTC)': table_timestamp(job.get('last_success_at')),
                         'Latest record (date / UTC)': record or 'Unavailable',
                         'Last change (UTC)': table_timestamp(job.get('last_changed_at')),
                         'Check result': status_label(job.get('status')),
                         'Freshness evidence': 'Latest record reported' if latest else 'Unknown',
                         'Error code': job.get('last_error') or '—',
                         'Consecutive failures': job.get('consecutive_failures', 0)})
    return rows


def history_rows(statuses):
    entries = [(service['service'], row) for service in statuses for row in service.get('history', [])]
    entries.sort(key=lambda item: item[1].get('started_at') or '', reverse=True)
    return [{'Service': name.title(), 'Trigger': row.get('trigger'),
             'Started (UTC)': table_timestamp(row.get('started_at')),
             'Completed (UTC)': table_timestamp(row.get('completed_at')),
             'Result': status_label(row.get('status')), 'Duration': duration(row.get('duration_ms')),
             'Processing counts': ', '.join(f'{key}: {value}' for key, value in row.get('counts', {}).items()) or 'Unavailable',
             'Error code': row.get('error_code') or '—'} for name, row in entries[:50]]


def render_scheduling(statuses):
    services = {row['service']: row for row in statuses}
    extractor, transformer = services.get('extractor', {}), services.get('transformer', {})
    jobs = extractor.get('jobs', [])
    active = sum(job.get('enabled') is True for job in jobs) if extractor.get('enabled') is True else (0 if extractor.get('enabled') is False else None)
    next_runs = [row['next_run_at'] for row in statuses if row.get('next_run_at') and row.get('enabled')]
    cards([('Extractor scheduler', extractor.get('health', 'UNAVAILABLE'), 'Liveness, not source freshness'),
           ('Transformer scheduler', transformer.get('health', 'UNAVAILABLE'), 'Liveness, not publication readiness'),
           ('Active source schedules', str(active) if active is not None else 'Unavailable', 'Enabled source jobs')])
    compact_stats([('Last successful automatic processing', timestamp(transformer.get('last_success_at'))),
                   ('Next scheduled execution', timestamp(min(next_runs) if next_runs else None)),
                   ('Pending processing', pending(transformer.get('pending_work')))])
    for name in ('extractor', 'transformer'):
        service = services.get(name, {})
        st.caption(f"{name.title()} · {status_label(service.get('status'))} · Timezone: {service.get('timezone') or 'Unavailable'} · Heartbeat: {precise_timestamp(service.get('heartbeat_at'))} · Consecutive failures: {service.get('consecutive_failures', 'Unknown')} · Error: {service.get('last_error') or '—'}")
        if service.get('health', 'UNAVAILABLE') in ('STALE', 'UNAVAILABLE'):
            st.warning(f"{name.title()} scheduler {service.get('health', 'UNAVAILABLE').lower()}. Reported execution information may be historical.")
    st.caption(f"Last transformer check: {precise_timestamp(transformer.get('last_checked_at'))} · Trigger: {transformer.get('last_trigger') or 'Unavailable'}. Skipped polls preserve the last successful automatic processing time.")
    st.dataframe(pd.DataFrame(scheduling_rows(statuses)), hide_index=True, width='stretch')
    st.caption('Frequencies use five-field cron in the configured timezone. Execution timestamps are UTC. Gold is dependent on validated Silver and pending publication work.')
    st.subheader('Source freshness')
    rows = freshness_rows(statuses)
    if rows:
        primary = ['Source', 'Last check (UTC)', 'Latest record (date / UTC)', 'Last change (UTC)', 'Check result']
        st.dataframe(pd.DataFrame(rows)[primary], hide_index=True, width='stretch')
        with st.expander('Source freshness diagnostics'):
            st.dataframe(pd.DataFrame(rows)[['Source', 'Freshness evidence', 'Error code', 'Consecutive failures']], hide_index=True, width='stretch')
    else:
        st.info('Source freshness information is not available yet.')
    st.caption('Last check shows the last successful source check. A successful or unchanged check does not prove current provider data. Latest record dates and detected changes are separate evidence; no freshness threshold is assumed. Pending processing above describes downstream work; job errors and failures are shown per source.')
    st.subheader('Recent automatic executions')
    history = history_rows(statuses)
    if history:
        st.dataframe(pd.DataFrame(history), hide_index=True, width='stretch')
    else:
        st.info('No automatic execution history is available yet.')
    st.caption('At most 50 recent executions are shown across both schedulers. Startup, scheduled and retry triggers remain distinct. No-work heartbeats do not add history.')
