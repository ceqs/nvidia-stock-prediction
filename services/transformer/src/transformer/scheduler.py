"""Bounded monitoring and automatic orchestration; business rules stay in coordinators."""
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import tempfile
import threading
import time
import uuid
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from transformer.config import Config, connect
from transformer.bronze.manifest_reader import discover, SOURCES
from transformer.errors import ProcessingError, LockBusy
from transformer.services.transformation_coordinator import writer_lock, _run
from transformer.gold.coordinator import _run_gold, read_inputs, valid_generation
from transformer.gold.aggregation import fingerprint


def now():
    return datetime.now(timezone.utc)


def stamp():
    return now().isoformat()


def flag(name, default='true'):
    value = os.getenv(name, default).lower()
    if value not in ('true', 'false'):
        raise ValueError('INVALID_SCHEDULER_CONFIGURATION')
    return value == 'true'


@dataclass(frozen=True)
class Settings:
    enabled: bool = True
    startup: bool = True
    timezone: str = 'Europe/Madrid'
    cron: str = '*/5 * * * *'
    status_root: Path = Path('/data/scheduler-status')
    transformation_version: str = '1.0.0'
    calculation_version: str = '1.0.0'

    def trigger(self):
        if any(not re.fullmatch(r'\d+\.\d+\.\d+', v) for v in (self.transformation_version, self.calculation_version)):
            raise ValueError('INVALID_SCHEDULER_CONFIGURATION')
        return CronTrigger.from_crontab(self.cron, timezone=ZoneInfo(self.timezone))

    @classmethod
    def from_env(cls):
        result = cls(flag('TRANSFORMER_SCHEDULER_ENABLED'), flag('TRANSFORMER_RUN_ON_STARTUP'),
                     os.getenv('SCHEDULER_TIMEZONE', 'Europe/Madrid'), os.getenv('TRANSFORMER_CRON', '*/5 * * * *'),
                     Path(os.getenv('SCHEDULER_STATUS_ROOT', '/data/scheduler-status')),
                     os.getenv('TRANSFORMATION_VERSION', '1.0.0'), os.getenv('CALCULATION_VERSION', '1.0.0'))
        result.trigger()
        return result


def work_plan(config, db, settings):
    """Read-only inspection, called under the shared writer lock."""
    state = db.etl_batches.find_one({'_id': 'pipeline-state'})
    if not state:
        raise ProcessingError('PIPELINE_STATE_MISSING')
    if state.get('review_required'):
        raise ProcessingError('MANUAL_REVIEW_REQUIRED')
    active = state.get('active_transformation_version')
    if active and tuple(map(int, active.split('.'))) > tuple(map(int, settings.transformation_version.split('.'))):
        raise ProcessingError('VERSION_DOWNGRADE_REQUIRES_REVIEW')
    discovery = discover(config.bronze_root, config.contract_root)
    silver = bool(state.get('silver_dirty') or state.get('recovery_execution_id'))
    silver |= any((db.etl_processed_files.find_one({'_id': s.processing_id(settings.transformation_version)}) or {}).get('state') != 'COMPLETED' for s in discovery.snapshots)
    silver |= bool(discovery.snapshots and active != settings.transformation_version)
    # A new observation can report an older already-completed hash: let Silver enforce review.
    for source in SOURCES:
        snapshots = [s for s in discovery.snapshots if s.source == source]
        if snapshots:
            newest = max(snapshots, key=lambda s: s.acquired_at)
            latest = max(snapshots, key=lambda s: s.observations[-1]['observed_at'])
            silver |= latest.acquired_at < newest.acquired_at and latest.observations[-1]['observed_at'] > newest.observations[-1]['observed_at']
    if discovery.errors and not silver:
        raise ProcessingError('BRONZE_VALIDATION_FAILED')
    gold = False
    if not silver and state.get('active_silver_generation'):
        inputs = read_inputs(db, state)
        fp = fingerprint(*inputs, state, settings.calculation_version)
        generation = state.get('active_gold_generation')
        build = db.etl_batches.find_one({'stage': 'gold', 'gold_generation_id': generation}) if generation else None
        gold = (state.get('gold_refresh_pending') or state.get('active_calculation_version') != settings.calculation_version
                or not valid_generation(db, generation, fp, settings.calculation_version)
                or not build or build.get('status') != 'COMPLETED' or not build.get('gold_summary', {}).get('published'))
    return bool(silver), bool(gold), bool(state.get('active_gold_generation'))


def nullable():
    return dict(next_run_at=None, last_started_at=None, last_completed_at=None, last_success_at=None,
                duration_ms=None, last_error=None, consecutive_failures=0)


