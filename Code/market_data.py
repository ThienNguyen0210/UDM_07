"""VNDIRECT HTTPS adapter. Prices on the wire are whole VND, volume is shares."""
import json
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.request import Request, urlopen

from protocol import MAX_SYMBOLS, check_row
from history_range import select_rows

ICT = timezone(timedelta(hours=7))
ENDPOINT = 'https://api-finfo.vndirect.com.vn/v4/stock_prices?sort=date:desc&'
PRIORITY = 'FPT VCB HPG VIC VNM MWG SSI BID TCB GAS VHM MBB ACB VRE VJC SAB VPB CTG MSN PLX GVR BVH VIB HDB POW STB TPB SHB BCM SSB'.split()
HISTORY_SIZE = 180
POLL_SECONDS = 10


def request_prices(query):
    return request_records(ENDPOINT + query)


def request_records(url):
    request = Request(url, headers={'User-Agent': 'Mozilla/5.0 MarketPulse/2.0',
                                                'Accept': 'application/json'})
    with urlopen(request, timeout=10) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError('Phản hồi quá lớn')
    obj = json.loads(raw, parse_float=Decimal)
    if not isinstance(obj, dict) or not isinstance(obj.get('data'), list):
        raise ValueError('Nguồn không trả về bảng giá')
    return obj['data']


def integer(value, scale=1):
    number = Decimal(str(value)) * scale
    if not number.is_finite() or number != number.to_integral_value() or abs(number) > 10**12:
        raise ValueError('Sai đơn vị dữ liệu')
    return int(number)


def normalize(record, *, historical=False):
    stamp = datetime.fromisoformat(record['date'] + 'T' + record['time']).replace(tzinfo=ICT)
    price = integer(record['close'], 1000)
    ref = record.get('basicPrice')
    # Some archived sessions report a zero reference. Preserve OHLCV, never invent the change.
    change = None if historical and ref in (None, 0, '0', '0.0') else price-integer(ref, 1000)
    row = dict(symbol=record['code'], price=price, change=change,
               volume=integer(record['nmVolume']), ts=int(stamp.timestamp()*1000),
               open=integer(record['open'], 1000), high=integer(record['high'], 1000),
               low=integer(record['low'], 1000))
    check_row(row, historical=historical)
    return row


def valid_rows(records, *, historical=False):
    for record in records:
        if not isinstance(record, dict) or record.get('type') != 'STOCK':
            continue
        try:
            yield normalize(record, historical=historical)
        except (ValueError, KeyError, TypeError, InvalidOperation, OverflowError, OSError):
            continue


def fetch_board(symbols=()):
    rows = valid_rows(request_prices('q=floor:HOSE~type:STOCK&size=1000'))
    newest = {}
    for row in rows:
        symbol = row['symbol']
        if symbol not in newest or row['ts'] > newest[symbol]['ts']:
            newest[symbol] = row
    # Retain the same symbol order across polls, even if the response is reordered.
    if not symbols:
        priority = dict.fromkeys(PRIORITY + sorted(newest))
        symbols = [key for key in priority if key in newest][:MAX_SYMBOLS]
    if len(symbols) < MAX_SYMBOLS or not all(key in newest for key in symbols):
        raise ValueError(f'Bảng giá thiếu mã ({len(newest)} mã hợp lệ)')
    return [newest[key] for key in symbols]


def fetch_history(symbol):
    if not re.fullmatch('[A-Z0-9]{3,6}', symbol):
        raise ValueError('Mã không hợp lệ')
    records = request_prices(f'q=code:{symbol}&size={HISTORY_SIZE}')
    rows = [r for r in valid_rows(records) if r['symbol'] == symbol]
    if not rows:
        raise ValueError('Không có lịch sử cho mã này')
    return sorted(rows, key=lambda row: row['ts'])


def history_page(symbol, start, end, size):
    query = f'q=code:{symbol}~date:gte:{start}~date:lte:{end}&size={size}&page=1'
    records = request_prices(query)
    rows = list(valid_rows(records, historical=True))
    if len(rows) != len(records):
        raise ValueError('incomplete_history_page')
    return rows


def fetch_range(window):
    return select_rows(window, history_page)
