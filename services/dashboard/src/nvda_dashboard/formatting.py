from datetime import date
import math
import pandas as pd

def numeric(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)

def money(value):return f'${value:,.2f}' if numeric(value) else '—'
def percent(value):return f'{value:+.2%}' if numeric(value) else '—'
def magnitude_percent(value):return f'{value:.2%}' if numeric(value) else '—'
def number(value):return f'{value:,.0f}' if numeric(value) else '—'
def compact(value):
    if not numeric(value):return '—'
    for scale,suffix in [(1e9,'B'),(1e6,'M'),(1e3,'K')]:
        if abs(value)>=scale:return f'{value/scale:,.2f}{suffix}'
    return number(value)
def timestamp(value):
    if not value:return 'Unavailable'
    try:
        stamp=pd.Timestamp(value)
        stamp=stamp.tz_localize('UTC') if stamp.tzinfo is None else stamp.tz_convert('UTC')
        return stamp.strftime('%d %b %Y · %H:%M UTC')
    except (ValueError,TypeError):return 'Unavailable'
def preset_range(preset,latest,earliest):
    end=pd.Timestamp(latest).date();start=pd.Timestamp(earliest).date()
    offsets={'1M':1,'3M':3,'6M':6,'1Y':12,'3Y':36}
    if preset in offsets:start=max(start,(pd.Timestamp(end)-pd.DateOffset(months=offsets[preset])).date())
    elif preset=='YTD':start=max(start,date(end.year,1,1))
    return start,end
