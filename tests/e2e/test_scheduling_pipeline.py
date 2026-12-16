"""Opt-in isolated scheduling acceptance; never contacts external providers.

RUN_SCHEDULING_TESTS=1 uses a random Compose project and synthetic Bronze.
Direct Runner checks are cycle integration tests; interval tests use APScheduler.
"""
import hashlib
import os

import pytest
from test_mongodb_infrastructure import MongoProject
from test_gold_pipeline import GoldHarness
from test_silver_pipeline import BUSINESS
from silver_fixture_factory import parquet_bytes, publish, repeat_reference

pytestmark = pytest.mark.skipif(os.environ.get('RUN_SCHEDULING_TESTS') != '1',
    reason='set RUN_SCHEDULING_TESTS=1 for isolated scheduling Docker tests')

SETUP = '''
from pathlib import Path
from transformer.config import Config,connect
from transformer.scheduler import Settings,Monitor,Runner
config=Config.from_env()
settings=Settings(status_root=Path('/data/scheduler-status'))
monitor=Monitor(settings)
runner=Runner(config,settings,monitor)
'''


@pytest.fixture(scope='module')
def scheduling_project(tmp_path_factory):
    project = MongoProject(tmp_path_factory.mktemp('scheduling-qa'))
    assert project.project.startswith('mongo-qa-')
    try:
        project.run(['build', 'extractor', 'transformer', 'analytics-api'], timeout=600)
        project.run(['up', '-d', 'mongodb'], timeout=300)
        project.wait_healthy()
        yield project
    finally:
        project.run(['down', '--volumes', '--remove-orphans'])


@pytest.fixture
def scheduled(scheduling_project, tmp_path):
    scheduling_project.js('''
for(const name of target.getCollectionNames().filter(n=>!n.startsWith('system.'))) target[name].deleteMany({});
load('/opt/nvidia-mongodb/definitions.js');
target.etl_batches.insertOne(NVIDIA_MONGODB.initialPipelineState());
''')
    harness = GoldHarness(scheduling_project, tmp_path)
    harness.python("from pathlib import Path\nPath('/data/scheduler-status/transformer.json').unlink(missing_ok=True)")
    return harness


def cycle(harness, expected='COMPLETED'):
    harness.python(SETUP + "\nrunner.cycle()\nassert monitor.data['status']==" + repr(expected) + ",monitor.data\n")


def test_empty_startup_then_partial_unchanged_pending_and_no_work(scheduled):
    before = scheduled.contents()
    cycle(scheduled, 'PENDING')
    assert scheduled.contents() == before
    item = publish(scheduled.root, 'huggingface', parquet_bytes(scheduled.root), add_failed_sec=True)
    repeat_reference(scheduled.root, item)
    cycle(scheduled)
    scheduled.js("assert.eq(2,target.silver_market_prices.countDocuments({}));assert.eq(2,target.gold_daily_summary.countDocuments({}));")
    before = scheduled.contents()
    cycle(scheduled, 'SKIPPED')
    assert scheduled.contents() == before
    scheduled.python(SETUP + "assert len(monitor.data['history'])==1")


def test_interrupted_silver_recovers_on_scheduler_cycle(scheduled):
    publish(scheduled.root, 'huggingface', parquet_bytes(scheduled.root))
    scheduled.python(SETUP + '''
from transformer.services.transformation_coordinator import run
def crash(document,count): raise SystemExit(75)
run(config,connect(config),after_write=crash)
''', expected=75)
    scheduled.js("assert.eq(true,target.etl_batches.findOne({_id:'pipeline-state'}).silver_dirty);")
    cycle(scheduled)
    scheduled.js("const s=target.etl_batches.findOne({_id:'pipeline-state'});assert.eq(false,s.silver_dirty);assert(s.active_gold_generation);assert.eq(2,target.silver_market_prices.countDocuments({}));")


