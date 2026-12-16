"""Deterministic scheduling tests; all source traffic uses an offline transport."""
from datetime import datetime, timedelta, timezone
import json
import threading
from dataclasses import replace

import httpx
import pytest
from apscheduler.triggers.cron import CronTrigger
from zoneinfo import ZoneInfo

from extractor.scheduler import ExtractorScheduler, SchedulerSettings, healthcheck
from extractor.config import Settings
from extractor.services.extraction_coordinator import ExtractionCoordinator
from test_extractor import XML


@pytest.fixture
def runtime(tmp_path):
    config = SchedulerSettings.from_env({"SCHEDULER_STATUS_ROOT": str(tmp_path / "status")})
    with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=XML))) as client:
        yield ExtractorScheduler(config, ExtractionCoordinator(Settings(bronze_root=tmp_path / "bronze", max_retries=0), client=client))


def test_registration_startup_and_coalescing(runtime):
    runtime.start()
    try:
        assert set(runtime.pending) == {"huggingface", "sec", "nvidia"}
        assert all(v == "startup" for v in runtime.pending.values())
        for job in runtime.scheduler.get_jobs():
            assert job.coalesce and job.max_instances == 1 and job.misfire_grace_time == 3600
            assert str(job.trigger.timezone) == "Europe/Madrid"
        for _ in range(500):
            runtime.enqueue("nvidia")
        assert len(runtime.pending) == 3
        assert healthcheck(runtime.config.root) == 0
    finally:
        runtime.shutdown()
    assert healthcheck(runtime.config.root) == 1


@pytest.mark.parametrize("env", [{"EXTRACTOR_SEC_CRON": "bad"}, {"EXTRACTOR_SEC_CRON": "61 * * * *"}, {"SCHEDULER_TIMEZONE": "Invalid/Zone"}, {"EXTRACTOR_SEC_ENABLED": "yes"}])
def test_invalid_configuration(env):
    with pytest.raises((ValueError, KeyError)):
        SchedulerSettings.from_env(env)


def test_custom_cron_and_dst():
    config = SchedulerSettings.from_env({"EXTRACTOR_SEC_CRON": "15 9 * * mon"})
    assert config.schedules["sec"] == "15 9 * * mon"
    trigger = CronTrigger.from_crontab("0 8 * * *", timezone=ZoneInfo(config.timezone))
    before = trigger.get_next_fire_time(None, datetime(2026, 3, 28, tzinfo=timezone.utc))
    after = trigger.get_next_fire_time(before, before + timedelta(seconds=1))
    assert before.hour == after.hour == 8
    assert before.utcoffset() != after.utcoffset()


def test_changed_unchanged_and_freshness(runtime):
    runtime.execute({"nvidia": "startup"})
    first = next(j for j in runtime.status["jobs"] if j["id"] == "nvidia").copy()
    assert runtime.status["status"] == "COMPLETED"
    runtime.execute({"nvidia": "scheduled"})
    assert runtime.status["status"] == "UNCHANGED"
    job = next(j for j in runtime.status["jobs"] if j["id"] == "nvidia")
    assert job["latest_source_at"] == "2026-12-14T10:00:00Z"
    assert job["last_changed_at"] == first["last_changed_at"]
    assert len(list(runtime.coordinator.settings.bronze_root.rglob("*.xml"))) == 1
    assert len(runtime.status["history"]) == 2


def test_partial_failure_isolation_and_sanitized_errors(runtime):
    runtime.execute({"sec": "scheduled", "nvidia": "scheduled"})
    assert runtime.status["status"] == "PARTIAL"
    assert runtime.status["history"][-1]["counts"] == {"completed": 1, "unchanged": 0, "failed": 1}
    assert runtime.status["last_error"] == "EXTRACTION_FAILED"
    assert "User-Agent" not in json.dumps(runtime.status)


