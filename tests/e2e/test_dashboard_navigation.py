"""Streamlit AppTest acceptance: live read-only REST plus isolated failure paths.

These complement, rather than replace, main-agent browser screenshot validation.
"""
import importlib
import os
from pathlib import Path
import sys

import pytest

ROOT=Path(__file__).resolve().parents[2]
pytestmark=pytest.mark.skipif(os.getenv('RUN_DASHBOARD_APP_TESTS')!='1',reason='set RUN_DASHBOARD_APP_TESTS=1 in dashboard environment with API running')


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv('ANALYTICS_API_BASE_URL',os.getenv('ANALYTICS_TEST_URL','http://127.0.0.1:8000')+'/api/v1')
    sys.path.insert(0,str(ROOT/'services/dashboard/src'))
    module=importlib.import_module('nvda_dashboard.app');module.cached_fetch.clear()
    from streamlit.testing.v1 import AppTest
    at=AppTest.from_file(str(ROOT/'services/dashboard/app.py'),default_timeout=30)
    yield at,module
    module.cached_fetch.clear()


@pytest.mark.parametrize('page',['Overview','Market Analytics','Corporate Events','Market Reactions','Data Pipeline'])
def test_all_five_pages_render_without_streamlit_exceptions(app,page):
    at,module=app
    at.session_state['navigation']=page
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    assert not at.error, [e.value for e in at.error]
    assert at.sidebar.radio[0].value==page
    assert at.session_state['generation_id']
    assert len(at.get('plotly_chart'))>=1


def test_event_search_and_source_filters_reach_live_api(app):
    at,module=app;at.session_state['navigation']='Corporate Events';at.session_state['period']='ALL';at.run()
    at.text_input(key='events_search').input('CEO').run()
    assert not at.exception and not at.error
    table=at.dataframe[0].value
    assert not table.empty
    assert all('CEO' in str(value).upper() for value in table['Title / filing reference'])
    at.selectbox(key='events_source').select('nvidia').run()
    assert set(at.dataframe[0].value['Source'])=={'NVIDIA'}


def test_reaction_window_selection_and_pending_are_visible(app):
    at,module=app;at.session_state['navigation']='Market Reactions';at.session_state['period']='ALL';at.run()
    at.radio(key='reaction_window').set_value('5D').run()
    assert not at.exception and not at.error
    assert any('Pending' in element.value or 'PENDING' in element.value for element in at.markdown)
    assert '0%' not in ' '.join(element.value for element in at.error)


def test_date_preset_and_refresh_preserve_working_navigation(app):
    at,module=app;at.session_state['period']='ALL';at.run();assert not at.exception
    assert at.session_state['generation_id']
    at.session_state['period']='1M';at.run()
    assert any('14 Nov 2026' in caption.value for caption in at.caption)
    at.sidebar.button[0].click().run()
    assert not at.exception and not at.error
    assert at.sidebar.radio[0].value=='Overview'


def test_api_failure_shows_error_without_mock_data(app,monkeypatch):
    at,module=app
    def fail(*args,**kwargs):raise module.APIError('API_UNAVAILABLE','Synthetic API outage')
    monkeypatch.setattr(module.APIClient,'get',fail)
    at.run()
    assert not at.exception
    assert any('Synthetic API outage' in element.value for element in at.error)
    assert not at.dataframe and not at.get('plotly_chart')


def test_generation_change_refreshes_metadata_and_retries_once(app,monkeypatch):
    at,module=app;original=module.APIClient.get;calls=[];failed=False
    def change(self,path,params=None):
        nonlocal failed
        calls.append(path)
        if path!='metadata' and not failed:
            failed=True;raise module.APIError('GENERATION_CHANGED','Synthetic publication race')
        return original(self,path,params)
    monkeypatch.setattr(module.APIClient,'get',change)
    at.run()
    assert not at.exception and not at.error
    assert failed and calls.count('metadata')>=2
    assert at.session_state['generation_id']
