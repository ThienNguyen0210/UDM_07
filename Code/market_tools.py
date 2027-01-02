"""Read-only Chat Completions functions. The model cannot choose hosts or endpoints."""
import json
import re

from candles import local_time
from feed import request_history, request_universe, request_range, request_fundamentals
from protocol import FundamentalsRequest
from history_range import Range, MAX_SESSIONS, day
from outlook import outlook


SYMBOL = {'type': 'string', 'pattern': '^[A-Z0-9]{3,6}$'}
FIELDS = ['ma', 'thoi_gian_ICT', 'gia_VND', 'thay_doi_VND', 'phan_tram', 'khoi_luong_CP',
          'mo', 'cao', 'thap']


def function(name, description, properties, required=()):
    return {'type': 'function', 'function': {
        'name': name, 'description': description,
        'parameters': {'type': 'object', 'properties': properties, 'required': list(required),
                       'additionalProperties': False}}}


TOOLS = [
    function('stock_fundamentals',
             'Định giá P/E, P/B, P/S, vốn hóa VND, BVPS và tối đa 4 quý doanh thu, lợi nhuận, tăng trưởng YoY. '
             'Số liệu kết quả kinh doanh tính bằng tỷ VND. Gọi cho từng mã khi so sánh cơ bản.',
             {'symbol': SYMBOL, 'end_date': {'type':'string', 'description':'Ngày chốt YYYY-MM-DD nếu có'}},
             ['symbol']),
    function('stock_outlook',
             'Ước tính biến động giá trong N phiên tiếp theo từ lịch sử ngày của đúng mã. '
             'Dùng khi hỏi dự báo, khả năng tăng giảm, xác suất hoặc triển vọng. '
             'end_date là mốc dự báo YYYY-MM-DD, bỏ trống để dùng phiên mới nhất.',
             {'symbol': SYMBOL, 'horizon': {'type': 'integer', 'minimum': 1, 'maximum': 250},
              'end_date': {'type': 'string', 'description': 'Ngày chốt dữ liệu YYYY-MM-DD'}},
             ['symbol']),
    function('market_snapshot',
             'Bảng VNDIRECT tất cả mã server quản lý (tối đa 200), cả mã không hiển thị. '
             'Bỏ symbols để đọc tất cả. Có thể sắp xếp và giới hạn số dòng.', {
                 'symbols': {'type': 'array', 'items': SYMBOL, 'maxItems': 200},
                 'sort': {'type': 'string', 'enum': ['symbol', 'gainers', 'losers', 'volume']},
                 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200}}),
    function('stock_history',
             'OHLCV từ cũ đến mới. Dùng start_date/end_date YYYY-MM-DD (bao gồm hai đầu), '
             'hoặc from_session/to_session tính ngược: 1 là phiên mới nhất tới end_date. '
             'sessions=N lấy N phiên tới end_date, không kết hợp với from_session/to_session. '
             'Nếu không có tham số thời gian, mặc định 30 phiên. Trên 2000 phiên, tự tổng hợp theo tháng.',
             {'symbol': SYMBOL,
              'start_date': {'type':'string', 'description':'Từ ngày YYYY-MM-DD, giờ Việt Nam'},
              'end_date': {'type':'string', 'description':'Tới hết ngày YYYY-MM-DD, giờ Việt Nam'},
              'sessions': {'type':'integer','minimum':1,'maximum':MAX_SESSIONS},
              'from_session': {'type':'integer','minimum':1,'maximum':MAX_SESSIONS},
              'to_session': {'type':'integer','minimum':1,'maximum':MAX_SESSIONS}}, ['symbol'])]


def range_result(window, rows):
    if not rows:
        return dict(error='no_sessions', symbol=window.symbol, start_date=window.start_date,
                    end_date=window.end_date, detail='Không có phiên được cung cấp trong khoảng yêu cầu.')
    result = dict(session_count=len(rows), first_day=day(rows[0]).isoformat(),
                  last_day=day(rows[-1]).isoformat(), interval='1D',
                  from_session=window.from_session, to_session=window.from_session+len(rows)-1)
    if window.to_session != MAX_SESSIONS and result['to_session'] < window.to_session:
        result['fewer_sessions_than_requested'] = True
    missing = sum(r['change'] is None for r in rows)
    if missing:
        result.update(missing_reference=missing, note='Thiếu giá tham chiếu: thay đổi và % là null, không phải 0.')
    if len(rows) <= 2000:
        return dict(result, rows=[compact(row) for row in rows])
    # Monthly open/high/low/close and cumulative volume; label the different change basis.
    buckets = {}
    for row in rows:
        key = day(row).strftime('%Y-%m')
        if key not in buckets:
            buckets[key] = dict(row)
        else:
            bar = buckets[key]
            bar.update(ts=row['ts'], price=row['price'], high=max(bar['high'],row['high']),
                       low=min(bar['low'],row['low']), volume=bar['volume']+row['volume'])
    for bar in buckets.values():
        bar['change'] = bar['price'] - bar['open']
    result.update(interval='1M', change_basis='Giá đóng cuối tháng so với giá mở phiên đầu trong khoảng',
                  rows=[compact(row) for row in buckets.values()])
    return result


