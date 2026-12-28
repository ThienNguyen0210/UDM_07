"""Aggregate real session candles in Vietnam exchange time."""
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

ICT = timezone(timedelta(hours=7))


class Candle(NamedTuple):
    ts: int
    open: int
    high: int
    low: int
    close: int
    volume: int


def local_time(ts):
    return datetime.fromtimestamp(ts / 1000, ICT)


def aggregate(history, current, period):
    # Replace the running daily totals, never sum snapshots of the same day.
    today = local_time(current['ts']).date()
    sessions = [r for r in history if local_time(r['ts']).date() < today]
    sessions.append(current)
    groups = {}
    for row in sessions:
        date = local_time(row['ts']).date()
        if period == '1W':
            date -= timedelta(days=date.weekday())
        elif period == '1M':
            date = date.replace(day=1)
        first = groups.get(date)
        if first is None:
            groups[date] = Candle(row['ts'], row['open'], row['high'], row['low'], row['price'], row['volume'])
        else:
            groups[date] = Candle(first.ts, first.open, max(first.high, row['high']),
                                  min(first.low, row['low']), row['price'], first.volume + row['volume'])
    return list(groups.values())
