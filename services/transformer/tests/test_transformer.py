from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import math
import pytest
from bson import Int64
from transformer.bronze.manifest_reader import Snapshot, safe_path, discover, utc
from transformer.silver.parsers import clean_text, day, integer, boolean, normalized_url, canonical_hash, transform_snapshot
from transformer.errors import ProcessingError, LockBusy
from transformer.services.transformation_coordinator import writer_lock
from transformer.config import Config


def test_configuration_never_reprs_password():
    assert 'private-value' not in repr(Config(password='private-value'))


@pytest.mark.parametrize('value', ['2026-02-30','12/16/2026','2026-1-01',None])
def test_invalid_civil_dates(value):
    with pytest.raises(ProcessingError): day(value)


def test_null_and_bson_types():
    assert day('', optional=True) is None
    assert isinstance(integer(1543911000), Int64)
    assert boolean(None, optional=True) is None
    assert boolean(0) is False
    assert utc('2026-11-12T08:48:00-05:00') == datetime(2026,11,12,13,48,tzinfo=timezone.utc)


@pytest.mark.parametrize('value', [-1, True, 1.5, 2**63])
def test_invalid_long(value):
    with pytest.raises(ProcessingError): integer(value)


def test_cdata_html_entities_and_active_text():
    assert clean_text('<![CDATA[<p>A &amp; B</p><script>hidden</script><style>hidden</style><b>C</b>]]>') == 'A & B C'
    assert clean_text('  ') is None


def test_url_normalization_preserves_case_and_query():
    assert normalized_url('HtTpS://EXAMPLE.COM:443/Case?q=One#fragment') == 'https://example.com/Case?q=One'
    with pytest.raises(ProcessingError): normalized_url('https://user:password@example.com/')


def test_normalized_hash_excludes_file_lineage_but_includes_content():
    a={'_id':'one','content_hash':'content','content_ref':{'source_sha256':'a'},'bronze_locator':{'item_index':1}}
    b={**a,'_id':'two','content_ref':{'source_sha256':'b'},'bronze_locator':{'item_index':2}}
    assert canonical_hash(a)==canonical_hash(b)
    b['content_hash']='changed'
    assert canonical_hash(a)!=canonical_hash(b)


def test_safe_paths_reject_escape_and_symlink(tmp_path):
    external=tmp_path/'external'; external.write_text('x')
    root=tmp_path/'bronze';root.mkdir();(root/'link').symlink_to(external)
    for value in ['../external','/etc/passwd','link','a\\b']:
        with pytest.raises(ProcessingError):safe_path(root,value)


def test_lock_contention_and_release(tmp_path):
    with writer_lock(tmp_path):
        with pytest.raises(LockBusy):
            with writer_lock(tmp_path):pass
    with writer_lock(tmp_path):pass


def parquet_snapshot(tmp_path, rows):
    import duckdb
    p=tmp_path/'prices.parquet'
    con=duckdb.connect()
    con.execute('CREATE TABLE prices(date VARCHAR, open DOUBLE, high DOUBLE, low DOUBLE, close DOUBLE, adj_close DOUBLE, volume BIGINT)')
    con.executemany('INSERT INTO prices VALUES (?,?,?,?,?,?,?)',rows)
    con.execute('COPY prices TO ? (FORMAT PARQUET)',[str(p)])
    con.close()
    return Snapshot('huggingface',p,'prices.metadata.json',{'record_count':len(rows),'sha256':'a'*64})


def test_market_values_and_physical_columns(tmp_path):
    nested=tmp_path/'year=2026'/'month=12'/'day=16';nested.mkdir(parents=True)
    s=parquet_snapshot(nested,[('2026-11-12',100.,110.,90.,105.,104.5,1000)])
    data=transform_snapshot(s)
    assert data.records_read==1
    assert data.records[0]['session']=='2026-11-12'
    assert data.records[0]['adjusted_close']==104.5
    assert isinstance(data.records[0]['volume'],Int64)
    assert 'year' not in data.records[0]


@pytest.mark.parametrize('row', [
 ('2026-11-12',100.,90.,80.,105.,104.,1),
 ('2026-11-12',100.,110.,90.,float('nan'),104.,1),
 ('2026-11-12',100.,110.,90.,105.,104.,-1),
 ('2026-11-14',100.,110.,90.,105.,104.,1),
])
def test_invalid_market_rows(tmp_path,row):
    with pytest.raises(ProcessingError):transform_snapshot(parquet_snapshot(tmp_path,[row]))


def test_exact_source_duplicates_dedup_and_conflict_reject(tmp_path):
    row=('2026-11-12',100.,110.,90.,105.,104.,1)
    parsed=transform_snapshot(parquet_snapshot(tmp_path,[row,row]))
    assert parsed.duplicates==1 and len(parsed.records)==1
    other=tmp_path/'other';other.mkdir()
    with pytest.raises(ProcessingError):transform_snapshot(parquet_snapshot(other,[row,(*row[:4],106.,*row[5:])]))


def test_bson_timestamp_precision_never_invents_order():
    assert utc('2026-12-16T12:00:00.123200Z') == utc('2026-12-16T12:00:00.123800Z')
    assert utc('2026-12-16T12:00:00.123800Z').microsecond == 123000
