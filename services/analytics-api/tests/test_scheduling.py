import json
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from analytics_api.main import create_app
from analytics_api.scheduling import read_status


def write(tmp_path, **values):
    value = {'service':'extractor','enabled':True,'scheduler_running':True,
             'heartbeat_at':datetime.now(timezone.utc).isoformat(), **values}
    (tmp_path/'extractor.json').write_text(json.dumps(value))


def test_missing(tmp_path):
    assert read_status('extractor', tmp_path).health == 'UNAVAILABLE'


def test_healthy(tmp_path):
    write(tmp_path)
    assert read_status('extractor', tmp_path).health == 'HEALTHY'


def test_stale(tmp_path):
    write(tmp_path, heartbeat_at=(datetime.now(timezone.utc)-timedelta(seconds=91)).isoformat())
    assert read_status('extractor', tmp_path).health == 'STALE'


def test_disabled(tmp_path):
    write(tmp_path, enabled=False, scheduler_running=False, status='DISABLED')
    assert read_status('extractor', tmp_path).health == 'DISABLED'


def test_stopped(tmp_path):
    write(tmp_path, scheduler_running=False)
    assert read_status('extractor', tmp_path).health == 'UNAVAILABLE'


def test_invalid_and_oversize(tmp_path):
    (tmp_path/'extractor.json').write_text('not json')
    assert read_status('extractor', tmp_path).health == 'UNAVAILABLE'
    (tmp_path/'extractor.json').write_bytes(b' '*1048577)
    assert read_status('extractor', tmp_path).health == 'UNAVAILABLE'


def test_sanitize(tmp_path):
    write(tmp_path, last_error='mongodb://private:secret@host', password='secret')
    result=read_status('extractor', tmp_path).model_dump_json()
    assert 'secret' not in result and 'OPERATION_FAILED' in result


def test_wrong_service(tmp_path):
    write(tmp_path, service='transformer')
    assert read_status('extractor',tmp_path).health == 'UNAVAILABLE'


def test_db_independent_routes(tmp_path, monkeypatch):
    monkeypatch.setenv('SCHEDULER_STATUS_ROOT',str(tmp_path))
    client=TestClient(create_app(repository=object()))
    assert client.get('/api/v1/pipeline/schedules').status_code==200
    assert len(client.get('/api/v1/pipeline/schedules').json()['data'])==2
    assert client.get('/api/v1/pipeline/schedules/extractor').status_code==200
    assert client.get('/api/v1/pipeline/schedules/invalid').status_code==422
    assert client.post('/api/v1/pipeline/schedules').status_code==405
