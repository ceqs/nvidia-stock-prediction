from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from pymongo.errors import ServerSelectionTimeoutError
from analytics_api.main import create_app
from analytics_api.config import Settings

STAMP=datetime(2026,11,23,13,55,tzinfo=timezone.utc)
class Repository:
    def __init__(self):
        self.state={'active_gold_generation':'gold:qa','active_transformation_version':'1.0.0','active_calculation_version':'1.0.0',
                    'active_silver_generation':'silver:qa','silver_dirty':False,'review_required':False,'gold_refresh_pending':False,'recovery_execution_id':None}
        self.prices=[{'session':day,'symbol':'NVDA','open':value-1.,'high':value+2.,'low':value-2.,'close':value,'adjusted_close':value,
                     'volume':1000+i*10,'adjusted_return':None if i==0 else .1,'sec':{'observed_effective_count':1,'coverage':'LIMITED','total_count':None},
                     'announcements':{'observed_effective_count':1,'coverage':'LIMITED','total_count':None},
                     'coverage':{'sec':{'coverage':'LIMITED','latest_manifest_path':'/private/never-public'}}}
                    for i,(day,value) in enumerate([('2026-11-20',100.),('2026-11-23',110.)])]
        self.rows=[{'generation_id':'gold:qa','event_source':source,'event_id':identity,'event_type':form,'event_title':title,
            'event_at':STAMP,'anchor_session':'2026-11-23','timing_bucket':'PRE_OPEN','window_id':window,'base_session':'2026-11-20',
            'base_adjusted_close':100.,'end_session':'2026-11-23','end_adjusted_close':None if window=='5D' else 110.,
            'adjusted_return':None if window=='5D' else .1,'status':'PENDING_PRICES' if window=='5D' else 'READY','quality_flags':[],
            'lineage':{'private_path':'/private/never-public'}}
            for source,identity,form,title in [('sec','sec:0001045810:0001045810-26-000090','8-K',None),('nvidia','nvidia:abc','PRESS_RELEASE','CEO reinstatement')]
            for window in ['1D','3D','5D']]
    def ping(self):pass
    def pipeline(self):return deepcopy(self.state)
    def market(self,generation):assert generation=='gold:qa';return deepcopy(self.prices)
    def reactions(self,generation):assert generation=='gold:qa';return deepcopy(self.rows)
    def build(self,generation):return {'summary':json.dumps({'daily_count':2,'effective_event_counts':{'sec':1,'nvidia':1},'unmapped_events':[]})}
    def processed(self,version):
        return [{'source':s,'sha256':s,'record_count':n,'rejected_records':0,'source_extracted_at':STAMP}
                for s,n in [('huggingface',2),('sec',1),('nvidia',1)]]
    def executions(self):return [{'_id':'qa','stage':'gold','status':'COMPLETED','started_at':STAMP,'completed_at':STAMP,'summary':'/private/never-public'}]

@pytest.fixture
def repository():return Repository()
@pytest.fixture
def client(repository):
    with TestClient(create_app(repository)) as client:yield client

@pytest.mark.parametrize('path',['/health','/ready','/api/v1/metadata','/api/v1/overview','/api/v1/market/history','/api/v1/market/summary',
    '/api/v1/events','/api/v1/events/sec/sec:0001045810:0001045810-26-000090','/api/v1/reactions','/api/v1/reactions/summary',
    '/api/v1/pipeline/status','/api/v1/pipeline/executions','/api/v1/pipeline/metrics','/docs','/redoc','/openapi.json'])
def test_endpoint_contracts(client,path):
    response=client.get(path);assert response.status_code==200,response.text
    assert '/private/never-public' not in response.text

def test_deduplicated_events_and_detail(client):
    result=client.get('/api/v1/events').json();assert result['pagination']['total']==2
    assert result['data'][0]['windows']==['1D','3D','5D']
    assert client.get('/api/v1/events?q=CEO').json()['pagination']['total']==1
    assert client.get('/api/v1/events?q=.*').json()['pagination']['total']==0
    detail=client.get('/api/v1/events/nvidia/nvidia:abc').json()['data']
    assert len(detail['reactions'])==3 and detail['source_url'] is None
    assert client.get('/api/v1/events/nvidia/missing').status_code==404

