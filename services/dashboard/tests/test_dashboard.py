from datetime import date
import httpx
import pytest
from nvda_dashboard.client import APIClient,APIError
from nvda_dashboard.formatting import money,percent,magnitude_percent,number,compact,preset_range,timestamp

@pytest.mark.parametrize('value',[None,float('nan'),float('inf')])
def test_undefined_values_are_not_zero(value):
    assert money(value)==percent(value)==number(value)==compact(value)=='—'

def test_presentation_and_utc():
    assert percent(-0.0434006858)=='-4.34%'
    assert compact(747707600)=='747.71M'
    assert magnitude_percent(.0862)=='8.62%'
    assert timestamp('2026-11-23T16:54:28-05:00')=='23 Nov 2026 · 21:54 UTC'
    assert timestamp('2026-11-23T16:54:28')=='23 Nov 2026 · 16:54 UTC'

def test_relative_presets_use_dataset_end():
    assert preset_range('1M','2026-12-14','2019-12-16')==(date(2026,11,14),date(2026,12,14))
    assert preset_range('ALL','2026-12-14','2019-12-16')==(date(2019,12,16),date(2026,12,14))
    assert preset_range('YTD','2026-12-14','2019-12-16')[0]==date(2026,1,1)

def test_client_generation_and_query():
    def respond(request):
        assert request.url.params['generation_id']=='g1'
        return httpx.Response(200,json={'data':{'value':None},'meta':{'generation_id':'g1'}})
    client=APIClient('http://test/api/v1',transport=httpx.MockTransport(respond))
    assert client.get('overview',{'generation_id':'g1'})['data']['value'] is None

@pytest.mark.parametrize('status',[409,500,503,404])
def test_client_sanitized_errors(status):
    client=APIClient('http://test/api/v1',transport=httpx.MockTransport(lambda r:httpx.Response(status,text='private database details')),sleep=lambda s:None)
    with pytest.raises(APIError) as error:client.get('overview')
    assert 'private' not in str(error.value)
    if status==409:assert error.value.code=='GENERATION_CHANGED'

def test_retry_is_bounded():
    calls=[]
    def respond(request):calls.append(1);return httpx.Response(503)
    client=APIClient('http://test',transport=httpx.MockTransport(respond),sleep=lambda s:None)
    with pytest.raises(APIError):client.get('metadata')
    assert len(calls)==3

def test_retry_after_is_respected_without_long_block():
    calls=[]
    def respond(request):calls.append(1);return httpx.Response(429,headers={'Retry-After':'60'})
    with pytest.raises(APIError):APIClient('http://test',transport=httpx.MockTransport(respond),sleep=lambda s:None).get('metadata')
    assert len(calls)==1

def test_successful_retry():
    calls=[]
    def respond(request):
        calls.append(1)
        return httpx.Response(503) if len(calls)==1 else httpx.Response(200,json={'data':{},'meta':{}})
    assert APIClient('http://test',transport=httpx.MockTransport(respond),sleep=lambda s:None).get('metadata')['data']=={}

def test_mismatched_generation_rejected():
    client=APIClient('http://test',transport=httpx.MockTransport(lambda r:httpx.Response(200,json={'data':{},'meta':{'generation_id':'new'}})))
    with pytest.raises(APIError,match='Generation changed'):client.get('overview',{'generation_id':'old'})

def test_invalid_response():
    client=APIClient('http://test',transport=httpx.MockTransport(lambda r:httpx.Response(200,json={'mock':True})))
    with pytest.raises(APIError) as e:client.get('overview')
    assert e.value.code=='INVALID_RESPONSE'