def compact(row):
    change = row['change']
    pct = None if change is None else round(100 * change / (row['price'] - change), 3)
    return [row['symbol'], local_time(row['ts']).isoformat(), row['price'], row['change'], pct,
            row['volume'], row['open'], row['high'], row['low']]


def symbol(value):
    if not isinstance(value, str) or not re.fullmatch('[A-Z0-9]{3,6}', value):
        raise ValueError
    return value


def positive(value, maximum):
    if type(value) is not int or not 1 <= value <= maximum:
        raise ValueError
    return value


class MarketTools:
    """One consistent board per user turn. Each history is requested at most once per turn."""
    def __init__(self, address):
        self.address = address
        self.snapshot = None
        self.history = {}
        self.financials = {}

    def run(self, name, arguments):
        try:
            if not isinstance(arguments, str):
                raise ValueError
            args = json.loads(arguments)
            schema = next((t['function']['parameters'] for t in TOOLS if t['function']['name'] == name), None)
            if not schema or not isinstance(args, dict) or set(args) - set(schema['properties']):
                raise ValueError
            explicit = False
            if name == 'market_snapshot':
                raw = args.get('symbols', [])
                if not isinstance(raw, list) or len(raw) > 200:
                    raise ValueError
                names = {symbol(s) for s in raw}
                order = args.get('sort', 'symbol')
                limit = positive(args.get('limit', 200), 200)
                if order not in ('symbol', 'gainers', 'losers', 'volume'):
                    raise ValueError
            elif name == 'stock_fundamentals':
                code = symbol(args.get('symbol'))
                request = FundamentalsRequest.parse(code, args.get('end_date'))
            elif name == 'stock_outlook':
                code = symbol(args.get('symbol'))
                horizon = positive(args.get('horizon', 5), 250)
                query = dict(symbol=code, sessions=max(750, 6+24*horizon))
                if 'end_date' in args:
                    query['end_date'] = args['end_date']
                window = Range.parse(query)
            else:
                code = symbol(args.get('symbol'))
                explicit = any(k in args for k in ('start_date', 'end_date', 'from_session', 'to_session'))
                if not explicit:
                    args.setdefault('sessions', 30)
                window = Range.parse(args)
        except (ValueError, TypeError, RecursionError):
            return {'error': 'invalid_function_or_parameters'}
        try:
            if self.snapshot is None:
                self.snapshot = request_universe(self.address)
            packet = self.snapshot
            universe = {r['symbol']: r for r in packet['rows']}
            base = dict(source='VNDIRECT', fetched=local_time(packet['fetched']).isoformat(),
                        stale=packet['stale'], fields=FIELDS, universe_size=len(universe))
            if name == 'stock_fundamentals':
                if code not in universe:
                    return {'error':'unknown_symbol','symbol':code}
                if request not in self.financials:
                    self.financials[request] = request_fundamentals(self.address, request)
                return self.financials[request]
            if name in ('stock_history', 'stock_outlook'):
                if code not in universe:
                    return {'error': 'unknown_symbol', 'symbol': code}
                if window not in self.history:
                    if name == 'stock_history' and not explicit and window.to_session <= 180:
                        self.history[window] = request_history(self.address, code)[-window.to_session:]
                    else:
                        self.history[window] = request_range(self.address, window)
                if name == 'stock_outlook':
                    return dict(source='VNDIRECT', stale=packet['stale'], requested_end=window.end_date,
                                **outlook(self.history[window], horizon))
                return dict(base, **range_result(window, self.history[window]))
            rows = [compact(row) for k, row in universe.items() if not names or k in names]
            up = sum(r[3] > 0 for r in rows)
            down = sum(r[3] < 0 for r in rows)
            index = {'gainers': 4, 'losers': 4, 'volume': 5, 'symbol': 0}[order]
            rows.sort(key=lambda r: r[index], reverse=order in ('gainers', 'volume'))
            return dict(base, missing=sorted(names - universe.keys()), matched=len(rows),
                        up=up, down=down, flat=len(rows)-up-down, rows=rows[:limit])
        except (ValueError, EOFError, OSError, RecursionError):
            return {'error': 'market_data_unavailable', 'detail': 'Không lấy được dữ liệu từ server TCP.'}
