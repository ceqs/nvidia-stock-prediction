"""Independent API failure/publication tests with a bounded in-memory repository.

No network, source downloads, real database writes or production fallback paths.
"""
from copy import deepcopy
from datetime import datetime, timezone
import importlib
import json
import os
from pathlib import Path
import sys

import pytest

ROOT=Path(__file__).resolve().parents[2]
pytestmark=pytest.mark.skipif(os.getenv('RUN_ANALYTICS_ISOLATED_TESTS')!='1',reason='set RUN_ANALYTICS_ISOLATED_TESTS=1 in API environment')
NOW=datetime(2026,1,6,14,tzinfo=timezone.utc)


class ReadRepository:
    def __init__(self):
        self.calls=[];self.pipeline_reads=0;self.failure=False
        self.state={'_id':'pipeline-state','active_gold_generation':'published-a','active_calculation_version':'1.0.0',
            'active_transformation_version':'1.0.0','active_silver_generation':'silver:1.0.0','silver_revision':1,
            'silver_dirty':False,'gold_refresh_pending':False,'recovery_execution_id':None,'review_required':False,'updated_at':NOW}
        counter={'observed_effective_count':0,'total_count':None,'coverage':'LIMITED'}
        self.daily=[{'generation_id':'published-a','symbol':'NVDA','session':day,'open':price-1,'high':price+2,'low':price-2,
            'close':price,'adjusted_close':price/2,'volume':100+i,'adjusted_return':None if i==0 else .1,
            'sec':deepcopy(counter),'announcements':deepcopy(counter),'coverage':{'huggingface':{'coverage':'LIMITED'}},
            'file_path':'/private/do-not-expose','password':'SYNTHETIC_DO_NOT_EXPOSE'} for i,(day,price) in enumerate([('2026-01-05',100.),('2026-01-06',110.)])]
        self.daily.append({**deepcopy(self.daily[-1]),'generation_id':'unpublished-b','close':9999.})
        self.events=[{'generation_id':'published-a','event_source':'nvidia','event_id':'fixture-event','event_type':'PRESS_RELEASE',
            'event_title':'Synthetic demonstration','event_at':NOW,'anchor_session':'2026-01-06','timing_bucket':'PRE_OPEN',
            'window_id':window,'status':'READY' if window=='1D' else 'PENDING_PRICES','adjusted_return':.1 if window=='1D' else None,
            'base_adjusted_close':50.,'end_adjusted_close':55. if window=='1D' else None,'base_session':'2026-01-05',
            'end_session':'2026-01-06','quality_flags':[],'causal_attribution':False} for window in ['1D','3D','5D']]
    def ping(self):
        if self.failure:
            from pymongo.errors import ServerSelectionTimeoutError
            raise ServerSelectionTimeoutError('mongodb://username:secret@private-host /private/db Traceback')
    def pipeline(self):self.ping();self.pipeline_reads+=1;return deepcopy(self.state)
    def market(self,generation):self.calls.append(('market',generation));return [deepcopy(r) for r in self.daily if r['generation_id']==generation]
    def reactions(self,generation):self.calls.append(('reactions',generation));return [deepcopy(r) for r in self.events if r['generation_id']==generation]
    def build(self,generation):
        return {'_id':'build-fixture','kind':'execution','stage':'gold','status':'COMPLETED','gold_generation_id':generation,
            'gold_summary':{'daily_count':2,'reaction_count':3,'published':True},
            'summary':json.dumps({'daily_count':2,'effective_event_counts':{'sec':0,'nvidia':1},'unmapped_events':[]}),
            'started_at':NOW,'completed_at':NOW}
    def executions(self):return []
    def processed(self,version):return []


@pytest.fixture
def isolated():
    sys.path.insert(0,str(ROOT/'services/analytics-api/src'))
    from fastapi.testclient import TestClient
    from analytics_api.main import create_app
    repo=ReadRepository()
    with TestClient(create_app(repository=repo)) as client:yield client,repo


def test_active_generation_is_resolved_once_and_unpublished_rows_excluded(isolated):
    client,repo=isolated
    response=client.get('/api/v1/market/history');assert response.status_code==200
    payload=response.json();assert payload['meta']['generation_id']=='published-a'
    assert len(payload['data'])==2 and all(r['close']!=9999 for r in payload['data'])
    assert repo.pipeline_reads==1
    assert all(g=='published-a' for _,g in repo.calls)
    assert 'SYNTHETIC_DO_NOT_EXPOSE' not in response.text and '/private/' not in response.text


def test_generation_change_rejects_stale_client_pin(isolated):
    client,repo=isolated
    repo.state['active_gold_generation']='newly-published'
    response=client.get('/api/v1/market/history',params={'generation_id':'published-a'})
    assert response.status_code==409 and response.json()['error']['code']=='GENERATION_CHANGED'
    assert not repo.calls


def test_missing_publication_has_readiness_error_and_metadata_availability(isolated):
    client,repo=isolated;repo.state['active_gold_generation']=None
    for path in ['/ready','/api/v1/overview','/api/v1/market/history','/api/v1/events','/api/v1/reactions']:
        response=client.get(path);assert response.status_code==503
        assert response.json()['error']['code']=='GOLD_NOT_PUBLISHED'
    metadata=client.get('/api/v1/metadata');assert metadata.status_code==200
    assert metadata.json()['meta']['generation_id'] is None
    assert client.get('/api/v1/pipeline/status').status_code==200


