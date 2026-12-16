"""Opt-in real container test with synthetic, entirely offline provider data."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import uuid

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(os.environ.get('RUN_DOCKER_TESTS') != '1',
                                reason='set RUN_DOCKER_TESTS=1 after building extractor image')
XML = b'''<?xml version="1.0"?><rss version="2.0"><channel><title>Offline QA</title>
<link>https://fixture.invalid</link><description>Synthetic</description><item>
<title>Persist original bytes</title><link>https://fixture.invalid/1</link><guid>1</guid>
<pubDate>Tue, 02 Jan 2024 12:00:00 GMT</pubDate></item></channel></rss>'''


def test_original_snapshot_survives_removed_container_and_is_reused(tmp_path):
    root = tmp_path / 'bronze'
    root.mkdir()
    program = f'''import json
from pathlib import Path
import httpx
from extractor.config import Settings
from extractor.services.extraction_coordinator import ExtractionCoordinator
payload = {XML!r}
with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=payload))) as client:
    manifest = ExtractionCoordinator(Settings(bronze_root=Path('/data/bronze'), max_retries=0), client=client).run(sources=['nvidia'])
print('QA_MANIFEST=' + json.dumps(manifest))
'''
    manifests = []
    for _ in range(2):
        name = 'bronze-qa-' + uuid.uuid4().hex[:12]
        process = subprocess.run([
            'docker', 'compose', 'run', '--rm', '--no-deps', '--name', name,
            '--volume', f'{root}:/data/bronze', '--entrypoint', 'python',
            'extractor', '-c', program,
        ], cwd=ROOT, capture_output=True, text=True, timeout=180)
        assert process.returncode == 0, process.stdout + process.stderr
        lines = [line for line in process.stdout.splitlines() if line.startswith('QA_MANIFEST=')]
        assert len(lines) == 1, process.stdout
        manifest = json.loads(lines[0].removeprefix('QA_MANIFEST='))
        manifests.append(manifest)
        result = manifest['source_results'][0]
        raw = root / result['file_path']
        sidecar = root / result['metadata_path']
        assert raw.read_bytes() == XML
        metadata = json.loads(sidecar.read_text())
        assert metadata['sha256'] == hashlib.sha256(XML).hexdigest()
        assert (root / '_manifests' / (manifest['batch_id'] + '.json')).is_file()
        inspect = subprocess.run(['docker', 'container', 'inspect', name], capture_output=True, text=True)
        assert inspect.returncode != 0, 'container unexpectedly remains after --rm'
    assert manifests[0]['source_results'][0]['status'] == 'COMPLETED'
    assert manifests[1]['source_results'][0]['status'] == 'UNCHANGED'
    assert manifests[0]['source_results'][0]['file_path'] == manifests[1]['source_results'][0]['file_path']
    assert len(list(root.rglob('*.xml'))) == 1
    assert len(list((root / '_manifests').glob('*.json'))) == 2
