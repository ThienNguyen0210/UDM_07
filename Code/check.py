"""Live TCP checks, desktop smoke test, and two measured load profiles."""
import asyncio
import csv
import gc
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, ExitStack
from datetime import datetime
import json
import os
from pathlib import Path
import platform
import socket
import subprocess
import sys
import threading
import time
from tempfile import TemporaryDirectory
from unittest.mock import patch

from client import Board
from candles import aggregate
from feed import request_history
from protocol import HOST, HELLO, LIMIT, TIMEOUT, decode, encode
from server import Market

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def server(count, hz):
    with socket.socket() as s:
        s.bind((HOST, 0))
        port = s.getsockname()[1]
    cmd = [sys.executable, '-u', str(ROOT / 'Code/server.py'), '--headless',
           '--port', str(port), '--count', str(count), '--hz', str(hz)]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True) as proc:
        try:
            assert any(line.startswith('LISTEN') for line in proc.stdout), 'Server not ready'
            yield port, proc
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=5)


@contextmanager
def connection(port, request=HELLO):
    with socket.create_connection((HOST, port), timeout=TIMEOUT) as s, s.makefile('rb') as f:
        s.sendall(request)
        yield f


def chart_checks(port, row):
    history = request_history((HOST, port), row['symbol'])
    daily = aggregate(history, row, '1D')
    weekly = aggregate(history, row, '1W')
    assert len(daily) > 25 and len(weekly) < len(daily)
    assert daily[-1].close == row['price'] and daily[-1].volume == row['volume']
    assert sum(b.volume for b in weekly) == sum(b.volume for b in daily)
    assert aggregate(history + [row], row, '1D') == daily
    return dict(days=len(daily), weeks=len(weekly), latest=daily[-1], repeated_volume=False)