def test_numerics_null_and_summary(client):
    summary=client.get('/api/v1/market/summary').json()['data'];assert summary['period_return']==pytest.approx(.1)
    assert summary['highest_price']==112. and summary['average_volume']==1005.
    summary=client.get('/api/v1/reactions/summary').json()['data'];assert summary['total']==6 and summary['completed_count']==4 and summary['pending_count']==2
    pending=client.get('/api/v1/reactions?window=5D').json()['data'];assert all(r['adjusted_return'] is None for r in pending)

def test_filtering_and_stable_pagination(client):
    assert client.get('/api/v1/market/history?start=2026-11-23&end=2026-11-23').json()['pagination']['total']==1
    first=client.get('/api/v1/events?page_size=1').json()['data'];second=client.get('/api/v1/events?page_size=1&page=2').json()['data'];assert first!=second
    assert client.get('/api/v1/events?source=sec&event_type=8-k').json()['pagination']['total']==1
    assert client.get('/api/v1/reactions?status=PENDING_PRICES').json()['pagination']['total']==2

@pytest.mark.parametrize('query',['page=0','page_size=2001','start=bad','start=2026-11-24&end=2026-11-20','source=bad','window=4D','q='+'a'*201])
def test_invalid_requests(client,query):
    response=client.get('/api/v1/reactions?'+query);assert response.status_code==422;assert response.json()['error']['code']=='INVALID_REQUEST'

def test_generation_boundaries(client,repository):
    assert client.get('/api/v1/market/history?generation_id=unpublished').status_code==409
    repository.state['silver_dirty']=True;repository.state['recovery_execution_id']='recovery'
    response=client.get('/api/v1/overview?generation_id=gold:qa');assert response.status_code==200
    assert any('recovery' in s for s in response.json()['meta']['warnings'])
    repository.state['active_gold_generation']=None
    assert client.get('/api/v1/metadata').status_code==200
    assert client.get('/api/v1/overview').status_code==503
    assert client.get('/ready').status_code==503

def test_database_failures_sanitized(repository):
    def fail():raise ServerSelectionTimeoutError('SECRET mongodb://private:password@host /private/config')
    repository.pipeline=fail
    with TestClient(create_app(repository)) as client:
        response=client.get('/api/v1/overview');assert response.status_code==503
        assert 'SECRET' not in response.text and 'password' not in response.text

def test_operational_provenance_no_write_interface(client,repository):
    original=deepcopy(repository.__dict__)
    result=client.get('/api/v1/pipeline/metrics').json()['data'];assert result['bronze_records']==4 and result['silver_records']==4
    assert result['gold_documents']==8 and result['unique_processed_snapshots']==3
    assert 'published' in result['count_basis'] and result['limitations']
    assert repository.__dict__==original

def test_no_reliable_summary_returns_null(client,repository):
    repository.build=lambda generation:{'summary':'not json'}
    assert client.get('/api/v1/pipeline/metrics').json()['data']['silver_records'] is None

def test_openapi_and_secret_safe_settings():
    spec=create_app(Repository()).openapi();assert spec['info']['title']=='NVDA Intelligence Analytics API'
    assert len(spec['paths'])==15
    assert spec==json.loads((Path(__file__).parents[1]/'openapi.json').read_text())
    assert 'sensitive' not in repr(Settings(password='sensitive'))

def test_published_version_is_not_active_silver_version(client,repository):
    repository.state['active_transformation_version']='2.0.0'
    repository.state['active_calculation_version']='2.0.0'
    repository.state['gold_refresh_pending']=True
    for row in repository.prices:
        row['lineage']={'transformation_version':'1.0.0'}
        row['calculation_version']='1.0.0'
    metadata=client.get('/api/v1/metadata').json()['meta']
    assert metadata['transformation_version']=='1.0.0' and metadata['calculation_version']=='1.0.0'
    assert client.get('/api/v1/pipeline/status').json()['data']['active_transformation_version']=='2.0.0'

def test_unexpected_error_and_http_errors_are_sanitized(repository,capsys):
    def fail():raise RuntimeError('PRIVATE_SECRET password=never-log-this')
    repository.pipeline=fail
    with TestClient(create_app(repository)) as client:
        response=client.get('/api/v1/overview');assert response.status_code==500
        assert 'PRIVATE_SECRET' not in response.text
        assert client.get('/missing').json()['error']['code']=='NOT_FOUND'
        assert client.post('/api/v1/overview').json()['error']['code']=='METHOD_NOT_ALLOWED'
    captured=capsys.readouterr();assert 'PRIVATE_SECRET' not in captured.out+captured.err