@pytest.mark.parametrize('field,value',[('silver_dirty',True),('gold_refresh_pending',True),('recovery_execution_id','interrupted-execution'),('review_required',True)])
def test_published_generation_remains_available_with_readiness_warnings(isolated,field,value):
    client,repo=isolated;repo.state[field]=value
    response=client.get('/api/v1/overview');assert response.status_code==200
    assert response.json()['meta']['generation_id']=='published-a'
    warnings=' '.join(response.json()['meta']['warnings']).lower()
    expected='recovery' if field in ('silver_dirty','recovery_execution_id') else 'refresh' if field=='gold_refresh_pending' else 'review'
    assert expected in warnings


def test_database_failure_sanitized_while_liveness_remains_available(isolated):
    client,repo=isolated;repo.failure=True
    assert client.get('/health').status_code==200
    for path in ['/ready','/api/v1/metadata','/api/v1/market/history','/api/v1/pipeline/status']:
        response=client.get(path);assert response.status_code==503
        assert response.json()['error']['code']=='DATABASE_UNAVAILABLE'
        assert not any(term in response.text for term in ['username','secret','private-host','/private/','Traceback'])


def test_pending_nulls_and_empty_source_do_not_become_zero_returns(isolated):
    client,repo=isolated
    response=client.get('/api/v1/reactions',params={'status':'PENDING_PRICES'})
    assert response.status_code==200 and len(response.json()['data'])==2
    assert all(r['adjusted_return'] is None for r in response.json()['data'])
    summary=client.get('/api/v1/reactions/summary',params={'source':'sec'}).json()['data']
    assert summary['total']==0 and summary['mean_return'] is None


def test_event_list_is_one_row_per_source_event_not_reaction_window(isolated):
    client,repo=isolated
    response=client.get('/api/v1/events').json()
    assert response['pagination']['total']==1 and len(response['data'])==1
    assert set(response['data'][0]['windows'])=={'1D','3D','5D'}


def test_unavailable_operational_evidence_is_null_not_invented(isolated):
    client,repo=isolated;repo.build=lambda generation:None
    response=client.get('/api/v1/pipeline/metrics');assert response.status_code==200
    data=response.json()['data'];assert data['silver_records'] is None
    assert data['limitations'] and data['count_basis']


def test_metadata_versions_describe_published_gold_not_newer_silver(isolated):
    client,repo=isolated
    repo.state['active_transformation_version']='2.0.0';repo.state['active_calculation_version']='2.0.0';repo.state['gold_refresh_pending']=True
    for row in repo.daily:
        row['calculation_version']='1.0.0';row['lineage']={'transformation_version':'1.0.0'}
    result=client.get('/api/v1/metadata').json()
    assert result['meta']['transformation_version']=='1.0.0'
    assert result['meta']['calculation_version']=='1.0.0'


def test_scheduler_monitoring_remains_available_during_database_failure(isolated, monkeypatch, tmp_path):
    client, repo = isolated
    repo.failure = True
    monkeypatch.setenv('SCHEDULER_STATUS_ROOT', str(tmp_path))
    response = client.get('/api/v1/pipeline/schedules')
    assert response.status_code == 200
    assert {row['service'] for row in response.json()['data']} == {'extractor', 'transformer'}
    assert all(row['health'] == 'UNAVAILABLE' for row in response.json()['data'])
    assert response.json()['meta']['generation_id'] is None
    assert repo.pipeline_reads == 0


@pytest.mark.parametrize('service', ['extractor', 'transformer'])
def test_scheduler_status_partial_success_freshness_and_sanitized_errors(isolated, monkeypatch, tmp_path, service):
    client, repo = isolated
    monkeypatch.setenv('SCHEDULER_STATUS_ROOT', str(tmp_path))
    current = datetime.now(timezone.utc).isoformat()
    document = {'schema_version':'1.0', 'service':service, 'enabled':True, 'scheduler_running':True,
        'timezone':'Europe/Madrid', 'heartbeat_at':current, 'status':'PARTIAL', 'pending_work':True,
        'last_error':'mongodb://private:secret@host /private/location', 'consecutive_failures':1,
        'jobs':[{'id':'huggingface' if service=='extractor' else 'silver', 'status':'UNCHANGED',
                 'latest_source_at':'2024-01-03', 'last_success_at':current}], 'history':[]}
    path = tmp_path / (service + '.json')
    path.write_text(json.dumps(document))
    response = client.get('/api/v1/pipeline/schedules/' + service)
    assert response.status_code == 200
    data = response.json()['data']
    assert data['health'] == 'HEALTHY' and data['status'] == 'PARTIAL'
    assert data['jobs'][0]['latest_source_at'] == '2024-01-03'
    assert data['last_error'] == 'OPERATION_FAILED'
    assert 'private' not in response.text and 'secret' not in response.text
    document['heartbeat_at'] = '2020-01-01T00:00:00Z'
    path.write_text(json.dumps(document))
    assert client.get('/api/v1/pipeline/schedules/' + service).json()['data']['health'] == 'STALE'
    document.update(heartbeat_at=current, enabled=False, scheduler_running=False, status='DISABLED')
    path.write_text(json.dumps(document))
    assert client.get('/api/v1/pipeline/schedules/' + service).json()['data']['health'] == 'DISABLED'


@pytest.mark.parametrize('content', ['{', '{"service":"extractor"}', 'x' * (1024*1024+1)])
def test_invalid_scheduler_file_is_unavailable_without_internal_details(isolated, monkeypatch, tmp_path, content):
    client, repo = isolated
    monkeypatch.setenv('SCHEDULER_STATUS_ROOT', str(tmp_path))
    (tmp_path / 'extractor.json').write_text(content)
    response = client.get('/api/v1/pipeline/schedules/extractor')
    assert response.status_code == 200
    assert response.json()['data']['health'] == 'UNAVAILABLE'
    assert str(tmp_path) not in response.text