class Monitor:
    def __init__(self, settings):
        self.path = settings.status_root / 'transformer.json'
        self.lock = threading.RLock()
        self.data = dict(schema_version='1.0', service='transformer', enabled=settings.enabled,
                         scheduler_running=False, timezone=settings.timezone, heartbeat_at=None,
                         status='IDLE' if settings.enabled else 'DISABLED', pending_work=None, last_checked_at=None, last_trigger=None,
                         **nullable(), jobs=[], history=[])
        for name in ('silver', 'gold'):
            self.data['jobs'].append(dict(id=name, enabled=settings.enabled, cron=settings.cron if name == 'silver' else None,
                dependent_on='silver' if name == 'gold' else None, status=self.data['status'],
                latest_source_at=None, last_changed_at=None, **nullable()))
        try:
            if self.path.stat().st_size <= 1024 * 1024:
                previous = json.loads(self.path.read_text())
                if previous.get('schema_version') == '1.0' and previous.get('service') == 'transformer':
                    for key in ('history', 'last_success_at', 'last_started_at', 'last_completed_at', 'duration_ms', 'consecutive_failures'):
                        if key in previous:
                            self.data[key] = previous[key][-50:] if key == 'history' else previous[key]
                    for job in self.data['jobs']:
                        old = next((j for j in previous.get('jobs', []) if j.get('id') == job['id']), {})
                        for key in ('last_success_at', 'last_started_at', 'last_completed_at', 'duration_ms', 'last_changed_at'):
                            job[key] = old.get(key)
        except (OSError, ValueError, TypeError, KeyError):
            pass

    def write(self, **updates):
        with self.lock:
            self.data.update(updates)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, name = tempfile.mkstemp(prefix='.transformer-', dir=self.path.parent)
            try:
                with os.fdopen(fd, 'w') as stream:
                    json.dump(self.data, stream, allow_nan=False)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(name, self.path)
            finally:
                if os.path.exists(name):
                    os.unlink(name)


class Runner:
    def __init__(self, config, settings, monitor):
        self.config, self.settings, self.monitor = config, settings, monitor
        self.lock = threading.Lock()

    def cycle(self, trigger='scheduled'):
        if not self.lock.acquire(blocking=False):
            return
        db = None
        started, clock = stamp(), time.monotonic()
        attempted = False
        stage = None
        stages = {}
        status, code, pending = 'FAILED', None, True
        counts = {}
        try:
            self.monitor.write(last_checked_at=started, last_trigger=trigger)
            db = connect(self.config)
            with writer_lock(self.config.state_root):
                silver, gold, published = work_plan(self.config, db, self.settings)
                if not silver and not gold:
                    with self.monitor.lock:
                        for job in self.monitor.data['jobs']:
                            job.update(status='SKIPPED', last_error=None)
                    self.monitor.write(status='SKIPPED' if published else 'PENDING', pending_work=not published,
                                       last_error=None, consecutive_failures=0, last_started_at=started, last_completed_at=stamp(),
                                       duration_ms=max(0, int((time.monotonic() - clock) * 1000)))
                    return
                attempted = True
                self.monitor.write(status='RUNNING', pending_work=True, last_started_at=started)
                if silver:
                    stage = 'silver'
                    stages[stage] = self.execute_stage(stage, lambda: _run(self.config, db, list(SOURCES), self.settings.transformation_version, False, None))
                    counts = {k: int(v) for k, v in stages[stage].items() if isinstance(v, int) and not isinstance(v, bool)}
                    if stages[stage]['status'] != 'COMPLETED':
                        status = stages[stage]['status']
                        code = 'SILVER_PROCESSING_INCOMPLETE'
                        return
                stage = 'gold'
                stages[stage] = self.execute_stage(stage, lambda: _run_gold(self.config, db, calculation_version=self.settings.calculation_version))
                status, pending = 'COMPLETED', False
        except LockBusy:
            status, code = 'PENDING', 'WRITER_LOCK_BUSY'
        except ProcessingError as error:
            code = error.code
            status = 'REVIEW_REQUIRED' if ('REVIEW' in code or code.startswith('RECOVERY_')) else 'FAILED'
        except Exception:
            code = 'DATABASE_OR_PROCESSING_ERROR'
        finally:
            try:
                if db is not None:
                    db.client.close()
                if attempted or code:
                    completed = stamp()
                    duration = max(0, int((time.monotonic() - clock) * 1000))
                    with self.monitor.lock:
                        data = self.monitor.data
                        failures = 0 if status == 'COMPLETED' else data['consecutive_failures'] + (status != 'PENDING')
                        if stage and code:
                            job = next(j for j in data['jobs'] if j['id'] == stage)
                            job.update(status=status, last_error=code, last_completed_at=completed)
                            job['consecutive_failures'] += 1
                        # No-work and lock contention never produce execution history.
                        if attempted or status == 'FAILED':
                            data['history'] = (data['history'] + [dict(execution_id=str(uuid.uuid4()), trigger=trigger,
                                started_at=started, completed_at=completed, status=status, duration_ms=duration,
                                sources=list(SOURCES), counts=counts, error_code=code)])[-50:]
                        updates = dict(status=status, pending_work=pending, last_error=code, consecutive_failures=failures)
                        if attempted:
                            updates.update(last_started_at=started, last_completed_at=completed, duration_ms=duration)
                        if status == 'COMPLETED':
                            updates['last_success_at'] = completed
                        self.monitor.write(**updates)
            finally:
                self.lock.release()

    def execute_stage(self, name, operation):
        started, clock = stamp(), time.monotonic()
        with self.monitor.lock:
            job = next(j for j in self.monitor.data['jobs'] if j['id'] == name)
            job.update(status='RUNNING', last_started_at=started, last_error=None)
            self.monitor.write()
        result = operation()
        with self.monitor.lock:
            job.update(status='SKIPPED' if result.get('action') == 'SKIPPED' else result['status'],
                       last_completed_at=stamp(), duration_ms=max(0, int((time.monotonic() - clock) * 1000)))
            if result['status'] == 'COMPLETED':
                job.update(last_success_at=stamp(), consecutive_failures=0)
                if result.get('action') != 'SKIPPED':
                    job['last_changed_at'] = stamp()
            self.monitor.write()
        return result


