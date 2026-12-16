"""Independent Gold acceptance checks in a disposable authenticated MongoDB project.

Opt in with RUN_GOLD_TESTS=1. Synthetic writes and volume cleanup are restricted
by construction to the random MongoProject, never the development database.
"""
from __future__ import annotations

from datetime import date, timedelta
import json
import os
import pytest
from test_mongodb_infrastructure import MongoProject, ROOT
from test_silver_pipeline import Harness as SilverHarness, BUSINESS

pytestmark = pytest.mark.skipif(os.environ.get('RUN_GOLD_TESTS') != '1',
                                reason='set RUN_GOLD_TESTS=1 for isolated Gold Docker acceptance')

CONNECT = '''
from transformer.config import Config, connect
from transformer.gold.coordinator import run_gold
config = Config.from_env()
db = connect(config)
'''


@pytest.fixture(scope='module')
def gold_project(tmp_path_factory):
    project = MongoProject(tmp_path_factory.mktemp('gold-qa'))
    assert project.project.startswith('mongo-qa-')
    try:
        project.run(['config', '--quiet'])
        project.run(['build', 'transformer'], timeout=600)
        project.run(['up', '-d', 'mongodb'], timeout=300)
        project.wait_healthy()
        yield project
    finally:
        project.run(['down', '--volumes', '--remove-orphans'])


class GoldHarness(SilverHarness):
    def cli(self, *args, expected=0, root=None, stage='gold'):
        result = self.project.run(['run', '--rm', '--no-deps', '-v', f'{root or self.root}:/data/bronze:ro',
                                   'transformer', '--stage', stage, *args], check=False, timeout=300)
        assert result.returncode == expected, f'Gold exit {result.returncode}: {result.stdout} {result.stderr}'
        return result

    def value(self, expression):
        result = self.js('print("VALUE="+JSON.stringify('+expression+'));')
        return json.loads(next(line[6:] for line in result.splitlines() if line.startswith('VALUE=')))


@pytest.fixture
def gold(gold_project, tmp_path):
    gold_project.js('''
for(const name of target.getCollectionNames().filter(n=>!n.startsWith('system.'))) target[name].deleteMany({});
load('/opt/nvidia-mongodb/definitions.js');
target.etl_batches.insertOne(NVIDIA_MONGODB.initialPipelineState());
''')
    return GoldHarness(gold_project, tmp_path)


def seed(gold):
    # Explicit independently enumerated NASDAQ holidays for this short fixture.
    sessions=[]
    day=date(2024,1,2)
    while len(sessions)<80:
        if day.weekday()<5 and day.isoformat() not in {'2024-01-15','2024-02-19','2024-03-29'}:
            sessions.append(day.isoformat())
        day+=timedelta(days=1)
    gold.js('''
const sessions='''+json.dumps(sessions)+''';
const rows=sessions.map((session,i)=>({...fixture('silver_market_prices','p'+i),session,
    close:Double(110+i+i*i/100),adjusted_close:Double(100+i+i*i/100),
    open:Double(109+i+i*i/100),high:Double(112+i+i*i/100),low:Double(108+i+i*i/100),volume:NumberLong(String(1000+i*10))}));
target.silver_market_prices.insertMany(rows);
for(let i=0;i<3;i++)target.silver_sec_filings.insertOne({...fixture('silver_sec_filings','sec'+i),
    form:['8-K','10-Q/A','4'][i],is_amendment:i===1,filing_date:'2024-01-10',accepted_at:new Date('2024-01-10T13:00:00Z')});
for(let i=0;i<2;i++)target.silver_announcements.insertOne({...fixture('silver_announcements','news'+i),
    published_at:new Date('2024-01-10T13:00:00Z'),source_modified_at:new Date('2024-01-11T13:00:00Z')});
for(const source of ['huggingface','sec','nvidia'])target.etl_processed_files.insertOne({...fixture('etl_processed_files','ledger-'+source),source,
    source_date_min:'2024-01-02',source_date_max:sessions[sessions.length-1]});
target.etl_batches.updateOne({_id:'pipeline-state'},{$set:{active_silver_generation:'silver-qa',active_transformation_version:'silver-v1',
    silver_revision:NumberLong('1'),silver_dirty:false,gold_refresh_pending:true,recovery_execution_id:null,review_required:false}});
''')
    return sessions