def test_manual_lock_retains_pending_without_history(runtime):
    runtime.enqueue("nvidia")
    with runtime.coordinator.storage.execution_lock():
        runtime.dispatch()
        runtime.worker.join(3)
    assert runtime.pending == {"nvidia": "retry"}
    assert runtime.status["status"] == "PENDING"
    assert not runtime.status["history"]
    runtime.retry_after = 0
    runtime.dispatch()
    runtime.worker.join(3)
    assert runtime.status["status"] == "COMPLETED"
    assert runtime.status["history"][-1]["trigger"] == "retry"


def test_sources_due_during_active_run_retained_and_heartbeat_independent(runtime):
    entered, finish = threading.Event(), threading.Event()
    original = runtime.coordinator.run
    def blocked(sources):
        entered.set()
        assert finish.wait(3)
        return original(sources)
    runtime.coordinator.run = blocked
    runtime.enqueue("nvidia")
    runtime.dispatch()
    assert entered.wait(1)
    worker = runtime.worker
    runtime.enqueue("nvidia")
    runtime.enqueue("sec")
    runtime.dispatch()
    assert runtime.worker is worker
    runtime.heartbeat()
    assert json.loads(runtime.path.read_text())["status"] == "RUNNING"
    finish.set()
    worker.join(3)
    assert set(runtime.pending) == {"nvidia", "sec"}


def test_disabled_source_and_no_startup(runtime):
    runtime.config = replace(runtime.config, startup=False, sources_enabled={"huggingface": False, "sec": False, "nvidia": True})
    runtime.start()
    try:
        assert [j.id for j in runtime.scheduler.get_jobs()] == ["nvidia"]
        assert not runtime.pending
        runtime.enqueue("sec")
        assert not runtime.pending
    finally:
        runtime.shutdown()


def test_disabled_service_live_health(tmp_path):
    config = SchedulerSettings.from_env({"SCHEDULER_STATUS_ROOT": str(tmp_path), "EXTRACTOR_SCHEDULER_ENABLED": "false"})
    runtime = ExtractorScheduler(config, None)
    runtime.start()
    assert not runtime.pending and not runtime.scheduler.running
    assert healthcheck(tmp_path) == 0
    runtime.shutdown()
    assert healthcheck(tmp_path) == 1


def test_stale_health(runtime):
    runtime.start()
    try:
        assert healthcheck(runtime.config.root, datetime.now(timezone.utc) + timedelta(seconds=100)) == 1
        runtime.status["status"] = "FAILED"
        runtime.heartbeat()
        assert healthcheck(runtime.config.root) == 0
    finally:
        runtime.shutdown()


def test_restart_history_pending_and_bounded_storage(runtime):
    runtime.execute({"nvidia": "scheduled"})
    runtime.status["history"] *= 60
    runtime.execute({"nvidia": "scheduled"})
    runtime.enqueue("sec")
    runtime.heartbeat()
    restored = ExtractorScheduler(replace(runtime.config, startup=False), runtime.coordinator)
    assert len(restored.status["history"]) == 50
    assert restored.status["last_success_at"]
    assert restored.pending == {"sec": "retry"}
    assert restored.status["heartbeat_at"] is None
    assert runtime.path.stat().st_size < 1024 * 1024


def test_shutdown_finishes_active_work(runtime):
    runtime.enqueue("nvidia")
    runtime.dispatch()
    runtime.request_stop()
    runtime.shutdown()
    assert not runtime.worker.is_alive()
    assert runtime.status["status"] == "STOPPED"
    assert runtime.status["last_success_at"]


def test_temporary_http_failure_recovery(runtime):
    runtime.coordinator.client = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(503)))
    runtime.execute({"nvidia": "scheduled"})
    assert runtime.status["consecutive_failures"] == 1
    runtime.coordinator.client.close()
    with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=XML))) as client:
        runtime.coordinator.client = client
        runtime.execute({"nvidia": "scheduled"})
    assert runtime.status["consecutive_failures"] == 0
    assert runtime.status["last_error"] is None
