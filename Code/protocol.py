"""UDM_07: one UTF-8 JSON object per LF-terminated frame."""
from dataclasses import dataclass
from datetime import datetime
import json
import re
import time

from history_range import Range, ICT, parse_date

HOST, PORT = '127.0.0.1', 9070
TIMEOUT = 6
LIMIT = 65536
MAX_SYMBOLS = 200
HELLO = b'{"type":"subscribe","version":2}\n'


def encode(message):
    return (json.dumps(message, separators=(',', ':')) + '\n').encode()


@dataclass(frozen=True)
class FundamentalsRequest:
    symbol: str
    end_date: str

    @classmethod
    def parse(cls, symbol, end_date=None):
        if not isinstance(symbol, str) or not re.fullmatch('[A-Z0-9]{3,6}', symbol):
            raise ValueError('invalid_symbol')
        today = datetime.now(ICT).date()
        cutoff = parse_date(end_date) if end_date is not None else today
        if cutoff > today:
            raise ValueError('future_date')
        return cls(symbol, cutoff.isoformat())


def parse_request(line):
    if not line.endswith(b'\n'):
        raise ValueError('incomplete_frame')
    try:
        obj = json.loads(line.decode('utf-8'))
    except (ValueError, RecursionError):
        raise ValueError('invalid_json') from None
    if not isinstance(obj, dict) or type(obj.get('version')) is not int or obj['version'] != 2:
        raise ValueError('expected_version_2')
    if obj == {'type': 'subscribe', 'version': 2}:
        return None
    if obj.get('type') == 'fundamentals' and set(obj) == {'type','version','symbol','end_date'}:
        if obj['end_date'] is None:
            raise ValueError('invalid_date')
        return FundamentalsRequest.parse(obj['symbol'], obj['end_date'])
    if obj.get('type') == 'history_range':
        return Range.parse({k:v for k,v in obj.items() if k not in ('type', 'version')})
    if obj == {'type': 'universe', 'version': 2}:
        return 'universe'
    if (set(obj) == {'type', 'version', 'symbol'} and obj['type'] == 'history'
            and isinstance(obj['symbol'], str) and re.fullmatch('[A-Z0-9]{3,6}', obj['symbol'])):
        return obj['symbol']
    raise ValueError('invalid_request')


def check_row(row, *, historical=False):
    if not isinstance(row, dict) or not isinstance(row.get('symbol'), str) or not re.fullmatch('[A-Z0-9]{3,6}', row['symbol']):
        raise ValueError('Sai mã chứng khoán')
    if not all(type(row.get(k)) is int for k in ('ts', 'price', 'open', 'high', 'low', 'volume')):
        raise ValueError('Thiếu dữ liệu giá')
    unknown = historical and 'change' in row and row['change'] is None
    if not unknown and (type(row.get('change')) is not int or not 0 < row['price']-row['change'] <= 10**9):
        raise ValueError('Tham chiếu không hợp lệ')
    if not (0 < row['ts'] < 4102444800000 and 0 <= row['volume'] <= 10**12
            and 0 < row['low'] <= row['open'] <= row['high'] <= 10**9
            and row['low'] <= row['price'] <= row['high']):
        raise ValueError('Giá hoặc khối lượng không hợp lệ')


def decode(line, previous=None, *, history=None):
    if not line:
        raise EOFError('Server đã ngắt kết nối')
    if len(line) > LIMIT or not line.endswith(b'\n'):
        raise ValueError('Gói quá dài hoặc chưa hoàn tất')
    data = json.loads(line.decode('utf-8'))
    if not isinstance(data, dict):
        raise ValueError('Sai cấu trúc JSON')
    if data.get('type') == 'error':
        raise ValueError('Server: ' + str(data.get('code'))[:60])
    kind = data.get('type')
    seq, rows = data.get('seq'), data.get('rows')
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_SYMBOLS:
        raise ValueError('Sai số dòng')
    for row in rows:
        check_row(row, historical=history is not None)
    if history is not None:
        if (kind != 'history' or any(row['symbol'] != history for row in rows)
                or any(a['ts'] >= b['ts'] for a,b in zip(rows, rows[1:]))):
            raise ValueError('Sai lịch sử')
        return rows
    if (kind not in ('snapshot', 'update') or type(seq) is not int or seq < 0
            or (previous is None and kind != 'snapshot')
            or (previous is not None and seq != previous + 1)
            or type(data.get('ts')) is not int or not 0 < data['ts'] < 4102444800000
            or type(data.get('fetched')) is not int or not 0 < data['fetched'] <= data['ts']
            or type(data.get('stale')) is not bool or len({r['symbol'] for r in rows}) != len(rows)):
        raise ValueError('Sai thứ tự hoặc cấu trúc bản tin')
    return data


def now_ms():
    return time.time_ns() // 1_000_000