def functional():
    with server(12, 5) as (port, proc), ExitStack() as pool:
        clients = [pool.enter_context(connection(port)) for _ in range(3)]
        snaps = [decode(c.readline()) for c in clients]
        assert all(len(s['rows']) == 12 for s in snaps)
        yield 'snapshot', {'clients': 3, 'sample': snaps[0]['rows'][0], 'ts': snaps[0]['ts']}
        target = max(s['seq'] for s in snaps) + 1
        updates = []
        for c, prev in zip(clients, snaps):
            while prev['seq'] < target:
                msg = decode(c.readline(), prev['seq'])
                assert msg['type'] == 'update' and len(msg['rows']) == 12
                assert all(r['price'] - r['change'] > 0 and r['ts'] > 0 for r in msg['rows'])
                prev = msg
            updates.append(prev)
        assert updates[0] == updates[1] == updates[2]
        yield 'broadcast', {'identical_boards': 3, 'seq': target, 'sample': updates[0]['rows'][0]}
        # A fourth process exits without a graceful socket shutdown.
        subprocess.run([sys.executable, '-c',
                        f'import socket,os;s=socket.create_connection(({HOST!r},{port}),6);'
                        f's.sendall({HELLO!r});s.recv(4096);os._exit(0)'], check=True, timeout=10)
        survivors = [decode(c.readline(), target) for c in clients]
        assert survivors[0] == survivors[1] == survivors[2] and proc.poll() is None
        yield 'drop', {'survivors_checked': len(survivors), 'next_seq': survivors[0]['seq']}
        codes = []
        for invalid, code in [(b'bad\n', 'invalid_json'), (b'{}\n', 'expected_version_2'),
                              (b'{"type":"subscribe","version":true}\n', 'expected_version_2'),
                              (b'x' * 514 + b'\n', 'request_too_long')]:
            with connection(port, invalid) as f:
                assert json.loads(f.readline()) == {'type': 'error', 'code': code}
                codes.append(code)
        yield 'errors', codes
        rejected = 0
        for invalid in (encode(snaps[0])[:-1], encode(dict(snaps[0], type='update')),
                        encode(dict(snaps[0], rows=[]))):
            try:
                decode(invalid)
            except ValueError:
                rejected += 1
        assert rejected == 3
        yield 'frames', {'invalid_frames_rejected': rejected}
        yield 'history', chart_checks(port, snaps[0]['rows'][0])
        window = Board(HOST, port)
        errors = []
        window.report_callback_exception = lambda typ, exc, tb: errors.append(exc)
        try:
            def wait_for(predicate):
                end = time.monotonic() + 20
                while not predicate():
                    window.update()
                    assert not errors, errors
                    time.sleep(.02)
                    assert time.monotonic() < end, window.footer.cget('text')
            wait_for(lambda: 'update' in window.footer.cget('text'))
            assert len(window.table.get_children()) == 12
            yield 'gui', {'rows': 12, 'footer': window.footer.cget('text')}
            wait_for(lambda: len(window.history) > 25)
            assert len(window.chart.find_all()) > 30
            window.interval('1W')
            window.toggle_mode()
            window.chart.zoom(-10)
            window.query.set('vcb')
            window.update()
            assert window.table.get_children() == ('VCB',)
            x, y, width, height = window.table.bbox('VCB', 'symbol')
            window.table.event_generate('<Button-1>', x=x+width//2, y=y+height//2)
            window.update()
            assert window.symbol == 'VCB' and window.chart.bars[-1].close == window.rows['VCB']['price']
            wait_for(lambda: len(window.history) > 25)
            window.switch_view()
            window.query.set('')
            window.update()
            assert len(window.table.get_children()) == 12 and not errors, errors
            with TemporaryDirectory() as temp:
                path = Path(temp) / 'ticks.csv'
                with patch('client.filedialog.asksaveasfilename', return_value=str(path)):
                    window.export()
                exported = list(csv.reader(path.read_text(encoding='utf-8-sig').splitlines()))
                assert len(exported) == len(window.chart.bars)+1 and exported[-1][0] == 'VCB'
            yield 'chart_ui', dict(symbol=window.symbol, mode=window.chart.mode, csv_rows=len(exported)-1)
            proc.kill()
            wait_for(lambda: window.feed is None)
            assert window.host.cget('state') == 'normal'
            yield 'shutdown', {'status': window.status.cget('text'), 'retry_enabled': True}
        finally:
            window.close()


async def reconfigure():
    market = Market(5, 1, lambda msg: None)
    await market.refresh_board()
    assert len(decode(market.frame('snapshot'))['rows']) == 5
    srv = await asyncio.start_server(market.session, HOST, 0, limit=512)
    with patch('server.fetch_board', side_effect=OSError('offline')):
        baseline = market.frame('snapshot')
        await market.refresh_board()
        stale = decode(market.frame('snapshot'))
        assert stale['stale'] and stale['rows'] == decode(baseline)['rows']
    async with srv:
        reader, writer = await asyncio.open_connection(HOST, srv.sockets[0].getsockname()[1])
        ticks = asyncio.create_task(market.ticks())
        try:
            writer.write(HELLO)
            initial = decode(await reader.readline())
            market.configure(20, 10)
            second = decode(await reader.readline(), initial['seq'])
            assert len(initial['rows']) == 5 and len(second['rows']) == 20 and second['type'] == 'snapshot'
            start = time.monotonic()
            msg = decode(await reader.readline(), second['seq'])
            elapsed = time.monotonic() - start
            assert msg['type'] == 'update' and elapsed < .6
            return {'stale_marked': True, 'symbols': '5 -> 20', 'hz': '1 -> 10', 'next_update_ms': round(elapsed*1000, 2)}
        finally:
            writer.close()
            await writer.wait_closed()
            ticks.cancel()
            await asyncio.gather(ticks, return_exceptions=True)


def load(n, count, hz, seconds=10):
    with server(count, hz) as (port, proc):
        barrier = threading.Barrier(n, timeout=10)

        def receive(_):
            with connection(port) as f:
                first = decode(f.readline())
                seq = first['seq']
                assert len(first['rows']) == count and not first['stale']
                barrier.wait()
                start = time.monotonic()
                sizes = []
                while time.monotonic() - start < seconds:
                    line = f.readline(LIMIT + 1)
                    msg = decode(line, seq)
                    assert len(msg['rows']) == count and msg['type'] == 'update' and not msg['stale']
                    seq = msg['seq']
                    sizes.append(len(line))
                return len(sizes), sum(sizes), time.monotonic() - start

        with ThreadPoolExecutor(max_workers=n) as workers:
            results = list(workers.map(receive, range(n)))
        frames, sizes, durations = zip(*results)
        duration = max(durations)
        rate = sum(frames) / duration
        assert proc.poll() is None and min(frames) >= seconds * hz * .75
        return dict(clients=n, symbols=count, hz=hz, duration_s=round(duration, 3),
                    updates=sum(frames), min_per_client=min(frames), msg_s=round(rate, 2),
                    KiB_s=round(sum(sizes)/duration/1024, 2), errors=0)


if __name__ == '__main__':
    if not __debug__:
        sys.exit('Run without -O')
    results = {'when': datetime.now().astimezone().isoformat(timespec='seconds'),
               'system': platform.platform(), 'python': platform.python_version(),
               'logical_cpu': os.cpu_count(), 'cpu': platform.processor()}
    for name, evidence in functional():
        results[name] = evidence
        print('PASS', name)
    gc.collect()  # Release Tcl objects on the GUI thread before starting load workers.
    results['config'] = asyncio.run(asyncio.wait_for(reconfigure(), timeout=35))
    for name, params in [('normal', (3, 12, 2)), ('stress', (12, 200, 20))]:
        results[name] = load(*params)
        print('PASS', name, results[name])
    (ROOT / 'Extra').mkdir(exist_ok=True)
    (ROOT / 'Extra/results.json').write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding='utf-8')
