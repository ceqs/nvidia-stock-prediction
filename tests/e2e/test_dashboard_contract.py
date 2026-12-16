"""Independent dashboard client/formatting checks; synthetic responses stay in tests."""
from datetime import date
import importlib
import os
from pathlib import Path
import sys

import httpx
import pytest

ROOT=Path(__file__).resolve().parents[2]
pytestmark=pytest.mark.skipif(os.getenv('RUN_DASHBOARD_TESTS')!='1',reason='set RUN_DASHBOARD_TESTS=1 in dashboard environment')

@pytest.fixture(scope='module')
def modules():
    sys.path.insert(0,str(ROOT/'services/dashboard/src'))
    return importlib.import_module('nvda_dashboard.client'),importlib.import_module('nvda_dashboard.formatting')


def test_client_preserves_generation_query_and_numeric_nulls(modules):
    client,_=modules; requests=[]
    def respond(request):
        requests.append(request)
        return httpx.Response(200,json={'data':{'value':0.31482510149469656,'pending':None},'meta':{'generation_id':'published'}})
    result=client.APIClient('http://fixture.invalid/api/v1',transport=httpx.MockTransport(respond)).get('overview',{'generation_id':'published','start':'2026-11-23','source':None})
    assert result['data']['pending'] is None and result['data']['value']==0.31482510149469656
    assert requests[0].url.params['generation_id']=='published'
    assert requests[0].url.path=='/api/v1/overview' and 'source' not in requests[0].url.params


def test_client_retry_is_bounded_and_preserves_retry_after(modules):
    client,_=modules; attempts=[]; pauses=[]
    def respond(request):
        attempts.append(request)
        return httpx.Response(503,headers={'Retry-After':'0.5'},json={'error':{'message':'internal private error'}})
    with pytest.raises(client.APIError):client.APIClient('http://fixture.invalid',transport=httpx.MockTransport(respond),sleep=pauses.append).get('metadata')
    assert len(attempts)==3 and pauses==[0.5,0.5]


def test_client_timeout_is_sanitized_without_fallback(modules):
    client,_=modules; attempts=[]
    def fail(request):
        attempts.append(request);raise httpx.ReadTimeout('mongodb://private:password@db /private/path',request=request)
    with pytest.raises(client.APIError) as error:client.APIClient('http://fixture.invalid',transport=httpx.MockTransport(fail),sleep=lambda _:None).get('metadata')
    assert len(attempts)==3 and 'password' not in str(error.value) and '/private/' not in str(error.value)


@pytest.mark.parametrize('status',[409,404,500])
def test_client_structured_failures_do_not_render_raw_server_text(modules,status):
    client,_=modules
    transport=httpx.MockTransport(lambda r:httpx.Response(status,text='Traceback secret credential'))
    with pytest.raises(client.APIError) as error:client.APIClient('http://fixture.invalid',transport=transport,sleep=lambda _:None).get('events')
    assert 'secret' not in str(error.value) and 'Traceback' not in str(error.value)
    if status==409:assert error.value.code=='GENERATION_CHANGED'


def test_client_rejects_mixed_generation_success_response(modules):
    client,_=modules
    transport=httpx.MockTransport(lambda r:httpx.Response(200,json={'data':[],'meta':{'generation_id':'new'}}))
    with pytest.raises(client.APIError) as error:client.APIClient('http://fixture.invalid',transport=transport).get('market/history',{'generation_id':'old'})
    assert error.value.code=='GENERATION_CHANGED'


@pytest.mark.parametrize('payload',[{},[],{'data':[],'meta':[]}])
def test_client_malformed_envelopes_fail_cleanly(modules,payload):
    client,_=modules
    transport=httpx.MockTransport(lambda r:httpx.Response(200,json=payload))
    with pytest.raises(client.APIError):client.APIClient('http://fixture.invalid',transport=transport).get('events',{'generation_id':'published'})


@pytest.mark.parametrize('value',[None,float('nan'),float('inf')])
def test_undefined_metrics_never_display_zero(modules,value):
    _,fmt=modules
    assert fmt.percent(value)=='—' and fmt.money(value)=='—' and fmt.number(value)=='—'


def test_percent_ratios_and_utc_timestamp_formatting(modules):
    _,fmt=modules
    assert fmt.percent(0.31482510149469656)=='+31.48%'
    assert fmt.percent(-0.04340068587357826)=='-4.34%'
    assert fmt.percent(0)=='+0.00%'
    assert fmt.timestamp('2026-11-23T09:00:00-05:00')==fmt.timestamp('2026-11-23T14:00:00Z')


@pytest.mark.parametrize('preset,expected',[('1M',date(2026,11,14)),('3M',date(2026,9,14)),('6M',date(2026,6,14)),('YTD',date(2026,1,1)),('1Y',date(2025,12,14)),('3Y',date(2023,12,14)),('ALL',date(2019,12,16))])
def test_presets_anchor_to_dataset_latest_not_today(modules,preset,expected):
    _,fmt=modules
    assert fmt.preset_range(preset,'2026-12-14','2019-12-16')==(expected,date(2026,12,14))
