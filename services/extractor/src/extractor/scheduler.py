"""Bounded source queue around the existing immutable Bronze coordinator."""
from dataclasses import dataclass
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import signal
import tempfile
import threading
import time
import uuid
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from extractor.config import Settings
from extractor.services.extraction_coordinator import ExtractionCoordinator, SOURCES, timestamp, utc_now
from extractor.storage.bronze_storage import ConcurrentExecutionError


def boolean(env, key, default="true"):
    value = env.get(key, default).lower()
    if value not in ("true", "false"):
        raise ValueError("Invalid scheduler boolean")
    return value == "true"


@dataclass(frozen=True)
class SchedulerSettings:
    enabled: bool
    startup: bool
    timezone: str
    root: Path
    schedules: dict
    sources_enabled: dict

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        zone = env.get("SCHEDULER_TIMEZONE", "Europe/Madrid")
        ZoneInfo(zone)
        schedules = {s: env.get(f"EXTRACTOR_{s.upper()}_CRON", "0 8 * * *" if s == "huggingface" else "*/30 * * * *") for s in SOURCES}
        for cron in schedules.values():
            CronTrigger.from_crontab(cron, timezone=ZoneInfo(zone))
        return cls(boolean(env, "EXTRACTOR_SCHEDULER_ENABLED"), boolean(env, "EXTRACTOR_RUN_ON_STARTUP"), zone,
                   Path(env.get("SCHEDULER_STATUS_ROOT", "/data/scheduler-status")), schedules,
                   {s: boolean(env, f"EXTRACTOR_{s.upper()}_ENABLED") for s in SOURCES})


def execution_fields():
    return dict(last_started_at=None, last_completed_at=None, last_success_at=None, next_run_at=None,
                duration_ms=None, last_error=None, consecutive_failures=0)