def test_failed_gold_recovers_without_rewriting_silver(scheduled):
    publish(scheduled.root, 'huggingface', parquet_bytes(scheduled.root))
    cycle(scheduled)
    silver = scheduled.contents(BUSINESS)
    scheduled.python(SETUP + '''
from transformer.gold.coordinator import run_gold
db=connect(config)
old=db.etl_batches.find_one({'_id':'pipeline-state'})['active_gold_generation']
def crash(collection,count): raise RuntimeError('QA_FAILURE')
try:run_gold(config,db,calculation_version='1.0.1',after_write=crash)
except Exception:pass
assert db.etl_batches.find_one({'_id':'pipeline-state'})['active_gold_generation']==old
settings=Settings(status_root=settings.status_root,calculation_version='1.0.1')
Runner(config,settings,monitor).cycle()
assert monitor.data['status']=='COMPLETED',monitor.data
assert db.etl_batches.find_one({'_id':'pipeline-state'})['active_gold_generation']!=old
''')
    assert scheduled.contents(BUSINESS) == silver


def test_review_and_manual_writer_lock_are_enforced(scheduled):
    publish(scheduled.root, 'huggingface', parquet_bytes(scheduled.root))
    before = scheduled.contents()
    scheduled.python(SETUP + '''
from transformer.services.transformation_coordinator import writer_lock
with writer_lock(config.state_root):runner.cycle()
assert monitor.data['status']=='PENDING'
assert monitor.data['last_error']=='WRITER_LOCK_BUSY'
assert not monitor.data['history']
''')
    assert scheduled.contents() == before
    scheduled.js("target.etl_batches.updateOne({_id:'pipeline-state'},{$set:{review_required:true}});")
    before = scheduled.contents()
    cycle(scheduled, 'REVIEW_REQUIRED')
    assert scheduled.contents() == before


def test_database_outage_then_next_cycle_recovers(scheduled):
    publish(scheduled.root, 'huggingface', parquet_bytes(scheduled.root))
    scheduled.python(SETUP + '''
from unittest.mock import patch
from pymongo.errors import ServerSelectionTimeoutError
with patch('transformer.scheduler.connect',side_effect=ServerSelectionTimeoutError('private connection details')):
 runner.cycle()
assert monitor.data['status']=='FAILED'
assert monitor.data['last_error']=='DATABASE_OR_PROCESSING_ERROR'
assert 'private connection' not in monitor.path.read_text()
runner.cycle()
assert monitor.data['status']=='COMPLETED'
assert monitor.data['consecutive_failures']==0
''')


def test_accelerated_automatic_extraction_to_gold_and_restart(scheduled):
    fixture = scheduled.root / 'input.parquet'
    fixture.write_bytes(parquet_bytes(scheduled.root))
    script = '''
from pathlib import Path
import time,httpx
from extractor.scheduler import ExtractorScheduler,SchedulerSettings
from extractor.config import Settings
from extractor.services.extraction_coordinator import ExtractionCoordinator
payload=Path('/data/bronze/input.parquet').read_bytes()
client=httpx.Client(transport=httpx.MockTransport(lambda request:httpx.Response(200,content=payload)))
settings=SchedulerSettings.from_env({'SCHEDULER_STATUS_ROOT':'/data/scheduler-status','EXTRACTOR_RUN_ON_STARTUP':'false','EXTRACTOR_SEC_ENABLED':'false','EXTRACTOR_NVIDIA_ENABLED':'false'})
r=ExtractorScheduler(settings,ExtractionCoordinator(Settings(bronze_root=Path('/data/bronze')),client=client))
r.start();r.scheduler.reschedule_job('huggingface',trigger='interval',seconds=.1)
try:
 deadline=time.monotonic()+15
 while len(r.status['history'])<2 and time.monotonic()<deadline:
  r.dispatch();time.sleep(.02)
 assert len(r.status['history'])>=2
 assert r.status['history'][0]['trigger']=='scheduled'
 assert r.status['history'][0]['status']=='COMPLETED'
 assert r.status['history'][-1]['status']=='UNCHANGED'
finally:r.shutdown();client.close()
'''
    scheduled.project.run(['run','--rm','--no-deps','-T','-v',f'{scheduled.root}:/data/bronze',
        '--entrypoint','python','extractor','-'], script=script)
    immutable = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in scheduled.root.rglob('*') if p.is_file()}
    scheduled.python(SETUP + '''
import time
from apscheduler.schedulers.background import BackgroundScheduler
scheduler=BackgroundScheduler()
scheduler.add_job(runner.cycle,'interval',seconds=.1,max_instances=1,coalesce=True)
scheduler.start()
try:
 deadline=time.monotonic()+30
 while monitor.data['status']!='COMPLETED' and time.monotonic()<deadline:time.sleep(.02)
 assert monitor.data['status']=='COMPLETED',monitor.data
finally:scheduler.shutdown(wait=True)
assert monitor.data['history'][0]['trigger']=='scheduled'
''')
    scheduled.js("assert.eq(2,target.silver_market_prices.countDocuments({}));assert.eq(2,target.gold_daily_summary.countDocuments({}));")
    before = scheduled.contents()
    # Recreate actual database container, retain only this test project's volume.
    scheduled.project.run(['up','-d','--force-recreate','mongodb'])
    scheduled.project.wait_healthy()
    cycle(scheduled, 'SKIPPED')
    assert before == scheduled.contents()
    assert all(hashlib.sha256(path.read_bytes()).hexdigest()==digest for path,digest in immutable.items())
    scheduled.python(SETUP + "assert monitor.data['last_success_at'];assert len(monitor.data['history'])==1")


