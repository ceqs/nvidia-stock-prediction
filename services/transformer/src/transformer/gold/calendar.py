"""Pinned regular NASDAQ sessions, including early closes and DST."""
from bisect import bisect_left
from datetime import datetime, timedelta, timezone
import pandas_market_calendars as mcal

CALENDAR_VERSION = 'NASDAQ:pandas_market_calendars:5.7.2'


class TradingCalendar:
    def __init__(self, start, end):
        start = datetime.fromisoformat(str(start)[:10]).date() - timedelta(days=100)
        end = datetime.fromisoformat(str(end)[:10]).date() + timedelta(days=40)
        schedule = mcal.get_calendar('NASDAQ').schedule(start_date=start, end_date=end)
        self.sessions = [str(day.date()) for day in schedule.index]
        self.positions = {day: index for index, day in enumerate(self.sessions)}
        self.hours = {day: (row.market_open.to_pydatetime(), row.market_close.to_pydatetime())
                      for day, (_, row) in zip(self.sessions, schedule.iterrows())}

    def assign(self, timestamp):
        if not isinstance(timestamp, datetime) or timestamp.tzinfo is None:
            return None, 'UNKNOWN'
        from zoneinfo import ZoneInfo
        day = timestamp.astimezone(ZoneInfo('America/New_York')).date().isoformat()
        index = bisect_left(self.sessions, day)
        if day in self.hours:
            opening, closing = self.hours[day]
            if timestamp < opening:
                return day, 'PRE_OPEN'
            if timestamp < closing:
                return day, 'INTRADAY'
            index += 1
            bucket = 'AT_OR_AFTER_CLOSE'
        else:
            bucket = 'NON_SESSION'
        return (self.sessions[index] if index < len(self.sessions) else None), bucket

    def offset(self, day, offset):
        index = self.positions.get(day)
        if index is None or not 0 <= index + offset < len(self.sessions):
            return None
        return self.sessions[index + offset]