def test_independent_financial_formulas_all_windows_and_warmup(gold):
    seed(gold)
    gold.cli()
    gold.python(CONNECT+'''
import math, statistics
rows=list(db.gold_daily_summary.find().sort('session',1))
assert len(rows)==80
prices=[100+i+i*i/100 for i in range(80)]
volumes=[1000+i*10 for i in range(80)]
returns=[None]+[prices[i]/prices[i-1]-1 for i in range(1,80)]
def equal(actual,expected):
    if expected is None: assert actual is None
    else: assert math.isclose(actual,expected,rel_tol=1e-12,abs_tol=1e-12),(actual,expected)
for i,row in enumerate(rows):
    equal(row['adjusted_return'],returns[i])
    for window in (5,20): equal(row['return%d_adjusted'%window],prices[i]/prices[i-window]-1 if i>=window else None)
    for window in (5,20,60): equal(row['sma%d_adjusted'%window],statistics.mean(prices[i-window+1:i+1]) if i>=window-1 else None)
    equal(row['volatility20'],statistics.stdev(returns[i-19:i+1]) if i>=20 else None)
    equal(row['volume_change'],volumes[i]/volumes[i-1]-1 if i else None)
    equal(row['average_volume20'],statistics.mean(volumes[i-19:i+1]) if i>=19 else None)
    equal(row['intraday_range'],4/(109+i+i*i/100))
    assert row['sma50_adjusted'] is None and row['volatility20_annualized'] is None
''')


def test_source_counts_no_cartesian_products_amendments_and_limited_coverage(gold):
    seed(gold)
    gold.cli()
    gold.js('''
const row=target.gold_daily_summary.findOne({session:'2024-01-10'});
assert.eq(3,row.sec.observed_effective_count);assert.eq(2,row.announcements.observed_effective_count);
assert.eq(1,row.sec.form_counts['8-K']);assert.eq(1,row.sec.form_counts['10-Q/A']);assert.eq(1,row.sec.form_counts['4']);
assert.eq(true,row.sec.has_8k);assert.eq(true,row.sec.has_10q);assert.eq(true,row.sec.has_amendment);
assert.eq('LIMITED',row.announcements.coverage);assert.eq(null,row.announcements.total_count);
assert.eq(12,target.gold_market_reactions.countDocuments({}));
assert.eq(4,target.gold_market_reactions.countDocuments({window_id:'1D'}));
assert.eq(0,target.gold_market_reactions.countDocuments({event_type:'4'}));
assert.eq(80,target.gold_daily_summary.countDocuments({}));
assert.eq(0,target.gold_daily_summary.findOne({session:'2024-01-11'}).announcements.observed_effective_count);
''')


def test_reaction_windows_independent_adjusted_reference_and_targets(gold):
    sessions=seed(gold)
    gold.cli()
    gold.python(CONNECT+'''
import math
prices=list(db.silver_market_prices.find().sort('session',1))
lookup={p['session']:i for i,p in enumerate(prices)}
for row in db.gold_market_reactions.find():
    anchor=lookup['2024-01-10']; end=anchor+int(row['window_id'][0])-1
    assert row['anchor_session']=='2024-01-10'
    assert row['base_session']==prices[anchor-1]['session']
    assert row['end_session']==prices[end]['session']
    assert row['status']=='READY'
    expected=prices[end]['adjusted_close']/prices[anchor-1]['adjusted_close']-1
    assert math.isclose(row['adjusted_return'],expected,rel_tol=1e-12,abs_tol=1e-12)
    assert row['causal_attribution'] is False
''')


