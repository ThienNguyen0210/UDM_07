"""Session 1 is the most recent traded day on or before end_date, in Vietnam."""
from dataclasses import dataclass, asdict
from datetime import date, datetime, timedelta, timezone
import re

ICT = timezone(timedelta(hours=7))
PAGE = 180
MAX_SESSIONS = 30_000


def day(row):
    return datetime.fromtimestamp(row['ts'] / 1000, ICT).date()


def parse_date(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError('invalid_date')
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError('invalid_date') from None


@dataclass(frozen=True)
class Range:
    symbol: str
    start_date: str
    end_date: str
    from_session: int
    to_session: int

    @classmethod
    def parse(cls, args):
        allowed = {'symbol','start_date','end_date','from_session','to_session','sessions'}
        if not isinstance(args, dict) or set(args) - allowed:
            raise ValueError('invalid_range')
        symbol = args.get('symbol')
        if not isinstance(symbol, str) or not re.fullmatch('[A-Z0-9]{3,6}', symbol):
            raise ValueError('invalid_symbol')
        today = datetime.now(ICT).date()
        start = parse_date(args.get('start_date', '2000-01-01'))
        end = parse_date(args.get('end_date', today.isoformat()))
        if start > end:
            raise ValueError('reversed_dates')
        if start > today:
            raise ValueError('future_range')
        if 'sessions' in args and ('from_session' in args or 'to_session' in args):
            raise ValueError('ambiguous_sessions')
        first = args.get('from_session', 1)
        last = args.get('to_session', args.get('sessions', MAX_SESSIONS))
        if type(first) is not int or type(last) is not int or not 1 <= first <= last <= MAX_SESSIONS:
            raise ValueError('invalid_session_range')
        return cls(symbol, start.isoformat(), min(end, today).isoformat(), first, last)

    def request(self):
        return dict(type='history_range', version=2, **asdict(self))

    def contains(self, row):
        return row['symbol'] == self.symbol and self.start_date <= day(row).isoformat() <= self.end_date


def select_rows(window, fetch):
    """Page backwards by calendar cursor, skipping exchange holidays and duplicate days."""
    wanted = window.to_session
    selected = []
    end = window.end_date
    start = window.start_date
    while end >= start and len(selected) < wanted:
        size = min(PAGE, wanted - len(selected))
        rows = fetch(window.symbol, start, end, size)
        if not rows:
            break
        days = {}
        for row in rows:
            key = day(row)
            if not window.contains(row) or key.isoformat() > end:
                raise ValueError('source_date_mismatch')
            if key not in days or days[key]['ts'] < row['ts']:
                days[key] = row
        selected.extend(days[key] for key in sorted(days, reverse=True))
        earliest = min(days)
        if earliest.isoformat() <= start or len(rows) < size:
            break
        end = (earliest - timedelta(days=1)).isoformat()
    return selected[window.from_session-1:wanted][::-1]
