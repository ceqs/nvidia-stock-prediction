"""Opt-in read-only live API acceptance against the existing published Gold.

RUN_ANALYTICS_HTTP_TESTS=1 uses localhost HTTP and authenticated read-only mongosh
inspection. It never writes development data or initiates ETL/downloads.
"""
from collections import Counter
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import subprocess
from urllib.parse import quote

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(os.getenv('RUN_ANALYTICS_HTTP_TESTS') != '1',
    reason='set RUN_ANALYTICS_HTTP_TESTS=1 for read-only live API checks')
PATHS = ['/health','/ready','/api/v1/metadata','/api/v1/overview','/api/v1/market/history',
 '/api/v1/market/summary','/api/v1/events','/api/v1/events/{source}/{event_id}',
 '/api/v1/reactions','/api/v1/reactions/summary','/api/v1/pipeline/status',
 '/api/v1/pipeline/executions','/api/v1/pipeline/metrics',
 '/api/v1/pipeline/schedules','/api/v1/pipeline/schedules/{service}']


def inspect_gold():
    program = """
const connection=new Mongo('mongodb://127.0.0.1:27017');
const db=connection.getDB('nvidia_analytics');
if(!db.auth(process.env.MONGODB_DASHBOARD_USERNAME,process.env.MONGODB_DASHBOARD_PASSWORD))throw Error('Authentication failed');
const crypto=require('crypto');
const names=['gold_daily_summary','gold_market_reactions','etl_batches','etl_processed_files'];
const hashes={};for(const name of names){const rows=db[name].find({}).sort({_id:1}).toArray();hashes[name]=crypto.createHash('sha256').update(EJSON.stringify(rows,{relaxed:false})).digest('hex');}
const state=db.etl_batches.findOne({_id:'pipeline-state'});const filter={generation_id:state.active_gold_generation};
print('QA_DATA='+EJSON.stringify({state,hashes,ledgers:db.etl_processed_files.find({state:'COMPLETED',transformation_version:state.active_transformation_version}).toArray(),build:db.etl_batches.findOne({kind:'execution',stage:'gold',gold_generation_id:state.active_gold_generation}),daily:db.gold_daily_summary.find(filter).sort({session:1}).toArray(),reactions:db.gold_market_reactions.find(filter).sort({_id:1}).toArray()},{relaxed:true}));
"""
    result=subprocess.run(['docker','compose','exec','-T','mongodb','mongosh','--quiet','--nodb','/dev/stdin'],
        cwd=ROOT,input=program,capture_output=True,text=True,timeout=30)
    assert result.returncode==0, 'Read-only MongoDB acceptance inspection failed'
    return json.loads(next(line[8:] for line in result.stdout.splitlines() if line.startswith('QA_DATA=')))


@pytest.fixture(scope='module')
def baseline():
    data=inspect_gold()
    yield data
    assert inspect_gold()['hashes']==data['hashes'], 'API tests changed Gold/control database contents'


@pytest.fixture(scope='module')
def api():
    with httpx.Client(base_url=os.getenv('ANALYTICS_TEST_URL','http://127.0.0.1:8000'),timeout=20) as client:
        yield client


def get(api,path,**params):
    response=api.get(path,params=params)
    assert response.status_code==200, (path,response.status_code,response.text[:300])
    return response.json()


def identity(row):
    return row['event_source'],row['event_id']


def assert_number(actual,expected):
    if expected is None: assert actual is None
    else: assert math.isclose(actual,expected,rel_tol=1e-12,abs_tol=1e-10)


@pytest.mark.parametrize('path',['/health','/ready','/docs','/redoc','/openapi.json'])
def test_public_health_and_documentation(api,path):
    assert api.get(path).status_code==200


def test_versioned_openapi_matches_checked_in_contract(api):
    spec=get(api,'/openapi.json')
    assert spec['info']['title']=='NVDA Intelligence Analytics API'
    assert set(PATHS)<=set(spec['paths'])
    for path in PATHS: assert 'get' in spec['paths'][path]
    assert not any(method in methods for methods in spec['paths'].values() for method in ['post','put','patch','delete'])
    assert spec==json.loads((ROOT/'contracts/analytics-api/openapi.json').read_text())


def test_metadata_and_overview_match_published_gold(api,baseline):
    metadata=get(api,'/api/v1/metadata'); overview=get(api,'/api/v1/overview')
    generation=baseline['state']['active_gold_generation']
    assert metadata['meta']['generation_id']==overview['meta']['generation_id']==generation
    assert metadata['data']['market_start']==baseline['daily'][0]['session']
    assert metadata['data']['market_end']==baseline['daily'][-1]['session']
    assert metadata['data']['csv_export_allowed'] is False
    rows=baseline['reactions']; counts=overview['data']['counts']
    assert counts['market_sessions']==len(baseline['daily'])
    assert counts['eligible_events']==len({identity(r) for r in rows})
    assert counts['reactions']==len(rows)
    assert counts['completed_reactions']==sum(r['status']=='READY' for r in rows)
    assert counts['pending_reactions']==sum(r['status']=='PENDING_PRICES' for r in rows)
    for key in ['close','adjusted_close','adjusted_return','volume','volatility20']:
        assert_number(overview['data']['latest'][key],baseline['daily'][-1][key])


