"""Read-only Chat Completions functions. The model cannot choose hosts or endpoints."""
import json
import re

from candles import local_time
from feed import request_history, request_universe


SYMBOL = {'type': 'string', 'pattern': '^[A-Z0-9]{3,6}$'}
FIELDS = ['ma', 'thoi_gian_ICT', 'gia_VND', 'thay_doi_VND', 'phan_tram', 'khoi_luong_CP',
          'mo', 'cao', 'thap']


def function(name, description, properties, required=()):
    return {'type': 'function', 'function': {
        'name': name, 'description': description,
        'parameters': {'type': 'object', 'properties': properties, 'required': list(required),
                       'additionalProperties': False}}}


TOOLS = [
    function('market_snapshot',
             'Bảng VNDIRECT tất cả mã server quản lý (tối đa 200), cả mã không hiển thị. '
             'Bỏ symbols để đọc tất cả. Có thể sắp xếp và giới hạn số dòng.', {
                 'symbols': {'type': 'array', 'items': SYMBOL, 'maxItems': 200},
                 'sort': {'type': 'string', 'enum': ['symbol', 'gainers', 'losers', 'volume']},
                 'limit': {'type': 'integer', 'minimum': 1, 'maximum': 200}}),
    function('stock_history',
             'Lịch sử giá OHLC, khối lượng và thay đổi của một mã do server quản lý, từ cũ đến mới.',
             {'symbol': SYMBOL, 'sessions': {'type': 'integer', 'minimum': 1, 'maximum': 180}},
             ['symbol'])]


def compact(row):
    pct = round(100 * row['change'] / (row['price'] - row['change']), 3)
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

    def run(self, name, arguments):
        try:
            if not isinstance(arguments, str) or len(arguments) > 4096:
                raise ValueError
            args = json.loads(arguments)
            schema = next((t['function']['parameters'] for t in TOOLS if t['function']['name'] == name), None)
            if not schema or not isinstance(args, dict) or set(args) - set(schema['properties']):
                raise ValueError
            if name == 'market_snapshot':
                raw = args.get('symbols', [])
                if not isinstance(raw, list) or len(raw) > 200:
                    raise ValueError
                names = {symbol(s) for s in raw}
                order = args.get('sort', 'symbol')
                limit = positive(args.get('limit', 200), 200)
                if order not in ('symbol', 'gainers', 'losers', 'volume'):
                    raise ValueError
            else:
                code = symbol(args.get('symbol'))
                count = positive(args.get('sessions', 30), 180)
        except (ValueError, TypeError, RecursionError):
            return {'error': 'invalid_function_or_parameters'}
        try:
            if self.snapshot is None:
                self.snapshot = request_universe(self.address)
            packet = self.snapshot
            universe = {r['symbol']: r for r in packet['rows']}
            base = dict(source='VNDIRECT', fetched=local_time(packet['fetched']).isoformat(),
                        stale=packet['stale'], fields=FIELDS, universe_size=len(universe))
            if name == 'stock_history':
                if code not in universe:
                    return {'error': 'unknown_symbol', 'symbol': code}
                if code not in self.history:
                    self.history[code] = request_history(self.address, code)
                return dict(base, rows=[compact(r) for r in self.history[code][-count:]])
            rows = [compact(row) for k, row in universe.items() if not names or k in names]
            up = sum(r[3] > 0 for r in rows)
            down = sum(r[3] < 0 for r in rows)
            index = {'gainers': 4, 'losers': 4, 'volume': 5, 'symbol': 0}[order]
            rows.sort(key=lambda r: r[index], reverse=order in ('gainers', 'volume'))
            return dict(base, missing=sorted(names - universe.keys()), matched=len(rows),
                        up=up, down=down, flat=len(rows)-up-down, rows=rows[:limit])
        except (ValueError, EOFError, OSError, RecursionError):
            return {'error': 'market_data_unavailable', 'detail': 'Không lấy được dữ liệu từ server TCP.'}
