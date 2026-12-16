from datetime import datetime, timezone
from statistics import mean, stdev
import pytest
from bson import Int64
from transformer.gold.calendar import TradingCalendar
from transformer.gold.metrics import financial_metrics
from transformer.gold.aggregation import build_gold

UTC = timezone.utc

@pytest.fixture(scope='module')
def calendar():
    return TradingCalendar('2026-01-01', '2026-12-31')

@pytest.mark.parametrize('stamp,expected,bucket', [
    ('2026-11-23T12:00:00+00:00','2026-11-23','PRE_OPEN'),
    ('2026-11-23T19:00:00+00:00','2026-11-23','INTRADAY'),
    ('2026-11-23T21:00:00+00:00','2026-11-24','AT_OR_AFTER_CLOSE'),
    ('2026-11-23T21:54:28+00:00','2026-11-24','AT_OR_AFTER_CLOSE'),
    ('2026-11-22T12:00:00+00:00','2026-11-23','NON_SESSION'),
    ('2026-11-26T12:00:00+00:00','2026-11-27','NON_SESSION'),
    ('2026-11-27T18:00:00+00:00','2026-11-30','AT_OR_AFTER_CLOSE'),
    ('2026-03-09T13:29:00+00:00','2026-03-09','PRE_OPEN'),
    ('2026-03-09T13:30:00+00:00','2026-03-09','INTRADAY'),
])
def test_calendar(calendar,stamp,expected,bucket):
    assert calendar.assign(datetime.fromisoformat(stamp)) == (expected,bucket)


def rows(calendar, count=70):
    sessions = [s for s in calendar.sessions if s >= '2026-01-05'][:count]
    return [{'_id': str(i), 'symbol':'NVDA','session':s,'open':100.,'high':110.,'low':90.,'close':float(i+100),
             'adjusted_close':float(i+50),'volume':Int64(i+1)} for i,s in enumerate(sessions)]


def test_all_financial_metrics(calendar):
    data = rows(calendar)
    result = financial_metrics(data[-1], {r['session']:r for r in data}, calendar)
    assert result['adjusted_return'] == pytest.approx(119/118-1)
    assert result['return5_adjusted'] == pytest.approx(119/114-1)
    assert result['return20_adjusted'] == pytest.approx(119/99-1)
    assert result['sma60_adjusted'] == mean(range(60,120))
    assert result['sma5_adjusted'] == mean(range(115,120))
    assert result['sma20_adjusted'] == mean(range(100,120))
    assert result['volatility20'] == pytest.approx(stdev([b/a-1 for a,b in zip(range(99,119),range(100,120))]))
    assert result['volume_change'] == pytest.approx(70/69-1)
    assert result['average_volume20'] == mean(range(51,71))
    assert result['intraday_range'] == .2
    assert result['volatility20_annualized'] is None


def test_missing_session_and_insufficient_history(calendar):
    data = rows(calendar)
    by = {r['session']:r for r in data}
    del by[data[-3]['session']]
    result = financial_metrics(data[-1],by,calendar)
    assert result['return5_adjusted'] is None
    assert result['sma20_adjusted'] is None
    assert result['volatility20'] is None
    assert financial_metrics(data[0],by,calendar)['adjusted_return'] is None


def test_invalid_denominators(calendar):
    data = rows(calendar,2)
    data[0].update(adjusted_close=0.,volume=0)
    data[1]['open']=0.
    result = financial_metrics(data[1], {r['session']:r for r in data},calendar)
    assert result['adjusted_return'] is None
    assert result['volume_change'] is None
    assert result['intraday_range'] is None


def test_event_aggregation_and_pending(calendar):
    prices=rows(calendar,4)
    timestamp=datetime.fromisoformat(prices[-1]['session']+'T15:00:00+00:00')
    filings=[{'_id':'s1','accepted_at':timestamp,'form':'8-k/a'}, {'_id':'s2','accepted_at':timestamp,'form':'4'}]
    announcements=[{'_id':f'a{i}','published_at':timestamp,'title':'Example'} for i in range(3)]
    state={'active_silver_generation':'silver:1.0.0','active_transformation_version':'1.0.0','silver_revision':Int64(1)}
    daily,reactions,summary=build_gold(prices,filings,announcements,[],state,'g','e',timestamp)
    assert len(daily)==4 and len(reactions)==12
    assert daily[-1]['sec']['observed_effective_count']==2
    assert daily[-1]['sec']['has_8k'] and daily[-1]['sec']['has_amendment']
    assert daily[-1]['announcements']['observed_effective_count']==3
    assert daily[0]['announcements']['total_count'] is None
    assert daily[0]['announcements']['coverage']=='LIMITED'
    assert summary['eligible_sec_count']==1
    assert sum(r['status']=='PENDING_PRICES' for r in reactions)==8
    assert all('INCLUDES_PRE_EVENT_PRICE_MOVEMENT' in r['quality_flags'] for r in reactions)