@pytest.mark.parametrize('stamp,expected_session,bucket',[
    ('2026-11-12T13:00:00Z','2026-11-12','PRE_OPEN'),
    ('2026-11-12T16:00:00Z','2026-11-12','INTRADAY'),
    ('2026-11-12T21:00:00Z','2026-11-13','AT_OR_AFTER_CLOSE'),
    ('2026-11-12T22:00:00Z','2026-11-13','AT_OR_AFTER_CLOSE'),
    ('2026-11-14T12:00:00Z','2026-11-16','NON_SESSION'),
    ('2026-11-26T12:00:00Z','2026-11-27','NON_SESSION'),
    ('2026-11-27T17:59:59Z','2026-11-27','INTRADAY'),
    ('2026-11-27T18:00:00Z','2026-11-30','AT_OR_AFTER_CLOSE'),
    ('2026-03-06T14:00:00Z','2026-03-06','PRE_OPEN'),
    ('2026-03-09T14:00:00Z','2026-03-09','INTRADAY'),
    ('2026-03-09T20:00:00Z','2026-03-10','AT_OR_AFTER_CLOSE'),
])
def test_calendar_independent_known_sessions(gold,stamp,expected_session,bucket):
    seed(gold)
    gold.js("target.silver_announcements.updateMany({},{$set:{published_at:new Date("+json.dumps(stamp)+")}});")
    gold.cli()
    gold.js('''
for(const row of target.gold_market_reactions.find({event_source:'nvidia'})){
 assert.eq('''+json.dumps(expected_session)+''',row.anchor_session);
 assert.eq('''+json.dumps(bucket)+''',row.timing_bucket);
 assert(row.adjusted_return===null);assert(row.status!=='READY');
}
''')


def test_dry_run_and_repeated_gold_preserve_all_business_documents(gold):
    seed(gold)
    before=gold.contents()
    gold.cli('--dry-run')
    assert before==gold.contents()
    silver=gold.contents(BUSINESS)
    gold.cli()
    generation=gold.value("target.etl_batches.findOne({_id:'pipeline-state'}).active_gold_generation")
    business=gold.contents([*BUSINESS,'gold_daily_summary','gold_market_reactions'])
    gold.cli()
    assert business==gold.contents([*BUSINESS,'gold_daily_summary','gold_market_reactions'])
    assert silver==gold.contents(BUSINESS)
    assert generation==gold.value("target.etl_batches.findOne({_id:'pipeline-state'}).active_gold_generation")
    before=gold.contents()
    gold.cli('--dry-run')
    assert before==gold.contents()


@pytest.mark.parametrize('field,value',[('silver_dirty',True),('review_required',True),('recovery_execution_id','interrupted-execution')])
def test_pipeline_readiness_gates(gold,field,value):
    seed(gold)
    gold.js('target.etl_batches.updateOne({_id:"pipeline-state"},{$set:{'+json.dumps(field)+':'+json.dumps(value)+'}});')
    result=gold.project.run(['run','--rm','--no-deps','transformer','--stage','gold'],check=False)
    assert result.returncode!=0
    gold.js("assert.eq(0,target.gold_daily_summary.countDocuments({}));assert.eq(null,target.etl_batches.findOne({_id:'pipeline-state'}).active_gold_generation);")


def test_existing_shared_writer_lock_prevents_gold(gold):
    seed(gold)
    gold.python(CONNECT+'''
from transformer.services.transformation_coordinator import writer_lock
from transformer.errors import LockBusy
with writer_lock(config.state_root):
    try: run_gold(config,db)
    except LockBusy: pass
    else: raise AssertionError('Gold bypassed shared writer lock')
assert db.gold_daily_summary.count_documents({})==0
''')


def test_failed_generation_preserves_previous_pointer_and_retry_retains_history(gold):
    seed(gold)
    gold.cli()
    gold.python(CONNECT+'''
old=db.etl_batches.find_one({'_id':'pipeline-state'})['active_gold_generation']
def fail(collection,count): raise RuntimeError('QA_SYNTHETIC_WRITE_INTERRUPTION')
try: run_gold(config,db,calculation_version='1.0.1',after_write=fail)
except Exception: pass
assert db.etl_batches.find_one({'_id':'pipeline-state'})['active_gold_generation']==old
assert db.gold_daily_summary.count_documents({'generation_id':old})==80
failed=set(db.gold_daily_summary.distinct('generation_id'))-{old}
assert failed, 'Fault seam must run after durable partial writes'
run_gold(config,db,calculation_version='1.0.1')
new=db.etl_batches.find_one({'_id':'pipeline-state'})['active_gold_generation']
assert new!=old and new not in failed
assert set(db.gold_daily_summary.distinct('generation_id')) >= failed|{old,new}
assert db.etl_batches.find_one({'_id':'pipeline-state'})['gold_refresh_pending'] is False
''')