def test_market_pagination_stable_complete_and_unique(api,baseline):
    generation=baseline['state']['active_gold_generation']; rows=[]
    first=get(api,'/api/v1/market/history',generation_id=generation,page_size=1000)
    for page in range(1,first['pagination']['total_pages']+1):
        response=first if page==1 else get(api,'/api/v1/market/history',generation_id=generation,page_size=1000,page=page)
        assert response['meta']['generation_id']==generation
        rows.extend(response['data'])
    assert len(rows)==len(baseline['daily'])==len({r['session'] for r in rows})
    assert [r['session'] for r in rows]==[r['session'] for r in baseline['daily']]
    for actual,expected in zip(rows,baseline['daily']):
        for field in ['open','high','low','close','adjusted_close','volume','adjusted_return','sma20_adjusted','volatility20']:
            assert_number(actual[field],expected[field])


def test_market_range_statistics_independent(api,baseline):
    start,end='2026-11-12','2026-11-23'
    expected=[r for r in baseline['daily'] if start<=r['session']<=end]
    actual=get(api,'/api/v1/market/history',start=start,end=end)['data']
    assert [r['session'] for r in actual]==[r['session'] for r in expected]
    summary=get(api,'/api/v1/market/summary',start=start,end=end)['data']
    assert summary['sessions']==len(expected)
    assert_number(summary['period_return'],expected[-1]['adjusted_close']/expected[0]['adjusted_close']-1)
    assert_number(summary['highest_price'],max(r['high'] for r in expected))
    assert_number(summary['lowest_price'],min(r['low'] for r in expected))
    assert_number(summary['average_volume'],sum(r['volume'] for r in expected)/len(expected))
    assert summary['positive_sessions']==sum(r['adjusted_return'] is not None and r['adjusted_return']>0 for r in expected)
    assert summary['negative_sessions']==sum(r['adjusted_return'] is not None and r['adjusted_return']<0 for r in expected)


def test_empty_market_range_has_null_metrics(api):
    history=get(api,'/api/v1/market/history',start='1900-01-01',end='1900-01-02')
    assert history['data']==[] and history['pagination']['total']==0
    summary=get(api,'/api/v1/market/summary',start='1900-01-01',end='1900-01-02')['data']
    assert summary['sessions']==0 and summary['period_return'] is None


@pytest.mark.parametrize('path,params',[
 ('/api/v1/market/history',{'page':0}),('/api/v1/market/history',{'page_size':2001}),
 ('/api/v1/market/history',{'start':'bad'}),('/api/v1/market/history',{'start':'2026-12-01','end':'2026-11-01'}),
 ('/api/v1/events',{'source':'other'}),('/api/v1/events',{'q':'x'*201}),
 ('/api/v1/reactions',{'window':'7D'}),('/api/v1/reactions',{'status':'FAKE'})])
def test_invalid_filters_structured_errors(api,path,params):
    response=api.get(path,params=params)
    assert response.status_code==422
    assert response.json()['error']['code']=='INVALID_REQUEST'


def test_generation_conflict_never_exposes_unpublished_rows(api):
    response=api.get('/api/v1/market/history',params={'generation_id':'qa-unpublished-generation'})
    assert response.status_code==409
    assert response.json()['error']['code']=='GENERATION_CHANGED'


def test_events_deduplicate_windows_and_filter(api,baseline):
    events=get(api,'/api/v1/events',page_size=2000)['data']
    assert len(events)==len({identity(r) for r in events})==len({identity(r) for r in baseline['reactions']})
    assert [e['event_at'] for e in events]==sorted([e['event_at'] for e in events],reverse=True)
    for source in ['sec','nvidia']:
        filtered=get(api,'/api/v1/events',source=source,page_size=2000)['data']
        assert {identity(e) for e in filtered}=={identity(e) for e in events if e['event_source']==source}
    q=get(api,'/api/v1/events',q='.*',page_size=2000)
    assert q['pagination']['total']==0, 'Search must use literal strings, not regex operators'


def test_actual_corporate_events_discoverable_and_details(api):
    for day in ['2026-11-12','2026-11-23']:
        rows=get(api,'/api/v1/events',source='nvidia',start=day,end=day,q='CEO')['data']
        assert rows, 'Known CEO events must be discoverable without injected records'
        event=rows[0];detail=get(api,'/api/v1/events/'+event['event_source']+'/'+quote(event['event_id'],safe=''))['data']
        assert detail['event_id']==event['event_id']
        assert {r['window_id'] for r in detail['reactions']}=={'1D','3D','5D'}
    missing=api.get('/api/v1/events/sec/nonexistent-event')
    assert missing.status_code==404 and missing.json()['error']['code']=='NOT_FOUND'


