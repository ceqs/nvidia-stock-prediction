"""Independent synthetic Bronze publications; never writes repository Bronze."""
from __future__ import annotations

from datetime import datetime
import hashlib
import json
from pathlib import Path
import uuid

URLS = {
    'huggingface': 'https://huggingface.co/datasets/AmirTrader/YahooFinance/resolve/main/data/daily/NVDA.parquet',
    'sec': 'https://data.sec.gov/submissions/CIK0001045810.json',
    'nvidia': 'https://nvidianews.nvidia.com/cats/press_release.xml',
}
FORMATS = {'huggingface': 'parquet', 'sec': 'json', 'nvidia': 'xml'}


def parquet_bytes(directory: Path, prices=(100.0, 101.0), dates=None) -> bytes:
    import duckdb
    dates = dates or ['2024-01-02', '2024-01-03'][:len(prices)]
    target = directory / ('fixture-' + uuid.uuid4().hex + '.parquet')
    connection = duckdb.connect()
    connection.execute('CREATE TABLE prices(date VARCHAR, open DOUBLE, high DOUBLE, low DOUBLE, close DOUBLE, adj_close DOUBLE, volume BIGINT)')
    connection.executemany('INSERT INTO prices VALUES (?, ?, ?, ?, ?, ?, ?)',
                          [(day, value, value + 2, value - 2, value, value - .1, 1000 + i)
                           for i, (day, value) in enumerate(zip(dates, prices))])
    connection.execute('COPY prices TO ? (FORMAT PARQUET)', [str(target)])
    connection.close()
    payload = target.read_bytes()
    target.unlink()
    return payload


def sec_bytes(*, unaligned=False) -> bytes:
    recent = {
        'accessionNumber': ['0001045810-24-000001', '0001045810-24-000002'],
        'filingDate': ['2024-01-02', '2024-01-03'], 'reportDate': ['', '2024-01-02'],
        'acceptanceDateTime': ['2024-01-02T18:00:00Z', '2024-01-03T22:00:00Z'],
        'act': ['34', ''], 'form': ['8-K', '4/A'], 'fileNumber': ['001-00000', ''],
        'filmNumber': ['1', ''], 'items': ['malformed optional value', ''],
        'core_type': ['XBRL', '4/A'], 'size': [100, 200], 'isXBRL': [1, 0],
        'isInlineXBRL': [1, 0], 'isXBRLNumeric': [None, 0],
        'primaryDocument': ['one.htm', 'two.htm'], 'primaryDocDescription': ['Synthetic one', ''],
    }
    if unaligned:
        recent['form'].pop()
    return json.dumps({'cik': '0001045810', 'name': 'NVIDIA CORP', 'tickers': ['NVDA'],
                       'filings': {'recent': recent, 'files': []}}).encode()


def rss_bytes(*, count=2) -> bytes:
    items = []
    for i in range(count):
        items.append(f'''<item><title><![CDATA[<b>Announcement {i}</b>]]></title>
<link>https://EXAMPLE.invalid:443/News/{i}?keep=yes#fragment</link>
<guid isPermaLink="false">stable-guid-{i}</guid><subtitle></subtitle>
<description>&lt;![CDATA[&lt;p&gt;Clean &amp;amp; safe&lt;/p&gt;&lt;script&gt;bad()&lt;/script&gt;]]&gt;</description>
<content>&lt;![CDATA[&lt;p&gt;Long body remains in Bronze&lt;/p&gt;]]&gt;</content>
<pubDate>Tue, 02 Jan 2024 12:00:00 GMT</pubDate><modDate>Tue, 02 Jan 2024 13:00:00 GMT</modDate>
<categories><category>Press Releases</category></categories><relatedPages/>
</item>''')
    return ('<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel>'
            '<title>Synthetic</title><link>https://example.invalid/</link><description>Offline fixture</description>'
            + ''.join(items) + '</channel></rss>').encode()


def publish(root: Path, source: str, payload: bytes, *, stamp='2026-01-01T12:00:00Z',
            count=2, source_status='COMPLETED', add_failed_sec=False):
    batch = str(uuid.uuid4())
    day = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
    relative = Path(source) / f'year={day.year:04d}' / f'month={day.month:02d}' / f'day={day.day:02d}' / f'NVDA_{batch}.{FORMATS[source]}'
    raw = root / relative
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_bytes(payload)
    metadata = {'batch_id': batch, 'source': source, 'symbol': 'NVDA', 'source_format': FORMATS[source],
                'source_url': URLS[source], 'extracted_at': stamp, 'file_path': relative.as_posix(),
                'file_size_bytes': len(payload), 'sha256': hashlib.sha256(payload).hexdigest(),
                'http_status': 200, 'record_count': count, 'source_date_min': None, 'source_date_max': None,
                'extraction_duration_ms': 1, 'extractor_version': '0.1.0', 'status': 'COMPLETED', 'schema_version': '1.0'}
    sidecar = Path(str(raw) + '.metadata.json')
    sidecar.write_text(json.dumps(metadata))
    result = {'source': source, 'status': source_status, 'file_path': relative.as_posix(),
              'metadata_path': sidecar.relative_to(root).as_posix(), 'record_count': count, 'http_status': 200, 'error': None}
    manifest = {'schema_version': '1.0', 'batch_id': batch, 'started_at': stamp, 'completed_at': stamp,
                'requested_sources': [source], 'source_results': [result], 'status': 'COMPLETED'}
    if add_failed_sec:
        assert source != 'sec'
        manifest['requested_sources'].append('sec')
        manifest['source_results'].append({'source': 'sec', 'status': 'FAILED', 'file_path': None,
                                         'metadata_path': None, 'record_count': None, 'http_status': None,
                                         'error': 'Historical extraction unavailable'})
        manifest['status'] = 'PARTIAL'
    (root / '_manifests').mkdir(exist_ok=True)
    manifest_path = root / '_manifests' / (batch + '.json')
    manifest_path.write_text(json.dumps(manifest))
    return {'raw': raw, 'sidecar': sidecar, 'manifest': manifest_path, 'metadata': metadata}


def repeat_reference(root, publication, stamp='2026-01-02T12:00:00Z'):
    manifest = json.loads(publication['manifest'].read_text())
    manifest['batch_id'] = str(uuid.uuid4())
    manifest['started_at'] = manifest['completed_at'] = stamp
    for source in manifest['source_results']:
        if source['status'] != 'FAILED':
            source['status'] = 'UNCHANGED'
    path = root / '_manifests' / (manifest['batch_id'] + '.json')
    path.write_text(json.dumps(manifest))
    return path