@pytest.mark.parametrize('mutation',["db.etl_batches.update_one({'_id':'pipeline-state'},{'$inc':{'silver_revision':1}})",
    "db.silver_market_prices.update_one({'_id':'p0'},{'$set':{'close':111.0}})"])
def test_stale_publication_rejected_by_revision_or_fingerprint(gold,mutation):
    seed(gold)
    gold.cli()
    gold.python(CONNECT+'''
old=db.etl_batches.find_one({'_id':'pipeline-state'})['active_gold_generation']
def change():
    '''+mutation+'''
try: run_gold(config,db,calculation_version='1.0.1',before_publish=change)
except Exception: pass
assert db.etl_batches.find_one({'_id':'pipeline-state'})['active_gold_generation']==old
assert db.etl_batches.count_documents({'kind':'execution','stage':'gold','status':'FAILED'})>=1
assert db.etl_batches.find_one({'_id':'pipeline-state'})['gold_refresh_pending'] is True
''')


def test_corrupt_active_generation_is_not_skipped(gold):
    seed(gold)
    gold.cli()
    old=gold.value("target.etl_batches.findOne({_id:'pipeline-state'}).active_gold_generation")
    gold.js("target.gold_daily_summary.updateOne({session:'2024-01-02'},{$set:{adjusted_close:Double(999)}});")
    gold.cli()
    new=gold.value("target.etl_batches.findOne({_id:'pipeline-state'}).active_gold_generation")
    assert new!=old
    gold.js('assert.eq(80,target.gold_daily_summary.countDocuments({generation_id:'+json.dumps(new)+'}));')


def test_database_rejects_duplicate_gold_identities(gold):
    seed(gold)
    gold.cli()
    gold.js('''
for(const name of ['gold_daily_summary','gold_market_reactions']){
 // Server-side copying preserves BSON numeric types without shell conversion.
 let code;try{target[name].aggregate([{$limit:1},{$set:{_id:'duplicate-'+name}},
  {$merge:{into:name,on:'_id',whenMatched:'fail',whenNotMatched:'insert'}}]).toArray()}catch(error){code=error.code}
 assert(code===11000,'Expected duplicate-key code11000 for '+name+', got '+code);
}
''')