def healthcheck(path):
    try:
        if path.stat().st_size > 1024 * 1024:
            return False
        data = json.loads(path.read_text())
        age = (now() - datetime.fromisoformat(data['heartbeat_at'])).total_seconds()
        return (data['service'] == 'transformer' and data['schema_version'] == '1.0' and 0 <= age < 90
                and data['status'] != 'STOPPED' and (data['scheduler_running'] if data['enabled'] else data['status'] == 'DISABLED'))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def scheduler_alive(scheduler):
    """APScheduler state alone does not establish dispatcher thread liveness."""
    thread = getattr(scheduler, '_thread', None)
    return bool(scheduler.running and thread is not None and thread.is_alive())


@contextmanager
def scheduler_owner(root):
    """One scheduler owns monitoring; manual ETL retains its separate writer lock."""
    root.mkdir(parents=True, exist_ok=True)
    with (root / '.transformer-scheduler.lock').open('a') as owner:
        try:
            fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ProcessingError('SCHEDULER_ALREADY_RUNNING') from None
        try:
            yield
        finally:
            fcntl.flock(owner, fcntl.LOCK_UN)


def serve():
    try:
        settings, config = Settings.from_env(), Config.from_env()
    except Exception:
        print(json.dumps({'status': 'FAILED', 'error_code': 'INVALID_SCHEDULER_CONFIGURATION'}))
        return 1
    try:
        with scheduler_owner(settings.status_root):
            return serve_owned(settings, config)
    except ProcessingError as error:
        print(json.dumps({'status': 'FAILED', 'error_code': error.code}))
        return 1


def serve_owned(settings, config):
    monitor = Monitor(settings)
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    scheduler = BackgroundScheduler(timezone=ZoneInfo(settings.timezone), job_defaults={'coalesce': True, 'max_instances': 1, 'misfire_grace_time': 60})
    runner = Runner(config, settings, monitor)
    if settings.enabled:
        scheduler.add_job(runner.cycle, settings.trigger(), id='silver')
        scheduler.start(paused=True)
        monitor.write(scheduler_running=scheduler_alive(scheduler), heartbeat_at=stamp())
        if settings.startup:
            scheduler.add_job(runner.cycle, 'date', run_date=now(), args=['startup'], id='startup', misfire_grace_time=60)
        scheduler.resume()
    try:
        while not stop.is_set():
            running = scheduler_alive(scheduler) if settings.enabled else False
            job = scheduler.get_job('silver') if settings.enabled else None
            next_run = job.next_run_time.astimezone(timezone.utc).isoformat() if job and job.next_run_time else None
            with monitor.lock:
                monitor.data['jobs'][0]['next_run_at'] = next_run
                monitor.write(scheduler_running=running, heartbeat_at=stamp(), next_run_at=next_run)
            if settings.enabled and not running:
                return 1
            stop.wait(10)
    finally:
        if scheduler.running:
            scheduler.pause()
            # Keep heartbeat independent while a bounded active DB operation finishes.
            done = threading.Event()
            def drain():
                scheduler.shutdown(wait=True)
                done.set()
            thread = threading.Thread(target=drain)
            thread.start()
            while not done.wait(10):
                monitor.write(heartbeat_at=stamp())
            thread.join()
        monitor.write(scheduler_running=False, status='STOPPED', next_run_at=None)
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--healthcheck', action='store_true')
    args = parser.parse_args()
    raise SystemExit((0 if healthcheck(Path(os.getenv('SCHEDULER_STATUS_ROOT', '/data/scheduler-status')) / 'transformer.json') else 1) if args.healthcheck else serve())
