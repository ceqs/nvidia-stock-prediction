"""Deterministic orchestration tests; no provider or development database access."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import json
import pytest
from transformer import scheduler as s
from transformer.bronze.manifest_reader import Discovery
from transformer.config import Config
from transformer.errors import ProcessingError


@pytest.fixture
def setup(tmp_path, monkeypatch):
    settings = s.Settings(status_root=tmp_path / 'status')
    config = Config(state_root=tmp_path / 'state')
    state = dict(active_transformation_version='1.0.0', active_silver_generation='silver:1.0.0',
                 active_gold_generation='gold:1', active_calculation_version='1.0.0')
    db = Mock()
    db.etl_batches.find_one.side_effect = lambda q: state if q.get('_id') == 'pipeline-state' else {'status': 'COMPLETED', 'gold_summary': {'published': True}}
    db.etl_processed_files.find_one.return_value = {'state': 'COMPLETED'}
    monkeypatch.setattr(s, 'connect', lambda _: db)
    monkeypatch.setattr(s, 'discover', lambda *a: Discovery())
    monkeypatch.setattr(s, 'read_inputs', lambda *a: [[], [], [], []])
    monkeypatch.setattr(s, 'fingerprint', lambda *a: 'fingerprint')
    monkeypatch.setattr(s, 'valid_generation', lambda *a: True)
    silver, gold = Mock(return_value={'status': 'COMPLETED', 'inserted': 1}), Mock(return_value={'status': 'COMPLETED', 'action': 'PUBLISHED'})
    monkeypatch.setattr(s, '_run', silver)
    monkeypatch.setattr(s, '_run_gold', gold)
    monitor = s.Monitor(settings)
    return SimpleNamespace(settings=settings, config=config, state=state, db=db, silver=silver, gold=gold,
                           monitor=monitor, runner=s.Runner(config, settings, monitor))


def test_no_work_does_not_invoke_audit_or_append_history(setup):
    for _ in range(3):
        setup.runner.cycle()
    setup.silver.assert_not_called()
    setup.gold.assert_not_called()
    assert setup.monitor.data['history'] == []
    assert setup.monitor.data['status'] == 'SKIPPED'
    assert setup.monitor.data['pending_work'] is False
    assert not any('insert' in str(c) or 'update' in str(c) for c in setup.db.mock_calls)


@pytest.mark.parametrize('field,value', [('silver_dirty', True), ('recovery_execution_id', 'retry')])
def test_recovery_runs_silver_then_gold(setup, field, value):
    setup.state[field] = value
    setup.runner.cycle()
    setup.silver.assert_called_once()
    setup.gold.assert_called_once()
    assert setup.monitor.data['status'] == 'COMPLETED'


@pytest.mark.parametrize('field,value', [('gold_refresh_pending', True), ('active_calculation_version', '0.9.0'), ('active_gold_generation', None)])
def test_gold_only_work(setup, field, value):
    setup.state[field] = value
    setup.runner.cycle()
    setup.silver.assert_not_called()
    setup.gold.assert_called_once()


def test_invalid_gold_integrity_and_audit_repair(setup, monkeypatch):
    monkeypatch.setattr(s, 'valid_generation', lambda *a: False)
    assert s.work_plan(setup.config, setup.db, setup.settings)[:2] == (False, True)
    monkeypatch.setattr(s, 'valid_generation', lambda *a: True)
    setup.db.etl_batches.find_one.side_effect = lambda q: setup.state if q.get('_id') else {'status': 'RUNNING', 'gold_summary': {'published': False}}
    assert s.work_plan(setup.config, setup.db, setup.settings)[:2] == (False, True)


def snapshot():
    return SimpleNamespace(source='sec', acquired_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                           observations=[{'observed_at': datetime(2026, 1, 1, tzinfo=timezone.utc)}], processing_id=lambda version: version)


def test_new_snapshot_and_version_reprocessing(setup, monkeypatch):
    monkeypatch.setattr(s, 'discover', lambda *a: Discovery(snapshots=[snapshot()], historical_failed_results=1))
    setup.db.etl_processed_files.find_one.return_value = None
    assert s.work_plan(setup.config, setup.db, setup.settings)[0]
    setup.db.etl_processed_files.find_one.return_value = {'state': 'COMPLETED'}
    setup.state['active_transformation_version'] = '0.9.0'
    assert s.work_plan(setup.config, setup.db, setup.settings)[0]
    setup.runner.cycle()
    setup.silver.assert_called_once()


def test_empty_bronze_and_initialized_empty_database(setup):
    setup.state.update(active_silver_generation=None, active_gold_generation=None, active_transformation_version=None)
    setup.runner.cycle()
    setup.silver.assert_not_called()
    setup.gold.assert_not_called()
    assert setup.monitor.data['status'] == 'PENDING'
    assert setup.monitor.data['history'] == []


@pytest.mark.parametrize('field,value', [('review_required', True), ('active_transformation_version', '2.0.0')])
def test_manual_review_blocks_writes(setup, field, value):
    setup.state[field] = value
    setup.runner.cycle()
    setup.silver.assert_not_called()
    setup.gold.assert_not_called()
    assert setup.monitor.data['status'] == 'REVIEW_REQUIRED'
    assert setup.monitor.data['history'] == []


def test_database_failure_then_recovery(setup, monkeypatch):
    monkeypatch.setattr(s, 'connect', Mock(side_effect=RuntimeError('secret connection text')))
    setup.runner.cycle()
    assert setup.monitor.data['last_error'] == 'DATABASE_OR_PROCESSING_ERROR'
    assert 'secret' not in setup.monitor.path.read_text()
    monkeypatch.setattr(s, 'connect', lambda _: setup.db)
    setup.runner.cycle()
    assert setup.monitor.data['status'] == 'SKIPPED'
    assert setup.monitor.data['consecutive_failures'] == 0


def test_failed_gold_retries_next_cycle(setup):
    setup.state['gold_refresh_pending'] = True
    setup.gold.side_effect = [ProcessingError('GOLD_GENERATION_FAILED'), {'status': 'COMPLETED'}]
    setup.runner.cycle()
    assert setup.monitor.data['status'] == 'FAILED'
    setup.runner.cycle()
    assert setup.monitor.data['status'] == 'COMPLETED'
    assert setup.gold.call_count == 2


def test_partial_silver_stops_gold(setup):
    setup.state['silver_dirty'] = True
    setup.silver.return_value = {'status': 'PARTIAL'}
    setup.runner.cycle()
    setup.gold.assert_not_called()
    assert setup.monitor.data['status'] == 'PARTIAL'


def test_shared_manual_writer_lock_and_local_overlap(setup):
    with s.writer_lock(setup.config.state_root):
        setup.runner.cycle()
    assert setup.monitor.data['last_error'] == 'WRITER_LOCK_BUSY'
    assert setup.monitor.data['history'] == []
    setup.runner.lock.acquire()
    try:
        setup.runner.cycle()
    finally:
        setup.runner.lock.release()
    setup.silver.assert_not_called()


def test_bounded_monitor_atomic_restart_and_health(setup):
    setup.state['gold_refresh_pending'] = True
    for _ in range(55):
        setup.runner.cycle()
    assert len(setup.monitor.data['history']) == 50
    restored = s.Monitor(setup.settings)
    assert len(restored.data['history']) == 50
    assert restored.data['last_success_at']
    assert not s.healthcheck(restored.path)
    restored.write(scheduler_running=True, heartbeat_at=s.stamp())
    assert s.healthcheck(restored.path)
    restored.write(heartbeat_at=(s.now() - timedelta(seconds=91)).isoformat())
    assert not s.healthcheck(restored.path)
    restored.write(enabled=False, scheduler_running=False, status='DISABLED', heartbeat_at=s.stamp())
    assert s.healthcheck(restored.path)
    restored.write(status='STOPPED')
    assert not s.healthcheck(restored.path)
    assert not list(restored.path.parent.glob('.transformer-*'))


def test_cron_defaults_timezone_and_invalid_configuration(monkeypatch):
    settings = s.Settings()
    trigger = settings.trigger()
    winter = trigger.get_next_fire_time(None, datetime(2026, 1, 1, tzinfo=timezone.utc))
    summer = trigger.get_next_fire_time(None, datetime(2026, 7, 1, tzinfo=timezone.utc))
    assert winter.utcoffset() == timedelta(hours=1)
    assert summer.utcoffset() == timedelta(hours=2)
    for expression in ('bad', '* * * * * *', '90 * * * *'):
        with pytest.raises(ValueError):
            s.Settings(cron=expression).trigger()
    monkeypatch.setenv('TRANSFORMER_SCHEDULER_ENABLED', 'maybe')
    with pytest.raises(ValueError):
        s.Settings.from_env()


@pytest.mark.parametrize('dispatcher_alive', [True, False])
def test_serve_registration_startup_coalescing_shutdown(setup, monkeypatch, dispatcher_alive):
    scheduler = Mock()
    scheduler.running = True
    scheduler._thread.is_alive.return_value = dispatcher_alive
    scheduler.get_job.return_value = SimpleNamespace(next_run_time=s.now())
    stop = Mock()
    stop.is_set.side_effect = [False, True]
    done = Mock()
    done.wait.return_value = True
    events = iter([stop, done])
    monkeypatch.setattr(s.Settings, 'from_env', lambda: setup.settings)
    monkeypatch.setattr(s.Config, 'from_env', lambda: setup.config)
    monkeypatch.setattr(s, 'BackgroundScheduler', Mock(return_value=scheduler))
    monkeypatch.setattr(s.signal, 'signal', Mock())
    # Thread uses its own Event internally, so leave real threading primitives intact.
    real_event = s.threading.Event
    monkeypatch.setattr(s.threading, 'Event', lambda: next(events, real_event()))
    monkeypatch.setattr(s.threading, 'Thread', lambda target: SimpleNamespace(start=target, join=lambda: None))
    assert s.serve() == (0 if dispatcher_alive else 1)
    assert scheduler.add_job.call_args_list[0].kwargs['id'] == 'silver'
    assert scheduler.add_job.call_args_list[1].kwargs['args'] == ['startup']
    assert s.BackgroundScheduler.call_args.kwargs['job_defaults'] == {'coalesce': True, 'max_instances': 1, 'misfire_grace_time': 60}
    scheduler.shutdown.assert_called_once_with(wait=True)
    assert json.loads(setup.monitor.path.read_text())['status'] == 'STOPPED'


def test_disabled_service_real_process_heartbeat_and_graceful_stop(tmp_path):
    import os
    import subprocess
    import sys
    import time
    env = dict(os.environ, SCHEDULER_STATUS_ROOT=str(tmp_path), TRANSFORMER_SCHEDULER_ENABLED='false')
    process = subprocess.Popen([sys.executable, '-m', 'transformer.main', '--scheduled'], env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        path = tmp_path / 'transformer.json'
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline and not path.exists():
            time.sleep(.05)
        assert path.exists()
        assert s.healthcheck(path)
        assert json.loads(path.read_text())['status'] == 'DISABLED'
        process.terminate()
        assert process.wait(timeout=8) == 0
        assert not s.healthcheck(path)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def test_monitor_owner_lock_rejects_second_scheduler_without_status_write(setup, monkeypatch):
    monkeypatch.setattr(s.Settings, 'from_env', lambda: setup.settings)
    monkeypatch.setattr(s.Config, 'from_env', lambda: setup.config)
    setup.monitor.write(status='RUNNING', heartbeat_at=s.stamp())
    before = setup.monitor.path.read_bytes()
    with s.scheduler_owner(setup.settings.status_root):
        assert s.serve() == 1
        assert setup.monitor.path.read_bytes() == before
        # Independent manual ETL writer lock remains available.
        with s.writer_lock(setup.config.state_root):
            pass
    # Ownership is immediately reclaimable after orderly exit or process death.
    with s.scheduler_owner(setup.settings.status_root):
        pass


@pytest.mark.parametrize('running,thread,expected', [
    (False, None, False), (True, None, False),
    (True, SimpleNamespace(is_alive=lambda: False), False),
    (True, SimpleNamespace(is_alive=lambda: True), True),
])
def test_dispatcher_liveness(running, thread, expected):
    assert s.scheduler_alive(SimpleNamespace(running=running, _thread=thread)) is expected