def test_reactions_status_filters_and_numeric_accuracy(api,baseline):
    response=get(api,'/api/v1/reactions',page_size=2000)
    expected={(identity(r),r['window_id']):r for r in baseline['reactions']}
    assert len(response['data'])==len(expected)
    for row in response['data']:
        stored=expected[(identity(row),row['window_id'])]
        assert row['status']==stored['status']
        assert_number(row['adjusted_return'],stored['adjusted_return'])
        if row['status']!='READY':assert row['adjusted_return'] is None
    pending=get(api,'/api/v1/reactions',status='PENDING_PRICES',page_size=2000)['data']
    assert len(pending)==sum(r['status']=='PENDING_PRICES' for r in baseline['reactions']) and all(r['adjusted_return'] is None for r in pending)
    for window in ['1D','3D','5D']:
        rows=get(api,'/api/v1/reactions',window=window,page_size=2000)['data']
        assert len(rows)==sum(r['window_id']==window for r in baseline['reactions']) and all(r['window_id']==window for r in rows)


def test_reaction_summary_independent(api,baseline):
    for window in ['1D','3D','5D']:
        rows=[r for r in baseline['reactions'] if r['window_id']==window]
        values=[r['adjusted_return'] for r in rows if r['status']=='READY']
        summary=get(api,'/api/v1/reactions/summary',window=window)['data']
        assert summary['total']==len(rows)
        assert summary['completed_count']==len(values)
        assert summary['pending_count']==sum(r['status']=='PENDING_PRICES' for r in rows)
        assert_number(summary['mean_return'],sum(values)/len(values))
        assert summary['positive_count']==sum(v>0 for v in values)
        assert summary['negative_count']==sum(v<0 for v in values)


def test_pipeline_metrics_are_derived_with_count_provenance(api,baseline):
    state=get(api,'/api/v1/pipeline/status')['data']
    assert state['active_gold_generation']==baseline['state']['active_gold_generation']
    assert not state['silver_dirty'] and state['recovery_execution_id'] is None
    metrics=get(api,'/api/v1/pipeline/metrics')['data']
    assert metrics['gold_documents']==len(baseline['daily'])+len(baseline['reactions'])
    latest={}
    for row in baseline['ledgers']:
        if row['source'] not in latest or str(row['source_extracted_at'])>str(latest[row['source']]['source_extracted_at']):
            latest[row['source']]=row
    assert metrics['bronze_records']==sum(row['record_count'] for row in latest.values())
    summary=json.loads(baseline['build']['summary'])
    expected_silver=summary['daily_count']+sum(summary['effective_event_counts'].values())+len(summary['unmapped_events'])
    assert metrics['silver_records']==expected_silver
    assert metrics['unique_processed_snapshots']==len({(r['source'],r['sha256']) for r in baseline['ledgers']})
    assert metrics['count_basis'] and metrics['limitations']
    executions=get(api,'/api/v1/pipeline/executions')['data']
    assert executions and all(e['execution_id']!='pipeline-state' for e in executions)


def test_no_filesystem_paths_secrets_or_write_routes(api):
    for path in ['/api/v1/metadata','/api/v1/overview','/api/v1/pipeline/status','/api/v1/pipeline/executions','/api/v1/pipeline/metrics',
 '/api/v1/pipeline/schedules','/api/v1/pipeline/schedules/extractor']:
        text=api.get(path).text
        assert not any(value in text for value in ['/data/bronze','/Users/','MONGODB_DASHBOARD_PASSWORD','Traceback'])
    assert api.post('/api/v1/events',json={}).status_code==405


def test_runtime_frontend_isolation_and_readonly_backend_credentials():
    """Inspect deployment privately; never print expanded environment values."""
    import ast
    import hmac
    import tomllib
    config_result=subprocess.run(['docker','compose','config','--format','json'],cwd=ROOT,capture_output=True,text=True,timeout=30)
    assert config_result.returncode==0, 'Compose configuration inspection failed'
    services=json.loads(config_result.stdout)['services']
    frontend=services['dashboard'];backend=services['analytics-api'];database=services['mongodb']
    assert not set(frontend.get('networks',{}))&set(database.get('networks',{})), 'Dashboard shares a direct database network'
    assert not frontend.get('volumes'), 'Dashboard must not mount Bronze/database files'
    assert not any('MONGO' in key or 'PASSWORD' in key or 'SEC_USER_AGENT' in key for key in frontend.get('environment',{}))
    assert 'extractor' not in frontend.get('depends_on',{}) and 'transformer' not in frontend.get('depends_on',{})
    credentials_match=all(hmac.compare_digest(str(backend['environment'].get(key,'')),str(database['environment'].get(other,'')))
        for key,other in [('MONGODB_USERNAME','MONGODB_DASHBOARD_USERNAME'),('MONGODB_PASSWORD','MONGODB_DASHBOARD_PASSWORD')])
    assert credentials_match, 'API must use the existing read-only account'
    deps=tomllib.loads((ROOT/'services/dashboard/pyproject.toml').read_text())['project']['dependencies']
    assert not any('pymongo' in dep.lower() or 'motor' in dep.lower() for dep in deps)
    for path in (ROOT/'services/dashboard/src').rglob('*.py'):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node,ast.Import):assert not any(item.name.startswith(('pymongo','motor')) for item in node.names)
            if isinstance(node,ast.ImportFrom):assert not (node.module or '').startswith(('pymongo','motor'))
