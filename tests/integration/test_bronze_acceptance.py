"""End-to-end offline acceptance over real coordinator/storage and mock HTTP."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import httpx
import jsonschema
import pytest

from extractor.config import Settings
from extractor.services.extraction_coordinator import ExtractionCoordinator
from extractor.storage.bronze_storage import BronzeStorage

SOURCE_HOSTS = {'huggingface.co': 'huggingface', 'data.sec.gov': 'sec',
                'nvidianews.nvidia.com': 'nvidia'}


def run_batch(root, payloads, *, sources=None, handler=None, settings=None, sleep=None):
    def respond(request):
        source = SOURCE_HOSTS[request.url.host]
        return httpx.Response(200, content=payloads[source], request=request)
    with httpx.Client(transport=httpx.MockTransport(handler or respond), follow_redirects=True) as client:
        return ExtractionCoordinator(
            settings or Settings(bronze_root=root, max_retries=0),
            client=client, sleep=sleep or (lambda _: None),
        ).run(sources=sources or ['huggingface', 'nvidia'])


def assert_contract(manifest, root, schemas):
    validator = jsonschema.Draft202012Validator(schemas['batch-manifest'], format_checker=jsonschema.FormatChecker())
    validator.validate(manifest)
    final = root / '_manifests' / (manifest['batch_id'] + '.json')
    assert json.loads(final.read_text()) == manifest
    assert [r['source'] for r in manifest['source_results']] == manifest['requested_sources']
    failures = sum(r['status'] == 'FAILED' for r in manifest['source_results'])
    expected = 'FAILED' if failures == len(manifest['source_results']) else 'PARTIAL' if failures else 'COMPLETED'
    assert manifest['status'] == expected
    for result in manifest['source_results']:
        if result['status'] == 'FAILED':
            continue
        raw = root / result['file_path']
        metadata = json.loads((root / result['metadata_path']).read_text())
        jsonschema.Draft202012Validator(schemas['extraction-metadata'], format_checker=jsonschema.FormatChecker()).validate(metadata)
        assert raw.is_file()
        assert raw.resolve().is_relative_to(root.resolve())
        assert metadata['file_path'] == result['file_path']
        assert metadata['sha256'] == hashlib.sha256(raw.read_bytes()).hexdigest()
        assert metadata['file_size_bytes'] == raw.stat().st_size
        assert metadata['record_count'] == result['record_count']
        assert metadata['source'] == result['source']
        assert metadata['extracted_at'].endswith('Z')


def test_parquet_xml_original_bytes_metadata_and_schema(tmp_path, payloads, schemas):
    root = tmp_path / 'bronze'
    manifest = run_batch(root, payloads)
    assert manifest['status'] == 'COMPLETED'
    assert_contract(manifest, root, schemas)
    for result in manifest['source_results']:
        assert (root / result['file_path']).read_bytes() == payloads[result['source']]
        assert result['record_count'] == 2
        metadata = json.loads((root / result['metadata_path']).read_text())
        assert metadata['source_date_min'].startswith('2024-01-02')
        assert metadata['source_date_max'].startswith('2024-01-03')
        assert metadata['status'] == 'COMPLETED'


def test_repeat_reuses_snapshots_but_preserves_execution_history(tmp_path, payloads, schemas):
    root = tmp_path / 'bronze'
    first = run_batch(root, payloads)
    before = {p: p.read_bytes() for p in root.rglob('*') if p.is_file() and '_manifests' not in p.parts}
    second = run_batch(root, payloads)
    assert first['batch_id'] != second['batch_id']
    assert second['status'] == 'COMPLETED'
    assert_contract(second, root, schemas)
    for old, new in zip(first['source_results'], second['source_results']):
        assert new['status'] == 'UNCHANGED'
        assert (new['file_path'], new['metadata_path']) == (old['file_path'], old['metadata_path'])
        assert json.loads((root / new['metadata_path']).read_text())['batch_id'] == first['batch_id']
    assert len(list((root / '_manifests').glob('*.json'))) == 2
    for path, content in before.items():
        assert path.read_bytes() == content


@pytest.mark.parametrize('bad_source', ['huggingface', 'nvidia'])
@pytest.mark.parametrize('content', [b'not a file', b'<html><body>temporarily unavailable</body></html>'])
def test_invalid_or_html_200_isolated_failure(tmp_path, payloads, schemas, bad_source, content):
    root = tmp_path / 'bronze'
    payloads[bad_source] = content
    manifest = run_batch(root, payloads)
    assert manifest['status'] == 'PARTIAL'
    assert_contract(manifest, root, schemas)
    failed = next(r for r in manifest['source_results'] if r['source'] == bad_source)
    assert failed['status'] == 'FAILED'
    assert failed['file_path'] is None
    assert failed['error']


def test_missing_sec_identification_does_not_make_sec_request(tmp_path, payloads, schemas):
    seen = []
    def handler(request):
        seen.append(request.url.host)
        assert request.url.host != 'data.sec.gov'
        return httpx.Response(200, content=payloads[SOURCE_HOSTS[request.url.host]])
    root = tmp_path / 'bronze'
    manifest = run_batch(root, payloads, sources=['sec', 'huggingface', 'nvidia'], handler=handler)
    assert manifest['status'] == 'PARTIAL'
    assert seen == ['huggingface.co', 'nvidianews.nvidia.com']
    assert manifest['source_results'][0]['status'] == 'FAILED'
    assert_contract(manifest, root, schemas)


@pytest.mark.parametrize('status', [403, 404, 500, 503])
def test_http_errors_publish_failed_manifest_not_snapshot(tmp_path, payloads, schemas, status):
    root = tmp_path / 'bronze'
    manifest = run_batch(root, payloads, sources=['nvidia'], handler=lambda r: httpx.Response(status, content=b'secret body'))
    assert manifest['status'] == 'FAILED'
    assert manifest['source_results'][0]['http_status'] == status
    assert 'secret body' not in json.dumps(manifest)
    assert_contract(manifest, root, schemas)
    assert not list(root.rglob('*.xml'))


def test_retry_after_then_success(tmp_path, payloads):
    attempts, delays = [], []
    def handler(request):
        attempts.append(request)
        if len(attempts) == 1:
            return httpx.Response(429, headers={'Retry-After': '2'})
        return httpx.Response(200, content=payloads['nvidia'])
    root = tmp_path / 'bronze'
    manifest = run_batch(root, payloads, sources=['nvidia'], handler=handler,
                         settings=Settings(bronze_root=root, max_retries=2), sleep=delays.append)
    assert manifest['status'] == 'COMPLETED'
    assert len(attempts) == 2
    assert any(delay >= 2 for delay in delays)


def test_timeout_retries_exhausted_and_errors_sanitized(tmp_path, payloads, schemas):
    attempts, delays = [], []
    def handler(request):
        attempts.append(request)
        raise httpx.ConnectTimeout('signed token=TOP_SECRET user@fixture.invalid', request=request)
    root = tmp_path / 'bronze'
    manifest = run_batch(root, payloads, sources=['nvidia'], handler=handler,
                         settings=Settings(bronze_root=root, max_retries=2), sleep=delays.append)
    assert len(attempts) == 3
    assert len(delays) == 2
    assert delays[1] >= delays[0]
    assert manifest['status'] == 'FAILED'
    assert 'TOP_SECRET' not in json.dumps(manifest)
    assert 'fixture.invalid' not in json.dumps(manifest)
    assert_contract(manifest, root, schemas)


def test_corrupt_previous_snapshot_never_reused_or_overwritten(tmp_path, payloads, schemas):
    root = tmp_path / 'bronze'
    first = run_batch(root, payloads, sources=['nvidia'])
    old = root / first['source_results'][0]['file_path']
    old.write_bytes(b'externally corrupted')
    second = run_batch(root, payloads, sources=['nvidia'])
    assert second['source_results'][0]['status'] == 'COMPLETED'
    assert second['source_results'][0]['file_path'] != first['source_results'][0]['file_path']
    assert old.read_bytes() == b'externally corrupted'
    assert_contract(second, root, schemas)


def test_overlapping_run_rejected_before_network(tmp_path, payloads):
    root = tmp_path / 'bronze'
    def handler(request):
        pytest.fail('overlapping run performed network activity')
    with BronzeStorage(root).execution_lock():
        with pytest.raises(Exception) as error:
            run_batch(root, payloads, sources=['nvidia'], handler=handler)
    assert 'Concurrent' in type(error.value).__name__ or 'lock' in str(error.value).lower()
    assert not list(root.rglob('*.xml'))
    assert not list((root / '_manifests').glob('*.json'))


def test_interrupted_publication_cannot_publish_success_manifest(tmp_path, payloads, monkeypatch):
    root = tmp_path / 'bronze'
    original = BronzeStorage.publish_json
    def interrupted(self, document, relative):
        if str(relative).endswith('.metadata.json'):
            raise KeyboardInterrupt('simulated stop before metadata publication')
        return original(self, document, relative)
    monkeypatch.setattr(BronzeStorage, 'publish_json', interrupted)
    with pytest.raises(KeyboardInterrupt):
        run_batch(root, payloads, sources=['nvidia'])
    assert not list((root / '_manifests').glob('*.json'))
    # OS lock must be released even though the batch has no final manifest.
    with BronzeStorage(root).execution_lock():
        pass


def test_download_limit_prevents_publication(tmp_path, payloads, schemas):
    root = tmp_path / 'bronze'
    manifest = run_batch(root, payloads, sources=['nvidia'], settings=Settings(bronze_root=root, max_download_bytes=10))
    assert manifest['status'] == 'FAILED'
    assert_contract(manifest, root, schemas)
    assert not list(root.rglob('*.xml'))


@pytest.fixture
def offline_sec_identity(monkeypatch):
    # Reserved fixture contact is enabled ONLY with this file's MockTransport.
    # No real/invented person or deliverable contact is used or contacted.
    import extractor.sources.sec as sec
    import extractor.services.extraction_coordinator as coordinator
    monkeypatch.setattr(sec, 'validate_sec_user_agent', lambda value: value)
    if hasattr(coordinator, 'validate_sec_user_agent'):
        monkeypatch.setattr(coordinator, 'validate_sec_user_agent', lambda value: value)
    return 'Offline Fixture test@fixture.invalid'


def test_all_three_formats_complete_with_original_json(tmp_path, payloads, schemas, offline_sec_identity):
    root = tmp_path / 'bronze'
    manifest = run_batch(root, payloads, sources=['huggingface', 'sec', 'nvidia'],
                         settings=Settings(bronze_root=root, sec_user_agent=offline_sec_identity, max_retries=0))
    assert manifest['status'] == 'COMPLETED'
    assert_contract(manifest, root, schemas)
    assert len(manifest['source_results']) == 3
    for result in manifest['source_results']:
        assert (root / result['file_path']).read_bytes() == payloads[result['source']]
        assert result['status'] == 'COMPLETED'
    assert 'fixture.invalid' not in json.dumps(manifest)
    for sidecar in root.rglob('*.metadata.json'):
        assert offline_sec_identity not in sidecar.read_text()


@pytest.mark.parametrize('bad_json', [b'{', b'<html>service unavailable</html>',
    b'{"cik": 42, "filings": {"recent": {}}}',
    b'{"cik": 1045810, "filings": {"recent": {}}}'])
def test_invalid_sec_json_is_a_source_failure(tmp_path, payloads, schemas, offline_sec_identity, bad_json):
    root = tmp_path / 'bronze'
    payloads['sec'] = bad_json
    manifest = run_batch(root, payloads, sources=['sec', 'nvidia'],
                         settings=Settings(bronze_root=root, sec_user_agent=offline_sec_identity, max_retries=0))
    assert manifest['status'] == 'PARTIAL'
    assert manifest['source_results'][0]['status'] == 'FAILED'
    assert_contract(manifest, root, schemas)


@pytest.mark.parametrize('identity', ['', 'not-an-email', 'Project test@example.com',
    'Project test@fixture.invalid', 'Your Organization your-email@example.com',
    'Project contact@fixture.test\r\nAuthorization: secret',
    'Your Company you@yourdomain.com', 'Project bad..contact@fixture.net',
    'Project contact@bad-.net', 'Project contact@-bad.net'])
def test_invalid_sec_identification_rejected_without_network(tmp_path, payloads, schemas, identity):
    root = tmp_path / 'bronze'
    def no_network(request):
        pytest.fail('invalid SEC identity reached network transport')
    manifest = run_batch(root, payloads, sources=['sec'], handler=no_network,
                         settings=Settings(bronze_root=root, sec_user_agent=identity, max_retries=0))
    assert manifest['status'] == 'FAILED'
    assert_contract(manifest, root, schemas)
    assert 'Authorization:' not in json.dumps(manifest)


def test_unsafe_xml_entity_rejected(tmp_path, payloads, schemas):
    root = tmp_path / 'bronze'
    payloads['nvidia'] = b'''<!DOCTYPE rss [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>
<rss version="2.0"><channel><title>&xxe;</title></channel></rss>'''
    manifest = run_batch(root, payloads, sources=['nvidia'])
    assert manifest['status'] == 'FAILED'
    assert_contract(manifest, root, schemas)
    assert not list(root.rglob('*.xml'))


def test_retry_after_above_budget_does_not_retry_early(tmp_path, payloads):
    root = tmp_path / 'bronze'
    attempts, delays = [], []
    def handler(request):
        attempts.append(request)
        return httpx.Response(429, headers={'Retry-After': '300'})
    manifest = run_batch(root, payloads, sources=['nvidia'], handler=handler,
                         settings=Settings(bronze_root=root, max_retries=2, max_retry_delay=10), sleep=delays.append)
    assert manifest['status'] == 'FAILED'
    assert len(attempts) == 1
    assert not delays


def test_symlink_partition_cannot_escape_bronze(tmp_path, payloads):
    root, outside = tmp_path / 'bronze', tmp_path / 'outside'
    root.mkdir()
    outside.mkdir()
    (root / 'nvidia').symlink_to(outside, target_is_directory=True)
    try:
        manifest = run_batch(root, payloads, sources=['nvidia'])
    except (OSError, ValueError):
        pass
    else:
        assert manifest['status'] == 'FAILED'
    assert not list(outside.rglob('*'))


def test_corrupt_metadata_not_reused(tmp_path, payloads, schemas):
    root = tmp_path / 'bronze'
    first = run_batch(root, payloads, sources=['nvidia'])
    old = first['source_results'][0]
    path = root / old['metadata_path']
    data = json.loads(path.read_text())
    data['source'] = 'sec'
    path.write_text(json.dumps(data))
    second = run_batch(root, payloads, sources=['nvidia'])
    assert second['source_results'][0]['status'] == 'COMPLETED'
    assert second['source_results'][0]['metadata_path'] != old['metadata_path']
    assert json.loads(path.read_text())['source'] == 'sec'
    assert_contract(second, root, schemas)


def test_manifest_published_only_after_raw_and_sidecars_exist(tmp_path, payloads, schemas, monkeypatch):
    root = tmp_path / 'bronze'
    original = BronzeStorage.publish_json
    observed = []
    def observing(self, document, relative):
        target = self.safe_path(relative)
        assert not target.exists(), 'publication must never overwrite completed files'
        if str(relative).startswith('_manifests/'):
            for result in document['source_results']:
                if result['status'] != 'FAILED':
                    assert (root / result['file_path']).is_file()
                    assert (root / result['metadata_path']).is_file()
            observed.append(document['batch_id'])
        output = original(self, document, relative)
        assert json.loads(target.read_text()) == document
        return output
    monkeypatch.setattr(BronzeStorage, 'publish_json', observing)
    manifest = run_batch(root, payloads)
    assert observed == [manifest['batch_id']]
    assert_contract(manifest, root, schemas)


def test_atomic_publication_refuses_overwrite(tmp_path):
    storage = BronzeStorage(tmp_path / 'bronze')
    with storage.temporary_file() as first:
        first.write_bytes(b'original')
        storage.publish_file(first, 'nvidia/immutable.xml')
    with storage.temporary_file() as second:
        second.write_bytes(b'new')
        with pytest.raises(FileExistsError):
            storage.publish_file(second, 'nvidia/immutable.xml')
    assert (storage.root / 'nvidia/immutable.xml').read_bytes() == b'original'


def test_https_redirect_preserves_bytes_without_recording_signed_url(tmp_path, payloads, schemas):
    root = tmp_path / 'bronze'
    seen = []
    def handler(request):
        seen.append(str(request.url))
        if request.url.host == 'huggingface.co':
            return httpx.Response(302, headers={'Location': 'https://cdn.fixture.invalid/data?signature=TOP_SECRET'})
        return httpx.Response(200, content=payloads['huggingface'])
    manifest = run_batch(root, payloads, sources=['huggingface'], handler=handler)
    assert manifest['status'] == 'COMPLETED'
    assert len(seen) == 2
    assert_contract(manifest, root, schemas)
    for path in root.rglob('*.json'):
        assert 'TOP_SECRET' not in path.read_text()


def test_http_redirect_downgrade_rejected(tmp_path, payloads, schemas):
    root = tmp_path / 'bronze'
    seen = []
    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(302, headers={'Location': 'http://fixture.invalid/data'})
    manifest = run_batch(root, payloads, sources=['huggingface'], handler=handler)
    assert manifest['status'] == 'FAILED'
    assert len(seen) == 1
    assert_contract(manifest, root, schemas)


@pytest.mark.parametrize(('field', 'invalid'), [('validation', 'corrupted validation object'), ('extracted_at', '2024-01-02Z')])
def test_schema_invalid_existing_metadata_not_reused(tmp_path, payloads, schemas, field, invalid):
    root = tmp_path / 'bronze'
    first = run_batch(root, payloads, sources=['nvidia'])
    old = first['source_results'][0]
    path = root / old['metadata_path']
    data = json.loads(path.read_text())
    data[field] = invalid
    path.write_text(json.dumps(data))
    second = run_batch(root, payloads, sources=['nvidia'])
    assert second['source_results'][0]['status'] == 'COMPLETED'
    assert second['source_results'][0]['metadata_path'] != old['metadata_path']
    assert_contract(second, root, schemas)
