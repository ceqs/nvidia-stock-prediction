"""Synthetic, offline-only payloads for independent acceptance checks."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def payloads(tmp_path):
    parquet = tmp_path / 'fixture.parquet'
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
        pq.write_table(pa.table({
            'date': ['2024-01-02', '2024-01-03'],
            'open': [10.0, 11.0], 'high': [12.0, 13.0],
            'low': [9.0, 10.0], 'close': [11.0, 12.0],
            'adj_close': [11.0, 12.0], 'volume': [100, 200],
        }), parquet)
    except ImportError:
        import duckdb
        con = duckdb.connect()
        con.execute("""COPY (SELECT * FROM (VALUES
            ('2024-01-02', 10.0, 12.0, 9.0, 11.0, 11.0, 100),
            ('2024-01-03', 11.0, 13.0, 10.0, 12.0, 12.0, 200))
            AS t(date, open, high, low, close, adj_close, volume))
            TO ? (FORMAT PARQUET)""", [str(parquet)])
        con.close()
    recent = {
        'accessionNumber': ['0001045810-24-000001', '0001045810-24-000002'],
        'filingDate': ['2024-01-02', '2024-01-03'],
        'reportDate': ['2024-01-01', '2024-01-02'],
        'acceptanceDateTime': ['2024-01-02T18:00:00Z', '2024-01-03T18:00:00Z'],
        'act': ['34', '34'], 'form': ['8-K', '8-K'],
        'fileNumber': ['001-00000', '001-00000'], 'filmNumber': ['1', '2'],
        'items': ['', ''], 'size': [100, 200], 'isXBRL': [0, 0],
        'isInlineXBRL': [0, 0], 'primaryDocument': ['one.htm', 'two.htm'],
        'primaryDocDescription': ['Synthetic one', 'Synthetic two'],
    }
    # Deliberately noncanonical formatting: preservation tests detect reserialization.
    sec = (' {\n "cik": "0001045810", "filings": {"recent": ' +
           json.dumps(recent) + '} }\n').encode()
    nvidia = b'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Synthetic fixture</title>
<link>https://fixture.invalid/</link><description>Offline test only</description>
<item><title>First &amp; original</title><link>https://fixture.invalid/1</link>
<guid>first</guid><pubDate>Tue, 02 Jan 2024 12:00:00 GMT</pubDate></item>
<item><title>Second</title><link>https://fixture.invalid/2</link>
<guid>second</guid><pubDate>Wed, 03 Jan 2024 12:00:00 GMT</pubDate></item>
</channel></rss>\n'''
    return {'huggingface': parquet.read_bytes(), 'sec': sec, 'nvidia': nvidia}


@pytest.fixture
def schemas():
    return {name: json.loads((ROOT / 'contracts' / 'bronze' / f'{name}.schema.json').read_text())
            for name in ['extraction-metadata', 'batch-manifest']}
