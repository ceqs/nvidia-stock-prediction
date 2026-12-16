from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from nvda_dashboard.client import APIError
from nvda_dashboard.scheduling import scheduling_rows, freshness_rows, history_rows


def statuses():
    return [dict(service='extractor', enabled=True, health='HEALTHY', timezone='Europe/Madrid',
                 status='UNCHANGED', jobs=[dict(id='huggingface', enabled=True, cron='0 8 * * *',
                 status='UNCHANGED', latest_source_at='2026-01-02', duration_ms=0)], history=[]),
            dict(service='transformer', enabled=False, health='DISABLED', jobs=[], history=[])]


def test_five_processes_and_dependent_gold_with_unknown_evidence():
    rows = scheduling_rows(statuses())
    assert len(rows) == 5
    assert rows[0]['Frequency'] == '0 8 * * *'
    assert rows[0]['Duration'] == '0.00 s'
    assert rows[0]['Last run (UTC)'] == 'Unavailable'
    assert rows[-1]['Next run (UTC)'] == 'Dependent stage'
    assert rows[-1]['Frequency'] == 'After Silver'
    assert 'Unavailable' in rows[1]['Status']


def test_source_date_does_not_imply_fresh_data_or_check_success():
    row = freshness_rows(statuses())[0]
    assert row['Latest record (date / UTC)'] == '2026-01-02'
    assert row['Last check (UTC)'] == 'Unavailable'
    assert row['Freshness evidence'] == 'Latest record reported'
    assert 'Unchanged' in row['Check result']


def test_history_bounded_and_newest_first_with_trigger_and_counts():
    data = statuses()
    data[0]['history'] = [dict(started_at=f'2026-01-02T00:{i:02d}:00Z', trigger='scheduled',
        status='PARTIAL', counts={'failed': 1}, duration_ms=1200) for i in range(60)]
    rows = history_rows(data)
    assert len(rows) == 50
    assert '00:59' in rows[0]['Started (UTC)']
    assert rows[0]['Trigger'] == 'scheduled'
    assert rows[0]['Processing counts'] == 'failed: 1'
    assert 'Partial' in rows[0]['Result']


def pipeline_app():
    from nvda_dashboard.app import main
    main()


def test_pipeline_remains_visible_during_database_outage():
    calls = []
    def get(client, path, params=None):
        calls.append((path, params))
        if path == 'pipeline/schedules':
            return {'data': statuses(), 'meta': {'generation_id': None}}
        raise APIError()
    with patch('nvda_dashboard.client.APIClient.get', get):
        app = AppTest.from_function(pipeline_app)
        app.session_state['navigation'] = 'Data Pipeline'
        app.session_state['generation_id'] = 'old-generation'
        app.run()
    assert not app.exception
    assert any(item.value == 'Automatic ETL Scheduling' for item in app.subheader)
    assert any('continues independently' in item.value for item in app.warning)
    assert len(app.dataframe[0].value) == 5
    assert calls[0] == ('pipeline/schedules', None)
    assert all(path in ('pipeline/schedules', 'metadata') for path, _ in calls)
    assert any('30 seconds' in item.value for item in app.caption)


def test_missing_scheduler_information_is_not_success():
    def get(client, path, params=None):
        if path == 'pipeline/schedules':
            return {'data': [{'service': 'extractor'}, {'service': 'transformer'}], 'meta': {}}
        raise APIError()
    with patch('nvda_dashboard.client.APIClient.get', get):
        app = AppTest.from_function(pipeline_app)
        app.session_state['navigation'] = 'Data Pipeline'
        app.run()
    assert not app.exception
    assert len(app.dataframe[0].value) == 5
    assert sum('scheduler unavailable' in item.value for item in app.warning) == 2
    assert any('No automatic execution history' in item.value for item in app.info)


def test_monitoring_reads_fresh_status_on_each_render():
    calls = []
    def get(client, path, params=None):
        calls.append(path)
        if path == 'pipeline/schedules':
            return {'data': statuses(), 'meta': {}}
        raise APIError()
    with patch('nvda_dashboard.client.APIClient.get', get):
        app = AppTest.from_function(pipeline_app)
        app.session_state['navigation'] = 'Data Pipeline'
        app.run()
        app.run()
    assert calls.count('pipeline/schedules') == 2
    assert not app.exception


def test_other_pages_do_not_poll_scheduling():
    calls = []
    def get(client, path, params=None):
        calls.append(path)
        raise APIError()
    with patch('nvda_dashboard.client.APIClient.get', get):
        app = AppTest.from_function(pipeline_app)
        app.run()
    assert not app.exception
    assert 'pipeline/schedules' not in calls


def test_operational_timestamps_show_seconds_in_utc():
    from nvda_dashboard.scheduling import precise_timestamp
    assert precise_timestamp('2026-12-16T10:42:35+01:00') == '16 Dec 2026 · 09:42:35 UTC'
    assert precise_timestamp('2026-12-16T09:42:35') == '16 Dec 2026 · 09:42:35 UTC'
    assert precise_timestamp(None) == 'Unavailable'
    assert precise_timestamp('invalid') == 'Unavailable'


def test_monitoring_table_timestamps_are_compact_utc():
    from nvda_dashboard.scheduling import table_timestamp
    assert table_timestamp('2026-12-16T10:42:35+01:00') == '2026-12-16 09:42'
    assert table_timestamp(None) == 'Unavailable'
    assert table_timestamp('invalid') == 'Unavailable'
    assert list(scheduling_rows(statuses())[0]) == ['Process', 'Frequency', 'Last run (UTC)', 'Next run (UTC)', 'Status', 'Duration']