class ExtractorScheduler:
    def __init__(self, config, coordinator, clock=utc_now):
        self.config, self.coordinator, self.clock = config, coordinator, clock
        self.scheduler = BackgroundScheduler(timezone=ZoneInfo(config.timezone))
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.pending = {}
        self.retry_after = 0
        self.worker = None
        self.status = dict(schema_version="1.0", service="extractor", enabled=config.enabled,
                           scheduler_running=False, timezone=config.timezone, heartbeat_at=None,
                           status="IDLE" if config.enabled else "DISABLED", pending_work=False,
                           jobs=[], history=[], **execution_fields())
        for source in SOURCES:
            enabled = config.enabled and config.sources_enabled[source]
            self.status["jobs"].append(dict(id=source, enabled=enabled, cron=config.schedules[source], dependent_on=None,
                                            status="IDLE" if enabled else "DISABLED", latest_source_at=None,
                                            last_changed_at=None, **execution_fields()))
        self.path = config.root / "extractor.json"
        self._restore()

    def _restore(self):
        try:
            if self.path.stat().st_size > 1024 * 1024:
                return
            old = json.loads(self.path.read_text())
            if old["schema_version"] != "1.0" or old["service"] != "extractor":
                return
            self.status["history"] = old["history"][-50:]
            for key in execution_fields():
                if key != "next_run_at":
                    self.status[key] = old.get(key)
            for job in self.status["jobs"]:
                prior = next((j for j in old["jobs"] if j["id"] == job["id"]), {})
                for key in (*execution_fields(), "latest_source_at", "last_changed_at"):
                    if key != "next_run_at" and key in prior:
                        job[key] = prior[key]
                # Restart retains pending/running work even when startup checks are disabled.
                if job["enabled"] and prior.get("status") in ("PENDING", "RUNNING"):
                    self.pending[job["id"]] = "retry"
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def enqueue(self, source, trigger="scheduled"):
        with self.lock:
            if not self.stop_event.is_set() and self.config.enabled and self.config.sources_enabled[source]:
                self.pending.setdefault(source, trigger)
                self.status["pending_work"] = True
                job = next(j for j in self.status["jobs"] if j["id"] == source)
                if job["status"] != "RUNNING":
                    job["status"] = "PENDING"

    def start(self):
        if self.config.enabled:
            for source in SOURCES:
                if self.config.sources_enabled[source]:
                    self.scheduler.add_job(self.enqueue, CronTrigger.from_crontab(self.config.schedules[source], timezone=ZoneInfo(self.config.timezone)),
                                           args=[source], id=source, coalesce=True, max_instances=1, misfire_grace_time=3600)
            self.scheduler.start()
            if self.config.startup:
                for source in SOURCES:
                    self.enqueue(source, "startup")
        self.heartbeat()

    def scheduler_alive(self):
        # APScheduler keeps RUNNING state if its background dispatcher dies.
        thread = getattr(self.scheduler, "_thread", None)
        return bool(self.scheduler.running and thread and thread.is_alive())

    def heartbeat(self):
        with self.lock:
            self.status["scheduler_running"] = self.scheduler_alive()
            self.status["heartbeat_at"] = timestamp(self.clock())
            self.status["pending_work"] = bool(self.pending)
            for job in self.status["jobs"]:
                scheduled = self.scheduler.get_job(job["id"])
                job["next_run_at"] = timestamp(scheduled.next_run_time.astimezone(timezone.utc)) if scheduled and scheduled.next_run_time else None
            times = [j["next_run_at"] for j in self.status["jobs"] if j["next_run_at"]]
            self.status["next_run_at"] = min(times) if times else None
            self.config.root.mkdir(parents=True, exist_ok=True)
            fd, name = tempfile.mkstemp(prefix=".extractor-", dir=self.config.root)
            try:
                with os.fdopen(fd, "w") as handle:
                    json.dump(self.status, handle, allow_nan=False)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(name, self.path)
                directory = os.open(self.config.root, os.O_RDONLY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            finally:
                Path(name).unlink(missing_ok=True)

    def dispatch(self):
        """One active worker; callbacks only enqueue, allowing heartbeat during HTTP."""
        with self.lock:
            if self.stop_event.is_set() or not self.pending or time.monotonic() < self.retry_after or (self.worker and self.worker.is_alive()):
                return
            due, self.pending = self.pending, {}
            self.worker = threading.Thread(target=self.execute, args=(due,), name="extractor-worker")
            self.worker.start()

    def execute(self, due):
        started = timestamp(self.clock())
        timer = time.monotonic()
        with self.lock:
            self.status.update(status="RUNNING", last_started_at=started)
            for job in self.status["jobs"]:
                if job["id"] in due:
                    job.update(status="RUNNING", last_started_at=started)
        self.heartbeat()
        try:
            manifest = self.coordinator.run(list(due))
        except ConcurrentExecutionError:
            with self.lock:
                for source in due:
                    self.pending.setdefault(source, "retry")
                self.retry_after = time.monotonic() + 10
                self.status.update(status="PENDING", pending_work=True, last_error="BRONZE_LOCK_BUSY")
                for job in self.status["jobs"]:
                    if job["id"] in due:
                        job.update(status="PENDING", last_error="BRONZE_LOCK_BUSY")
            self.heartbeat()
            return
        except Exception:
            manifest = dict(batch_id=str(uuid.uuid4()), status="FAILED", source_results=[dict(source=s, status="FAILED") for s in due])
        completed = timestamp(self.clock())
        duration = max(0, int((time.monotonic() - timer) * 1000))
        results = manifest["source_results"]
        overall = manifest["status"]
        if overall == "COMPLETED" and all(r["status"] == "UNCHANGED" for r in results):
            overall = "UNCHANGED"
        error = "EXTRACTION_FAILED" if overall in ("FAILED", "PARTIAL") else None
        with self.lock:
            self.status.update(status=overall, last_completed_at=completed, duration_ms=duration, last_error=error,
                               consecutive_failures=(self.status["consecutive_failures"] or 0) + 1 if error else 0)
            if not error:
                self.status["last_success_at"] = completed
            for result in results:
                job = next(j for j in self.status["jobs"] if j["id"] == result["source"])
                failed = result["status"] == "FAILED"
                job.update(status=result["status"], last_completed_at=completed, duration_ms=duration,
                           last_error="SOURCE_EXTRACTION_FAILED" if failed else None,
                           consecutive_failures=(job["consecutive_failures"] or 0) + 1 if failed else 0)
                if not failed:
                    job["last_success_at"] = completed
                    if result["status"] == "COMPLETED":
                        job["last_changed_at"] = completed
                    try:
                        metadata = json.loads(self.coordinator.storage.safe_path(result["metadata_path"]).read_text())
                        job["latest_source_at"] = metadata.get("source_date_max")
                    except (OSError, ValueError, KeyError, AttributeError):
                        pass
                if job["id"] in self.pending:
                    job["status"] = "PENDING"
            self.status["history"].append(dict(execution_id=manifest["batch_id"], trigger="startup" if "startup" in due.values() else "retry" if "retry" in due.values() else "scheduled",
                                               started_at=started, completed_at=completed, status=overall, duration_ms=duration,
                                               sources=list(due), counts={s.lower(): sum(r["status"] == s for r in results) for s in ("COMPLETED", "UNCHANGED", "FAILED")}, error_code=error))
            self.status["history"] = self.status["history"][-50:]
        self.heartbeat()

    def request_stop(self, *_):
        self.stop_event.set()

    def shutdown(self):
        self.stop_event.set()
        if self.scheduler.running:
            self.scheduler.pause()
        while self.worker and self.worker.is_alive():
            self.worker.join(timeout=1)
            self.heartbeat()
        if self.scheduler.running:
            self.scheduler.shutdown(wait=True)
        self.status["status"] = "STOPPED"
        self.heartbeat()

    def run(self):
        self.config.root.mkdir(parents=True, exist_ok=True)
        # Separate lock protects the one monitoring writer; manual extraction uses Bronze lock.
        with (self.config.root / ".extractor-scheduler.lock").open("a") as owner:
            try:
                fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ConcurrentExecutionError() from None
            previous = {sig: signal.signal(sig, self.request_stop) for sig in (signal.SIGTERM, signal.SIGINT)}
            try:
                self.start()
                last_heartbeat = time.monotonic()
                while not self.stop_event.wait(1):
                    if self.config.enabled and not self.scheduler_alive():
                        raise RuntimeError("Scheduler stopped unexpectedly")
                    self.dispatch()
                    if time.monotonic() - last_heartbeat >= 10:
                        self.heartbeat()
                        last_heartbeat = time.monotonic()
            finally:
                self.shutdown()
                for sig, handler in previous.items():
                    signal.signal(sig, handler)
        return 0


def healthcheck(root=None, now=None):
    try:
        path = Path(root or os.environ.get("SCHEDULER_STATUS_ROOT", "/data/scheduler-status")) / "extractor.json"
        if path.stat().st_size > 1024 * 1024:
            return 1
        status = json.loads(path.read_text())
        age = ((now or utc_now()) - datetime.fromisoformat(status["heartbeat_at"])).total_seconds()
        alive = status["scheduler_running"] if status["enabled"] else status["status"] == "DISABLED"
        return 0 if status["schema_version"] == "1.0" and status["service"] == "extractor" and alive and 0 <= age <= 90 else 1
    except (OSError, ValueError, TypeError, KeyError):
        return 1


def run_scheduler():
    return ExtractorScheduler(SchedulerSettings.from_env(), ExtractionCoordinator(Settings.from_env())).run()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--healthcheck", action="store_true", required=True)
    parser.parse_args()
    raise SystemExit(healthcheck())
