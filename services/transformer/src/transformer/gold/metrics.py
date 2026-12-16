"""Backward-looking metrics; a missing expected session breaks every affected window."""
import math
from statistics import mean, stdev


def number(value, positive=False):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and (not positive or value > 0)


def ratio(numerator, denominator):
    if not number(numerator) or not number(denominator, positive=True):
        return None
    result = float(numerator / denominator - 1)
    return result if math.isfinite(result) else None


def financial_metrics(row, by_session, calendar):
    day = row['session']
    def values(field, count):
        records = [by_session.get(calendar.offset(day, -i)) for i in range(count - 1, -1, -1)]
        return [r.get(field) for r in records] if all(records) else []
    def valid(vals, positive=False):
        return bool(vals) and all(number(v, positive) for v in vals)
    def returns(period):
        vals = values('adjusted_close', period + 1)
        return ratio(vals[-1], vals[0]) if valid(vals, True) else None
    def average(field, count):
        vals = values(field, count)
        return float(mean(vals)) if valid(vals, field == 'adjusted_close') else None
    closes = values('adjusted_close', 21)
    daily = [ratio(b, a) for a, b in zip(closes, closes[1:])] if valid(closes, True) else []
    previous = by_session.get(calendar.offset(day, -1), {})
    result = {'adjusted_return': returns(1), 'return5_adjusted': returns(5), 'return20_adjusted': returns(20),
        'sma5_adjusted': average('adjusted_close', 5), 'sma20_adjusted': average('adjusted_close', 20),
        'sma60_adjusted': average('adjusted_close', 60), 'sma50_adjusted': None,
        'volatility20': float(stdev(daily)) if len(daily) == 20 and all(v is not None for v in daily) else None,
        'volatility20_annualized': None, 'volume_change': ratio(row.get('volume'), previous.get('volume')),
        'average_volume20': average('volume', 20),
        'price_change': float(row['close'] - previous['close']) if number(row.get('close')) and number(previous.get('close')) else None,
        'intraday_range': float((row['high'] - row['low']) / row['open']) if all(number(row.get(k)) for k in ('high','low')) and number(row.get('open'), True) else None}

    return {key: value if value is None or math.isfinite(value) else None for key, value in result.items()}
