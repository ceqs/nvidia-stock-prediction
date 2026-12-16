"""Independent scheduler/HTTP/storage acceptance; every request uses MockTransport."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import time

import httpx

from extractor.config import Settings
from extractor.scheduler import ExtractorScheduler, SchedulerSettings, healthcheck
from extractor.services.extraction_coordinator import ExtractionCoordinator


def make_scheduler(tmp_path, payloads, handler=None):
    def respond(request):
        source = 'huggingface' if request.url.host == 'huggingface.co' else 'nvidia'
        return httpx.Response(200, content=payloads[source])
    client = httpx.Client(transport=httpx.MockTransport(handler or respond))
    config = SchedulerSettings.from_env({'SCHEDULER_STATUS_ROOT': str(tmp_path / 'status'),
        'EXTRACTOR_SEC_ENABLED': 'false', 'EXTRACTOR_RUN_ON_STARTUP': 'false'})
    coordinator = ExtractionCoordinator(Settings(bronze_root=tmp_path / 'bronze', max_retries=0), client=client)
    return ExtractorScheduler(config, coordinator), client


def hashes(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file() and '_manifests' not in p.parts and not p.name.startswith('.')}


def test_real_scheduler_callbacks_publish_immutable_unchanged_snapshots(tmp_path, payloads):
    runner, client = make_scheduler(tmp_path, payloads)
    try:
        runner.start()
        for source in ('huggingface', 'nvidia'):
            runner.scheduler.reschedule_job(source, trigger='interval', seconds=.1)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            runner.dispatch()
            if len(runner.status['history']) >= 2:
                break
            time.sleep(.02)
        runner.shutdown()
        assert len(runner.status['history']) >= 2
        assert all(row['trigger'] == 'scheduled' for row in runner.status['history'])
        assert runner.status['history'][0]['status'] == 'COMPLETED'
        assert runner.status['history'][-1]['status'] == 'UNCHANGED'
        assert len(list((tmp_path / 'bronze').rglob('*.metadata.json'))) == 2
        for path in (tmp_path / 'bronze').rglob('*.metadata.json'):
            metadata = json.loads(path.read_text())
            assert (tmp_path / 'bronze' / metadata['file_path']).read_bytes() == payloads[metadata['source']]
    finally:
        if runner.scheduler.running:
            runner.shutdown()
        client.close()


def test_partial_provider_failure_recovers_and_retains_prior_success(tmp_path, payloads):
    unavailable = True
    def respond(request):
        source = 'huggingface' if request.url.host == 'huggingface.co' else 'nvidia'
        return httpx.Response(503 if unavailable and source == 'nvidia' else 200, content=payloads[source])
    runner, client = make_scheduler(tmp_path, payloads, respond)
    try:
        runner.start()
        runner.execute({'huggingface': 'scheduled', 'nvidia': 'scheduled'})
        runner.heartbeat()
        assert runner.status['status'] == 'PARTIAL'
        assert healthcheck(tmp_path / 'status') == 0
        before = hashes(tmp_path / 'bronze')
        unavailable = False
        runner.execute({'huggingface': 'scheduled', 'nvidia': 'scheduled'})
        runner.heartbeat()
        assert runner.status['status'] == 'COMPLETED'
        assert runner.status['consecutive_failures'] == 0
        assert all(hashes(tmp_path / 'bronze')[key] == value for key, value in before.items())
        assert [x['status'] for x in runner.status['history']] == ['PARTIAL', 'COMPLETED']
        success = runner.status['last_success_at']
        runner.shutdown()
        restored, other_client = make_scheduler(tmp_path, payloads)
        try:
            assert restored.status['last_success_at'] == success
            assert len(restored.status['history']) == 2
            assert restored.status['heartbeat_at'] is None
        finally:
            other_client.close()
    finally:
        if runner.scheduler.running:
            runner.shutdown()
        client.close()


def test_manual_lock_retains_sources_and_retries_without_manifest_loss(tmp_path, payloads):
    runner, client = make_scheduler(tmp_path, payloads)
    try:
        runner.start()
        with runner.coordinator.storage.execution_lock():
            runner.execute({'huggingface': 'scheduled', 'nvidia': 'scheduled'})
        assert set(runner.pending) == {'huggingface', 'nvidia'}
        assert runner.status['status'] == 'PENDING'
        assert not list((tmp_path / 'bronze').glob('_manifests/*.json'))
        runner.retry_after = 0
        runner.dispatch()
        runner.worker.join(timeout=10)
        assert not runner.worker.is_alive()
        assert runner.status['status'] == 'COMPLETED'
        assert runner.status['history'][0]['trigger'] == 'retry'
        runner.heartbeat()
        assert healthcheck(tmp_path / 'status', datetime.now(timezone.utc) + timedelta(seconds=100)) == 1
    finally:
        runner.shutdown()
        client.close()
