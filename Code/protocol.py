"""UDM_07: one UTF-8 JSON object per LF-terminated frame."""
import json
import re
import time

HOST, PORT = '127.0.0.1', 9070
TIMEOUT = 6
LIMIT = 65536
HELLO = b'{"type":"subscribe","version":1}\n'


def encode(message):
    return (json.dumps(message, separators=(',', ':')) + '\n').encode()


def subscribe(line):
    if not line.endswith(b'\n'):
        raise ValueError('incomplete_frame')
    try:
        obj = json.loads(line.decode('utf-8'))
    except (ValueError, RecursionError):
        raise ValueError('invalid_json') from None
    if obj != {'type': 'subscribe', 'version': 1} or type(obj['version']) is not int:
        raise ValueError('expected_subscribe_v1')


def decode(line, previous=None):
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
    if (kind not in ('snapshot', 'update') or type(seq) is not int or seq < 0
            or (previous is None and kind != 'snapshot')
            or (previous is not None and seq != previous + 1)
            or type(data.get('ts')) is not int or not 0 < data['ts'] < 4102444800000
            or not isinstance(rows, list) or not 1 <= len(rows) <= 200):
        raise ValueError('Sai thứ tự hoặc cấu trúc bản tin')
    symbols = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Sai cấu trúc dòng')
        symbol, price, change = row.get('symbol'), row.get('price'), row.get('change')
        if (not isinstance(symbol, str) or not re.fullmatch('[A-Z0-9]{3,6}', symbol)
                or symbol in symbols or type(price) is not int or not 0 < price <= 10**9
                or type(change) is not int or not 0 < price - change <= 10**9):
            raise ValueError('Dữ liệu giá không hợp lệ')
        symbols.add(symbol)
    return data


def now_ms():
    return time.time_ns() // 1_000_000
