"""TCP readers. No GUI or HTTP work happens in this module."""
import json
import socket
import threading

from history_range import day
from fundamentals import validate_result
from protocol import HELLO, LIMIT, TIMEOUT, decode, encode


def request_fundamentals(address, request):
    with socket.create_connection(address, timeout=TIMEOUT) as sock, sock.makefile('rb') as stream:
        sock.settimeout(26)
        sock.sendall(encode(dict(type='fundamentals', version=2, symbol=request.symbol, end_date=request.end_date)))
        line = stream.readline(LIMIT+1)
        if not line.endswith(b'\n') or len(line)>LIMIT:
            raise ValueError('incomplete_fundamentals')
        return validate_result(json.loads(line.decode('utf8')), request)


def request_universe(address):
    """Read one full market snapshot without changing this client's subscription."""
    with socket.create_connection(address, timeout=TIMEOUT) as sock, sock.makefile('rb') as stream:
        sock.sendall(encode(dict(type='universe', version=2)))
        return decode(stream.readline(LIMIT + 1))


def read_range(stream, window):
    rows = []
    maximum = window.to_session - window.from_session + 1
    while True:
        line = stream.readline(LIMIT+1)
        if not line or len(line) > LIMIT or not line.endswith(b'\n'):
            raise EOFError('Chưa nhận đủ lịch sử')
        obj = json.loads(line.decode('utf8'))
        if isinstance(obj, dict) and obj.get('type') == 'history_end':
            if (obj.get('symbol') != window.symbol or type(obj.get('count')) is not int
                    or obj['count'] != len(rows)):
                raise ValueError('Sai số phiên nhận được')
            return rows
        chunk = decode(line, history=window.symbol)
        for row in chunk:
            if (not window.contains(row) or len(rows) >= maximum
                    or (rows and day(row) <= day(rows[-1]))):
                raise ValueError('Sai phạm vi lịch sử')
            rows.append(row)


def request_range(address, window):
    with socket.create_connection(address, timeout=TIMEOUT) as sock, sock.makefile('rb') as stream:
        sock.settimeout(96)
        sock.sendall(encode(window.request()))
        return read_range(stream, window)


def request_history(address, symbol):
    with socket.create_connection(address, timeout=TIMEOUT) as sock, sock.makefile('rb') as stream:
        sock.settimeout(16)
        sock.sendall(encode(dict(type='history', version=2, symbol=symbol)))
        return decode(stream.readline(LIMIT + 1), history=symbol)


class Feed(threading.Thread):
    """Consume board updates on a worker; publish immutable snapshots to Tk."""
    def __init__(self, host, port):
        super().__init__(daemon=True)
        self.address = host, port
        self.cancelled = threading.Event()
        self.sock = None
        self.lock = threading.Lock()
        self.history = {}
        self.pending = set()
        self.failed = set()
        self.packet = None
        self.error = None
        self.total = 0

    def cancel(self):
        self.cancelled.set()
        sock = self.sock
        if sock:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def run(self):
        try:
            with socket.create_connection(self.address, timeout=TIMEOUT) as sock:
                self.sock = sock
                if self.cancelled.is_set():
                    return
                sock.sendall(HELLO)
                with sock.makefile('rb') as source:
                    last = None
                    while not self.cancelled.is_set():
                        packet = decode(source.readline(LIMIT + 1), last)
                        if packet['type'] == 'update' and self.symbols != [r['symbol'] for r in packet['rows']]:
                            raise ValueError('Bản cập nhật không khớp danh sách mã')
                        if packet['type'] == 'snapshot':
                            self.symbols = [r['symbol'] for r in packet['rows']]
                        with self.lock:
                            self.packet = packet
                            self.total += 1
                            last = packet['seq']
        except (OSError, ValueError, EOFError, RecursionError, OverflowError) as exc:
            self.error = str(exc) or 'Kết nối thất bại'
        finally:
            self.sock = None

    def history_for(self, symbol):
        with self.lock:
            if (symbol not in self.history and symbol not in self.failed
                    and not self.pending and not self.cancelled.is_set()):
                self.pending.add(symbol)
                threading.Thread(target=self._load, args=(symbol,), daemon=True).start()
            return self.history.get(symbol, []), symbol in self.failed

    def _load(self, symbol):
        try:
            rows = request_history(self.address, symbol)
        except (OSError, ValueError, EOFError, RecursionError):
            with self.lock:
                self.failed.add(symbol)
        else:
            with self.lock:
                self.history[symbol] = rows
        finally:
            with self.lock:
                self.pending.discard(symbol)