def test_actual_silver_gold_counts_events_and_end_to_end_idempotency(gold):
    # Existing immutable Bronze is mounted read-only ONLY for the Silver stage.
    gold.cli(stage='silver',root=ROOT/'data/bronze')
    silver=gold.contents(BUSINESS)
    gold.js("assert.eq(1758,target.silver_market_prices.countDocuments({}));assert.eq(1003,target.silver_sec_filings.countDocuments({}));assert.eq(20,target.silver_announcements.countDocuments({}));")
    # Empty Bronze mount proves Gold calculations depend on Silver only.
    before=gold.contents()
    gold.cli('--dry-run')
    assert before==gold.contents()
    gold.cli()
    gold.python(CONNECT+'''
import math
from collections import Counter
prices=list(db.silver_market_prices.find().sort('session',1))
filings=list(db.silver_sec_filings.find())
news=list(db.silver_announcements.find())
eligible=[f for f in filings if f['form'].strip().upper().removesuffix('/A') in {'8-K','10-K','10-Q'}]
generation=db.etl_batches.find_one({'_id':'pipeline-state'})['active_gold_generation']
query={'generation_id':generation}
rows=list(db.gold_daily_summary.find(query).sort('session',1))
reactions=list(db.gold_market_reactions.find(query))
assert len(rows)==len(prices)==1758
assert len(reactions)==3*(len(eligible)+len(news))
assert {r['session'] for r in rows}=={p['session'] for p in prices}
assert len({(r['event_source'],r['event_id'],r['window_id']) for r in reactions})==len(reactions)
assert Counter(r['window_id'] for r in reactions)=={w:len(eligible)+len(news) for w in ['1D','3D','5D']}
for session,expected in [('2026-11-12',-.043401),('2026-11-23',.314825),('2026-12-01',.027007)]:
    i=next(i for i,p in enumerate(prices) if p['session']==session)
    actual=prices[i]['adjusted_close']/prices[i-1]['adjusted_close']-1
    row=next(r for r in rows if r['session']==session)
    assert math.isclose(row['adjusted_return'],actual,rel_tol=1e-12)
    assert math.isclose(actual,expected,abs_tol=0.000001)
assert next(r for r in rows if r['session']=='2026-12-01')['announcements']['observed_effective_count']==6
for accession,day in [('0001045810-26-000082','2026-11-12'),('0001045810-26-000090','2026-11-23')]:
    filing=next(f for f in filings if f['accession_number']==accession)
    found=[r for r in reactions if r['event_source']=='sec' and r['event_id']==filing['_id']]
    assert len(found)==3 and all(r['anchor_session']==day for r in found)
form4=next(f for f in filings if f['accession_number']=='0001696841-26-000016')
assert form4['accepted_at'].isoformat().startswith('2026-11-23T21:54:28')
nextday=next(r for r in rows if r['session']=='2026-11-24')
assert form4['_id'] in nextday['sec']['record_ids']
# Independent session assignment uses the raw calendar schedule, not the
# production TradingCalendar wrapper. A final after-close filing is outside prices.
import pandas_market_calendars as mcal
from bisect import bisect_right
schedule=mcal.get_calendar('NASDAQ').schedule(start_date='2019-12-01',end_date='2027-01-15')
closes=[stamp.to_pydatetime() for stamp in schedule['market_close']]
sessions=[stamp.date().isoformat() for stamp in schedule.index]
price_days={p['session'] for p in prices}
for source,records,key in [('sec',filings,'accepted_at'),('announcements',news,'published_at')]:
    assigned=Counter(sessions[bisect_right(closes,record[key])] for record in records)
    assert sum(r[source]['observed_effective_count'] for r in rows)==sum(count for day,count in assigned.items() if day in price_days)
    for row in rows:assert row[source]['observed_effective_count']==assigned[row['session']]
    print('QA_REAL_OUTSIDE_MARKET',source,sum(count for day,count in assigned.items() if day not in price_days))
for row in rows:
    for value in row.values():
        if isinstance(value,float): assert math.isfinite(value)
print('QA_REAL_ELIGIBLE_FORMS',dict(Counter(f['form'] for f in eligible)))
print('QA_REAL_REACTIONS',len(reactions),dict(Counter(r['status'] for r in reactions)))
''')
    business=gold.contents([*BUSINESS,'gold_daily_summary','gold_market_reactions'])
    gold.cli()
    gold.cli(stage='all',root=ROOT/'data/bronze')
    assert business==gold.contents([*BUSINESS,'gold_daily_summary','gold_market_reactions'])
    assert silver==gold.contents(BUSINESS)

BUILD = CONNECT+'''
from datetime import datetime, timezone
from copy import deepcopy
from transformer.gold.aggregation import build_gold
prices=list(db.silver_market_prices.find().sort('session',1))
filings=list(db.silver_sec_filings.find())
announcements=list(db.silver_announcements.find())
processed=list(db.etl_processed_files.find())
state=db.etl_batches.find_one({'_id':'pipeline-state'})
def build(p=None,f=None,a=None,ledger=None):
    return build_gold(prices if p is None else p,filings if f is None else f,
        announcements if a is None else a,processed if ledger is None else ledger,
        state,'gold-independent-qa','execution-independent-qa',datetime.now(timezone.utc))
'''