def test_api_http_observes_changed_scheduled_publication(scheduled):
    def run_interval():
        scheduled.python(SETUP + '''
import time
from apscheduler.schedulers.background import BackgroundScheduler
previous=len(monitor.data['history'])
scheduler=BackgroundScheduler()
scheduler.add_job(runner.cycle,'interval',seconds=.1,max_instances=1,coalesce=True)
scheduler.start()
try:
 deadline=time.monotonic()+30
 while len(monitor.data['history'])==previous and time.monotonic()<deadline:time.sleep(.02)
 assert len(monitor.data['history'])>previous,monitor.data
 assert monitor.data['history'][-1]['trigger']=='scheduled'
 assert monitor.data['history'][-1]['status']=='COMPLETED',monitor.data
finally:scheduler.shutdown(wait=True)
''')

    def api_read(expected_count, expected_close, expected_generation):
        # Real HTTP server and read-only API credentials, confined to test network.
        script = '''
import json,subprocess,sys,time,urllib.request
process=subprocess.Popen([sys.executable,'-m','uvicorn','analytics_api.main:app','--host','127.0.0.1','--port','8000','--no-access-log'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def get(path):
 with urllib.request.urlopen('http://127.0.0.1:8000'+path,timeout=5) as response:return json.load(response)
try:
 deadline=time.monotonic()+30
 while True:
  try:
   get('/ready');break
  except Exception:
   assert time.monotonic()<deadline,'Isolated API did not become ready'
   time.sleep(.1)
 metadata=get('/api/v1/metadata')
 history=get('/api/v1/market/history')
 assert metadata['meta']['generation_id']==EXPECTED_GENERATION
 assert history['meta']['generation_id']==EXPECTED_GENERATION
 assert len(history['data'])==EXPECTED_COUNT
 assert history['data'][-1]['close']==EXPECTED_CLOSE
finally:
 process.terminate();process.wait(timeout=10)
'''
        script = script.replace('EXPECTED_GENERATION', repr(expected_generation)).replace('EXPECTED_COUNT', str(expected_count)).replace('EXPECTED_CLOSE', repr(expected_close))
        scheduled.project.run(['run','--rm','--no-deps','-T','--entrypoint','python','analytics-api','-'],script=script)

    publish(scheduled.root, 'huggingface', parquet_bytes(scheduled.root))
    run_interval()
    first = scheduled.value("target.etl_batches.findOne({_id:'pipeline-state'}).active_gold_generation")
    before = scheduled.contents()
    api_read(2, 101.0, first)
    assert scheduled.contents() == before
    publish(scheduled.root, 'huggingface', parquet_bytes(scheduled.root, prices=(100.,101.,105.),
        dates=['2024-01-02','2024-01-03','2024-01-04']), stamp='2026-01-02T12:00:00Z', count=3)
    run_interval()
    second = scheduled.value("target.etl_batches.findOne({_id:'pipeline-state'}).active_gold_generation")
    assert second != first
    before = scheduled.contents()
    api_read(3, 105.0, second)
    assert scheduled.contents() == before
    scheduled.js("assert.eq(2,target.gold_daily_summary.countDocuments({generation_id:" + repr(first) + "}));")
