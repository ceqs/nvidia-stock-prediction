"""Independent Bronze-to-Silver acceptance checks against isolated real MongoDB.

RUN_SILVER_TESTS=1 explicitly enables Docker. No synthetic data reaches the
normal development project; only the unique test project is reset/removed.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

import pytest

from test_mongodb_infrastructure import MongoProject, ROOT

sys.path.insert(0, str(ROOT / 'tests/integration'))
from silver_fixture_factory import parquet_bytes, publish, repeat_reference, rss_bytes, sec_bytes

pytestmark = pytest.mark.skipif(__import__('os').environ.get('RUN_SILVER_TESTS') != '1',
                                reason='set RUN_SILVER_TESTS=1 for isolated Silver Docker acceptance')
BUSINESS = ['silver_market_prices', 'silver_sec_filings', 'silver_announcements']


@pytest.fixture(scope='module')
def silver_project(tmp_path_factory):
    project = MongoProject(tmp_path_factory.mktemp('silver-qa'))
    assert project.project.startswith('mongo-qa-')
    try:
        project.run(['config', '--quiet'])
        project.run(['build', 'transformer'], timeout=600)
        project.run(['up', '-d', 'mongodb'], timeout=300)
        project.wait_healthy()
        yield project
    finally:
        project.run(['down', '--volumes', '--remove-orphans'])


@pytest.fixture
def silver(silver_project, tmp_path):
    # Only the disposable project is reset; never the normal development DB.
    silver_project.js('''
for(const name of target.getCollectionNames().filter(n=>!n.startsWith('system.'))) target[name].deleteMany({});
load('/opt/nvidia-mongodb/definitions.js');
target.etl_batches.insertOne(NVIDIA_MONGODB.initialPipelineState());
''')
    return Harness(silver_project, tmp_path)


class Harness:
    def __init__(self, project, root):
        self.project, self.root = project, root
        self.root.mkdir(exist_ok=True)

    def cli(self, *args, expected=0, root=None):
        result = self.project.run(['run', '--rm', '--no-deps', '-v', f'{root or self.root}:/data/bronze:ro',
                                   'transformer', '--stage', 'silver', *args], check=False, timeout=180)
        assert result.returncode == expected, f'Unexpected transformer exit {result.returncode}: {result.stdout} {result.stderr}'
        return result

    def python(self, script, *, expected=0, root=None):
        result = self.project.run(['run', '--rm', '--no-deps', '-T', '-v', f'{root or self.root}:/data/bronze:ro',
                                   '--entrypoint', 'python', 'transformer', '-'], script=script, check=False)
        assert result.returncode == expected, f'Transformer Python assertion failed: {result.stdout} {result.stderr}'
        return result

    def js(self, body):
        return self.project.js(body, fixtures=True)

    def contents(self, collections=None):
        names = collections or [*BUSINESS, 'gold_daily_summary', 'gold_market_reactions', 'etl_batches', 'etl_processed_files', 'etl_errors']
        result = self.js('print("CONTENTS="+EJSON.stringify(Object.fromEntries('+json.dumps(names)+'.map(n=>[n,target[n].find().sort({_id:1}).toArray()]))));')
        return next(x for x in result.splitlines() if x.startswith('CONTENTS='))


def test_source_mappings_bson_types_optional_anomalies_and_no_gold(silver):
    publish(silver.root, 'huggingface', parquet_bytes(silver.root))
    publish(silver.root, 'sec', sec_bytes())
    publish(silver.root, 'nvidia', rss_bytes())
    silver.cli()
    silver.js('''
assert.eq(2,target.silver_market_prices.countDocuments({}));
assert.eq(2,target.silver_sec_filings.countDocuments({}));
assert.eq(2,target.silver_announcements.countDocuments({}));
const types=target.silver_market_prices.aggregate([{$project:{close:{$type:'$close'},volume:{$type:'$volume'},stamp:{$type:'$source_extracted_at'},session:{$type:'$session'}}}]).toArray();
for(const row of types){assert.eq('double',row.close);assert.eq('long',row.volume);assert.eq('date',row.stamp);assert.eq('string',row.session);}
assert.eq(100,target.silver_market_prices.findOne({session:'2024-01-02'}).close);
assert.eq(99.9,target.silver_market_prices.findOne({session:'2024-01-02'}).adjusted_close);
const sec=target.silver_sec_filings.findOne({accession_number:'0001045810-24-000001'});
assert.eq('0001045810',sec.cik);assert.eq(null,sec.report_date);assert.eq(null,sec.is_xbrl_numeric);
assert.eq('malformed optional value',sec.items_raw);assert.eq(null,sec.item_codes);assert(sec.quality_flags.includes('INVALID_ITEM_CODES'));
assert.eq(1,target.silver_sec_filings.countDocuments({is_amendment:true}));
const rss=target.silver_announcements.findOne({guid:'stable-guid-0'});
assert.eq('Announcement 0',rss.title);assert.eq(null,rss.subtitle);assert.eq('Clean & safe',rss.description);
assert.eq('https://example.invalid/News/0?keep=yes',rss.canonical_url);
assert(rss.source_modified_at>rss.published_at);assert.eq(['Press Releases'],rss.categories);
assert(rss.content_ref);assert(!('body_text' in rss));
assert.eq(0,target.gold_daily_summary.countDocuments({}));assert.eq(0,target.gold_market_reactions.countDocuments({}));
const state=target.etl_batches.findOne({_id:'pipeline-state'});assert.eq(false,state.silver_dirty);assert.eq(true,state.gold_refresh_pending);assert.eq(null,state.active_gold_generation);
''')


def test_unchanged_unprocessed_duplicate_references_partial_and_historical_failures(silver):
    item=publish(silver.root,'huggingface',parquet_bytes(silver.root),source_status='UNCHANGED',add_failed_sec=True)
    repeat_reference(silver.root,item)
    (silver.root/'_manifests'/'incomplete.json.tmp').write_text('{')
    (silver.root/'orphan.json').write_text('not a referenced source')
    silver.cli()
    silver.js('''
assert.eq(2,target.silver_market_prices.countDocuments({}));
assert.eq(1,target.etl_processed_files.countDocuments({state:'COMPLETED'}));
assert.eq(0,target.etl_errors.countDocuments({}));
const run=target.etl_batches.findOne({kind:'execution'});assert.eq('COMPLETED',run.status);
assert.eq(2,run.execution_summary.discovered_manifests);assert.eq(2,run.execution_summary.successful_references);assert.eq(1,run.execution_summary.unique_snapshots);assert.eq(2,run.execution_summary.historical_failed_results);
''')


def test_dry_run_writes_nothing_and_replay_skips_without_silver_updates(silver):
    publish(silver.root,'huggingface',parquet_bytes(silver.root))
    initial=silver.contents()
    silver.cli('--dry-run')
    assert silver.contents()==initial
    silver.cli()
    documents=silver.contents(BUSINESS)
    silver.cli()
    assert silver.contents(BUSINESS)==documents
    silver.js("assert.eq(1,target.etl_processed_files.countDocuments({}));assert.eq(2,target.etl_batches.countDocuments({kind:'execution'}));")
    before=silver.contents()
    silver.cli('--dry-run')
    assert silver.contents()==before


@pytest.mark.parametrize('defect',['missing','corrupt','checksum','metadata','manifest','unsafe_path','unaligned_sec','invalid_parquet','invalid_xml'])
def test_invalid_inputs_fail_without_partial_business_writes(silver,defect):
    source='sec' if defect=='unaligned_sec' else 'nvidia' if defect=='invalid_xml' else 'huggingface'
    payload=sec_bytes(unaligned=True) if source=='sec' else b'<rss><broken>' if source=='nvidia' else parquet_bytes(silver.root)
    if defect=='invalid_parquet':payload=b'<html>not parquet</html>'
    item=publish(silver.root,source,payload)
    if defect=='missing':item['raw'].unlink()
    elif defect=='corrupt':item['raw'].write_bytes(item['raw'].read_bytes()+b'corrupt')
    elif defect in ('checksum','metadata'):
        metadata=json.loads(item['sidecar'].read_text())
        if defect=='checksum':metadata['sha256']='0'*64
        else:metadata['file_size_bytes']='invalid-type'
        item['sidecar'].write_text(json.dumps(metadata))
    elif defect in ('manifest','unsafe_path'):
        manifest=json.loads(item['manifest'].read_text())
        if defect=='manifest':manifest.pop('schema_version')
        else:manifest['source_results'][0]['file_path']='../outside.parquet'
        item['manifest'].write_text(json.dumps(manifest))
    silver.cli(expected=1)
    silver.js("for(const name of ['silver_market_prices','silver_sec_filings','silver_announcements'])assert.eq(0,target[name].countDocuments({}));assert.eq(0,target.etl_processed_files.countDocuments({state:'COMPLETED'}));")


def test_partial_transform_failure_preserves_successful_independent_source(silver):
    publish(silver.root,'huggingface',parquet_bytes(silver.root))
    publish(silver.root,'sec',sec_bytes(unaligned=True))
    silver.cli(expected=2)
    silver.js("assert.eq(2,target.silver_market_prices.countDocuments({}));assert.eq(0,target.silver_sec_filings.countDocuments({}));assert.eq(1,target.etl_processed_files.countDocuments({state:'COMPLETED'}));")


def test_correction_authority_advances_even_when_business_value_is_unchanged(silver):
    a=publish(silver.root,'huggingface',parquet_bytes(silver.root,prices=(100.,101.)),stamp='2026-01-01T12:00:00Z')
    silver.cli()
    silver.js("const d=target.silver_market_prices.findOne({session:'2024-01-02'});assert.eq(100,d.close);assert.eq(1,Number(d.revision));")
    publish(silver.root,'huggingface',parquet_bytes(silver.root,prices=(110.,101.)),stamp='2026-01-02T12:00:00Z')
    silver.cli()
    c=publish(silver.root,'huggingface',parquet_bytes(silver.root,prices=(110.,102.)),stamp='2026-01-03T12:00:00Z')
    silver.cli()
    silver.js("const d=target.silver_market_prices.findOne({session:'2024-01-02'});assert.eq(110,d.close);assert.eq(2,Number(d.revision));assert.eq(new Date('2026-01-03T12:00:00Z'),d.source_extracted_at);")
    # Force the old content identity back through processing, within isolated DB only.
    silver.js("target.etl_processed_files.deleteOne({sha256:"+json.dumps(a['metadata']['sha256'])+"});")
    silver.cli()
    silver.js("const d=target.silver_market_prices.findOne({session:'2024-01-02'});assert.eq(110,d.close);assert.eq(2,Number(d.revision));assert.eq(new Date('2026-01-03T12:00:00Z'),d.source_extracted_at);")


def test_rolling_feed_disappearance_does_not_delete_history(silver):
    publish(silver.root,'nvidia',rss_bytes(count=2),count=2)
    silver.cli()
    publish(silver.root,'nvidia',rss_bytes(count=1),count=1,stamp='2026-01-02T12:00:00Z')
    silver.cli()
    silver.js("assert.eq(2,target.silver_announcements.countDocuments({}));")


def test_new_transformation_version_has_new_ledger_without_duplicates(silver):
    publish(silver.root,'huggingface',parquet_bytes(silver.root))
    silver.cli()
    silver.cli('--transformation-version','1.0.1')
    silver.js("assert.eq(2,target.silver_market_prices.countDocuments({}));assert.eq(2,target.etl_processed_files.countDocuments({}));assert.eq(1,target.etl_processed_files.countDocuments({transformation_version:'1.0.1',state:'COMPLETED'}));")


def test_bronze_is_read_only_inside_transformer(silver):
    publish(silver.root,'sec',sec_bytes())
    before={str(p.relative_to(silver.root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in silver.root.rglob('*') if p.is_file()}
    silver.python("from pathlib import Path\ntry:\n Path('/data/bronze/write-attempt').write_text('must fail')\nexcept OSError:\n print('READ_ONLY_CONFIRMED')\nelse:\n raise AssertionError('Bronze mount is writable')\n")
    silver.cli()
    after={str(p.relative_to(silver.root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in silver.root.rglob('*') if p.is_file()}
    assert before==after


def test_actual_bronze_full_profile_and_idempotency_in_isolated_database(silver):
    original=ROOT/'data/bronze'
    assert original.is_dir(),'Real acceptance requires existing local Bronze snapshots'
    # Capture finalized immutable inputs before testing: the running scheduler may
    # legitimately append manifests while this isolated acceptance test executes.
    root=silver.root/'real-acceptance'
    (root/'_manifests').mkdir(parents=True)
    manifests=[]
    for path in sorted((original/'_manifests').glob('*.json')):
        raw=path.read_bytes()
        manifest=json.loads(raw)
        manifests.append(manifest)
        (root/'_manifests'/path.name).write_bytes(raw)
        for result in manifest['source_results']:
            if result['status'] in ('COMPLETED','UNCHANGED'):
                for key in ('file_path','metadata_path'):
                    relative=Path(result[key])
                    assert not relative.is_absolute() and '..' not in relative.parts
                    source=(original/relative).resolve()
                    assert source.is_relative_to(original.resolve())
                    destination=root/relative
                    destination.parent.mkdir(parents=True,exist_ok=True)
                    destination.write_bytes(source.read_bytes())
    successful=sum(r['status'] in ('COMPLETED','UNCHANGED') for m in manifests for r in m['source_results'])
    historical_failures=sum(r['status']=='FAILED' for m in manifests for r in m['source_results'])
    before=silver.contents()
    silver.cli('--dry-run',root=root)
    assert before==silver.contents()
    silver.cli(root=root)
    silver.js('''
assert.eq(1758,target.silver_market_prices.countDocuments({}));assert.eq(1003,target.silver_sec_filings.countDocuments({}));assert.eq(20,target.silver_announcements.countDocuments({}));
assert.eq(316,target.silver_sec_filings.countDocuments({report_date:null}));assert.eq(904,target.silver_sec_filings.countDocuments({is_xbrl_numeric:null}));assert.eq(29,target.silver_sec_filings.countDocuments({is_amendment:true}));assert.eq(1,target.silver_sec_filings.countDocuments({quality_flags:'INVALID_ITEM_CODES'}));assert.eq(8,target.silver_announcements.countDocuments({subtitle:null}));
const run=target.etl_batches.findOne({kind:'execution'});assert.eq(EXPECTED_MANIFESTS,run.execution_summary.discovered_manifests);assert.eq(EXPECTED_REFERENCES,run.execution_summary.successful_references);assert.eq(3,run.execution_summary.unique_snapshots);assert.eq(EXPECTED_FAILURES,run.execution_summary.historical_failed_results);
assert.eq(3,target.etl_processed_files.countDocuments({state:'COMPLETED'}));assert.eq(0,target.gold_daily_summary.countDocuments({}));assert.eq(0,target.gold_market_reactions.countDocuments({}));
'''.replace('EXPECTED_MANIFESTS',str(len(manifests))).replace('EXPECTED_REFERENCES',str(successful)).replace('EXPECTED_FAILURES',str(historical_failures)))
    stored=silver.contents(BUSINESS)
    silver.cli(root=root)
    assert silver.contents(BUSINESS)==stored


def test_interrupted_write_abandoned_claim_and_safe_filtered_recovery(silver):
    publish(silver.root,'huggingface',parquet_bytes(silver.root))
    publish(silver.root,'sec',sec_bytes())
    silver.python('''
from transformer.config import Config, connect
from transformer.services.transformation_coordinator import run
config=Config.from_env()
def interrupt(document,count):
    raise SystemExit(75)
run(config,connect(config),after_write=interrupt)
''',expected=75)
    silver.js("assert.eq(true,target.etl_batches.findOne({_id:'pipeline-state'}).silver_dirty);assert.eq(1,target.silver_market_prices.countDocuments({}));assert.eq(0,target.etl_processed_files.countDocuments({state:'COMPLETED'}));")
    silver.cli('--source','sec',expected=3)
    silver.js("assert.eq(true,target.etl_batches.findOne({_id:'pipeline-state'}).silver_dirty);assert.eq(0,target.silver_sec_filings.countDocuments({}));")
    silver.cli()
    silver.js("assert.eq(2,target.silver_market_prices.countDocuments({}));assert.eq(2,target.silver_sec_filings.countDocuments({}));assert.eq(2,target.etl_processed_files.countDocuments({state:'COMPLETED'}));const s=target.etl_batches.findOne({_id:'pipeline-state'});assert.eq(false,s.silver_dirty);assert.eq(true,s.gold_refresh_pending);assert.eq(null,s.active_gold_generation);")


def test_overlapping_execution_is_rejected_without_database_writes(silver):
    publish(silver.root,'huggingface',parquet_bytes(silver.root))
    before=silver.contents()
    silver.python('''
from pathlib import Path
import fcntl,subprocess,sys
path=Path('/data/transformer-state/transformer.lock');path.parent.mkdir(parents=True,exist_ok=True)
with path.open('a') as lock:
 fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 result=subprocess.run([sys.executable,'-m','transformer.main','--stage','silver'],capture_output=True,text=True)
 assert result.returncode==3,(result.returncode,result.stdout,result.stderr)
''')
    assert silver.contents()==before


def test_duplicate_source_records_are_counted_without_duplicate_documents(silver):
    payload=parquet_bytes(silver.root,prices=(100.,100.),dates=['2024-01-02','2024-01-02'])
    # Give exact duplicate volumes as well: create a duplicate SQL row independently.
    import duckdb
    path=silver.root/'duplicates.parquet'
    connection=duckdb.connect()
    connection.execute("COPY (SELECT '2024-01-02'::VARCHAR AS date,100.0::DOUBLE AS open,102.0::DOUBLE AS high,98.0::DOUBLE AS low,100.0::DOUBLE AS close,99.9::DOUBLE AS adj_close,1000::BIGINT AS volume FROM range(2)) TO ? (FORMAT PARQUET)",[str(path)])
    payload=path.read_bytes();path.unlink();connection.close()
    publish(silver.root,'huggingface',payload,count=2)
    silver.cli()
    silver.js("assert.eq(1,target.silver_market_prices.countDocuments({}));assert.eq(1,Number(target.etl_batches.findOne({kind:'execution'}).execution_summary.duplicates));")


@pytest.mark.parametrize('bad_value',['nan','negative_volume','invalid_ohlc','invalid_date'])
def test_invalid_required_price_values_are_not_silently_discarded(silver,bad_value):
    import duckdb
    path=silver.root/'invalid.parquet'
    expressions={'nan':"'NaN'::DOUBLE AS close",'negative_volume':'-1::BIGINT AS volume',
                 'invalid_ohlc':'200.0::DOUBLE AS close','invalid_date':"'2024-02-30'::VARCHAR AS date"}
    columns={'date':"'2024-01-02'::VARCHAR AS date",'open':'100.0::DOUBLE AS open','high':'102.0::DOUBLE AS high',
             'low':'98.0::DOUBLE AS low','close':'100.0::DOUBLE AS close','adj_close':'99.9::DOUBLE AS adj_close','volume':'1000::BIGINT AS volume'}
    field=expressions[bad_value].rsplit(' AS ',1)[1];columns[field]=expressions[bad_value]
    con=duckdb.connect();con.execute('COPY (SELECT '+','.join(columns.values())+') TO ? (FORMAT PARQUET)',[str(path)]);con.close()
    payload=path.read_bytes();path.unlink();publish(silver.root,'huggingface',payload,count=1)
    silver.cli(expected=1)
    silver.js("assert.eq(0,target.silver_market_prices.countDocuments({}));assert(target.etl_errors.countDocuments({})>0);assert.eq(0,target.etl_processed_files.countDocuments({state:'COMPLETED'}));")


def test_superseded_provider_hash_reappearance_is_reported_without_rollback(silver):
    a=publish(silver.root,'huggingface',parquet_bytes(silver.root,prices=(100.,101.)))
    silver.cli()
    publish(silver.root,'huggingface',parquet_bytes(silver.root,prices=(110.,101.)),stamp='2026-01-02T12:00:00Z')
    silver.cli()
    repeat_reference(silver.root,a,stamp='2026-01-03T12:00:00Z')
    result=silver.project.run(['run','--rm','--no-deps','-v',f'{silver.root}:/data/bronze:ro','transformer','--stage','silver'],check=False)
    assert result.returncode in (1,2,3),'Ambiguous provider reversion was silently successful'
    silver.js("assert.eq(110,target.silver_market_prices.findOne({session:'2024-01-02'}).close);assert.eq(true,target.etl_batches.findOne({_id:'pipeline-state'}).review_required);assert.eq(null,target.etl_batches.findOne({_id:'pipeline-state'}).active_gold_generation);")


def test_last_write_interruption_still_marks_gold_refresh_pending_on_recovery(silver):
    publish(silver.root,'huggingface',parquet_bytes(silver.root))
    silver.python('''
from transformer.config import Config,connect
from transformer.services.transformation_coordinator import run
config=Config.from_env()
def interrupt(document,count):
 if count==2:raise SystemExit(75)
run(config,connect(config),sources=['huggingface'],after_write=interrupt)
''',expected=75)
    silver.js("assert.eq(2,target.silver_market_prices.countDocuments({}));assert.eq(true,target.etl_batches.findOne({_id:'pipeline-state'}).silver_dirty);")
    silver.cli('--source','huggingface')
    silver.js("const s=target.etl_batches.findOne({_id:'pipeline-state'});assert.eq(false,s.silver_dirty);assert.eq(true,s.gold_refresh_pending);assert.eq(null,s.active_gold_generation);")


def test_completed_snapshot_is_still_integrity_checked_before_skip(silver):
    item=publish(silver.root,'huggingface',parquet_bytes(silver.root))
    silver.cli()
    before=silver.contents(BUSINESS)
    item['raw'].write_bytes(item['raw'].read_bytes()+b'corruption')
    silver.cli(expected=1)
    assert silver.contents(BUSINESS)==before


def test_recovery_with_new_failed_work_does_not_clear_dirty_state(silver):
    publish(silver.root,'huggingface',parquet_bytes(silver.root))
    silver.python('''
from transformer.config import Config,connect
from transformer.services.transformation_coordinator import run
config=Config.from_env()
def interrupt(document,count):raise SystemExit(75)
run(config,connect(config),sources=['huggingface'],after_write=interrupt)
''',expected=75)
    publish(silver.root,'nvidia',rss_bytes(),stamp='2026-01-02T12:00:00Z')
    silver.python('''
from transformer.config import Config,connect
from transformer.services.transformation_coordinator import run
from transformer.errors import ProcessingError
config=Config.from_env()
def fail_new_work(document,count):
 if document['source']=='nvidia':raise ProcessingError('INJECTED_WRITE_FAILURE')
result=run(config,connect(config),after_write=fail_new_work)
db=connect(config)
if db.silver_announcements.count_documents({}):
 assert db.etl_batches.find_one({'_id':'pipeline-state'})['silver_dirty'] is True
else:
 # Deferring all newly discovered work until original recovery completes is also safe.
 assert db.etl_processed_files.count_documents({'source':'nvidia','state':'COMPLETED'})==0
''')
    silver.cli()
    silver.js("assert.eq(false,target.etl_batches.findOne({_id:'pipeline-state'}).silver_dirty);assert.eq(2,target.silver_announcements.countDocuments({}));")


def test_ledger_completed_crash_window_recovers_without_losing_gold_refresh(silver):
    publish(silver.root,'huggingface',parquet_bytes(silver.root))
    silver.python('''
from unittest.mock import patch
from pymongo.collection import Collection
from transformer.config import Config,connect
from transformer.services.transformation_coordinator import run
config=Config.from_env();original=Collection.update_one
def interrupt(self,filter,update,*args,**kwargs):
 result=original(self,filter,update,*args,**kwargs)
 if self.name=='etl_processed_files' and update.get('$set',{}).get('state')=='COMPLETED':raise SystemExit(75)
 return result
with patch.object(Collection,'update_one',interrupt):run(config,connect(config),sources=['huggingface'])
''',expected=75)
    silver.js("assert.eq(1,target.etl_processed_files.countDocuments({state:'COMPLETED'}));assert.eq(true,target.etl_batches.findOne({_id:'pipeline-state'}).silver_dirty);")
    before=silver.contents(BUSINESS)
    silver.cli('--source','huggingface')
    assert silver.contents(BUSINESS)==before
    silver.js("const s=target.etl_batches.findOne({_id:'pipeline-state'});assert.eq(false,s.silver_dirty);assert.eq(true,s.gold_refresh_pending);assert.eq(null,s.active_gold_generation);")


def test_abandoned_execution_before_claim_is_marked_interrupted(silver):
    publish(silver.root,'huggingface',parquet_bytes(silver.root))
    silver.python('''
from unittest.mock import patch
from pymongo.collection import Collection
from transformer.config import Config,connect
from transformer.services.transformation_coordinator import run
config=Config.from_env();original=Collection.insert_one
def interrupt(self,document,*args,**kwargs):
 result=original(self,document,*args,**kwargs)
 if self.name=='etl_batches' and document.get('kind')=='execution':raise SystemExit(75)
 return result
with patch.object(Collection,'insert_one',interrupt):run(config,connect(config),sources=['huggingface'])
''',expected=75)
    silver.js("assert.eq(1,target.etl_batches.countDocuments({kind:'execution',status:'RUNNING'}));assert.eq(false,target.etl_batches.findOne({_id:'pipeline-state'}).silver_dirty);")
    silver.cli('--source','huggingface')
    silver.js("assert.eq(1,target.etl_batches.countDocuments({kind:'execution',status:'INTERRUPTED'}));assert.eq(0,target.etl_batches.countDocuments({kind:'execution',status:'RUNNING'}));")


def test_dry_run_overlapping_snapshots_predicts_actual_insert_update_counts(silver):
    publish(silver.root,'huggingface',parquet_bytes(silver.root,prices=(100.,101.)))
    publish(silver.root,'huggingface',parquet_bytes(silver.root,prices=(110.,101.)),stamp='2026-01-02T12:00:00Z')
    before=silver.contents()
    dry=json.loads(silver.cli('--dry-run').stdout.strip().splitlines()[-1])
    assert silver.contents()==before
    actual=json.loads(silver.cli().stdout.strip().splitlines()[-1])
    for key in ['records_read','inserted','updated','unchanged','stale','duplicates','rejected']:
        assert dry[key]==actual[key],f'Dry-run differs for {key}'
    assert actual['inserted']==2 and actual['updated']==1 and actual['unchanged']==1