@pytest.mark.parametrize('bad_value',['None','0.0','float("nan")'])
def test_undefined_price_metrics_are_null_not_zero_or_nonfinite(gold,bad_value):
    seed(gold)
    gold.python(BUILD+'''
prices[25]['adjusted_close']='''+bad_value+'''
daily,reactions,summary=build()
assert daily[25]['adjusted_return'] is None
assert daily[26]['adjusted_return'] is None
assert daily[25]['volatility20'] is None
assert daily[26]['volatility20'] is None
assert daily[25]['sma5_adjusted'] is None
''')


def test_zero_volume_denominator_and_missing_calendar_session(gold):
    seed(gold)
    gold.python(BUILD+'''
prices[25]['volume']=0
daily,_,_=build()
assert daily[26]['volume_change'] is None
missing=prices[10]['session'];following=prices[11]['session']
prices=[p for p in prices if p['session']!=missing]
daily,_,_=build()
row=next(r for r in daily if r['session']==following)
assert row['adjusted_return'] is None
assert row['volatility20'] is None
assert len(daily)==79
''')


def test_backward_looking_metrics_do_not_use_future_observations(gold):
    seed(gold)
    gold.python(BUILD+'''
original,_,_=build()
for row in prices[50:]:row['adjusted_close']*=10
changed,_,_=build()
metrics=['adjusted_return','return5_adjusted','return20_adjusted','sma5_adjusted','sma20_adjusted','sma60_adjusted','volatility20']
for before,after in zip(original[:50],changed[:50]):
    assert {k:before[k] for k in metrics}=={k:after[k] for k in metrics}
''')


def test_reaction_pending_future_and_missing_historical_reference(gold):
    seed(gold)
    gold.python(BUILD+'''
announcements[0]['published_at']=datetime(2024,1,2,13,tzinfo=timezone.utc)
# An event at the final available session has a 1D close, but no 3D/5D close.
last=prices[-1]['session']
announcements[1]['published_at']=datetime.fromisoformat(last+'T12:00:00+00:00')
_,reactions,_=build(f=[])
first=[r for r in reactions if r['event_id']==announcements[0]['_id']]
assert len(first)==3 and all(r['status']=='MISSING_REFERENCE' and r['adjusted_return'] is None for r in first)
lastrows={r['window_id']:r for r in reactions if r['event_id']==announcements[1]['_id']}
assert lastrows['1D']['status']=='READY'
assert lastrows['3D']['status']=='PENDING_PRICES' and lastrows['3D']['adjusted_return'] is None
assert lastrows['5D']['status']=='PENDING_PRICES' and lastrows['5D']['adjusted_return'] is None
''')


def test_unavailable_source_distinct_from_zero_observed_and_limited(gold):
    seed(gold)
    gold.python(BUILD+'''
daily,_,_=build(f=[],a=[],ledger=[x for x in processed if x['source']=='huggingface'])
assert len(daily)==80
for row in daily:
    for source in ['sec','announcements']:
        assert row[source]['observed_effective_count']==0
        assert row[source]['total_count'] is None
        assert row[source]['coverage']=='UNAVAILABLE'
''')


def test_recovery_of_crash_after_pointer_before_audit_completion(gold):
    seed(gold)
    gold.cli()
    gold.js('''
const pointer=target.etl_batches.findOne({_id:'pipeline-state'}).active_gold_generation;
target.etl_batches.updateOne({stage:'gold',gold_generation_id:pointer},{$set:{status:'RUNNING',completed_at:null,'gold_summary.published':false}});
''')
    before=gold.contents()
    gold.cli('--dry-run')
    assert before==gold.contents()
    business=gold.contents(['gold_daily_summary','gold_market_reactions'])
    gold.cli()
    assert business==gold.contents(['gold_daily_summary','gold_market_reactions'])
    gold.js('''
const pointer=target.etl_batches.findOne({_id:'pipeline-state'}).active_gold_generation;
const audit=target.etl_batches.findOne({stage:'gold',gold_generation_id:pointer});
assert.eq('COMPLETED',audit.status);assert.eq(true,audit.gold_summary.published);assert(audit.completed_at instanceof Date);
''')
