import argparse
import asyncio
from http.client import HTTPException
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sys
import time

from market_data import POLL_SECONDS, fetch_board, fetch_history, fetch_range
from history_range import Range
from protocol import HOST, PORT, TIMEOUT, MAX_SYMBOLS, encode, now_ms, parse_request, FundamentalsRequest
from fundamentals import fetch_fundamentals

SOURCE_ERRORS = (ValueError, OSError, HTTPException, RecursionError)


def validate(count, hz):
    if not 1 <= count <= MAX_SYMBOLS or not 1 <= hz <= 30:
        raise ValueError('Cần 1–200 mã và 1–30 lần/giây')


class Market:
    def __init__(self, count, hz, notify=print):
        validate(count, hz)
        self.count, self.hz, self.notify = count, hz, notify
        self.rows = []
        self.seq = self.fetched = 0
        self.stale = True
        self.history_cache = {}
        self.history_lock = asyncio.Lock()
        self.range_slots = asyncio.Semaphore(2)
        self.fund_cache = {}
        self.fund_lock = asyncio.Lock()
        self.sent_frames = self.sent_bytes = 0
        self.measure_since = time.monotonic()
        self.clients = {}
        self.connections = set()
        self.stop = asyncio.Event()
        self.changed = asyncio.Event()

    def log(self, message):
        logging.info(message)
        self.notify(message)

    async def refresh_board(self):
        symbols = [row['symbol'] for row in self.rows]
        try:
            rows = await asyncio.to_thread(fetch_board, symbols)
            if any(new['ts'] < old['ts'] for new, old in zip(rows, self.rows)):
                raise ValueError('Dữ liệu nguồn lùi thời gian')
        except SOURCE_ERRORS as exc:
            self.stale = True
            if not self.rows:
                raise OSError(f'Không tải được giá VNDIRECT: {exc}') from exc
            self.log(f'ERROR VNDIRECT {exc}')
            return
        self.rows, self.fetched, self.stale = rows, now_ms(), False
        self.log(f'VNDIRECT fetched={self.fetched} symbols={len(rows)}')

    async def poll(self):
        while True:
            await asyncio.sleep(POLL_SECONDS)
            await self.refresh_board()

    async def history(self, symbol):
        if symbol not in {r['symbol'] for r in self.rows}:
            raise ValueError('unknown_symbol')
        async with self.history_lock:
            cached = self.history_cache.get(symbol)
            if cached and now_ms() - cached[0] < 300_000:
                return cached[1]
            try:
                rows = await asyncio.to_thread(fetch_history, symbol)
            except SOURCE_ERRORS as exc:
                self.log(f'ERROR history {symbol}: {exc}')
                raise ValueError('history_unavailable') from exc
            packet = encode(dict(type='history', rows=rows))
            self.history_cache[symbol] = now_ms(), packet
            return packet

    async def fundamentals(self, request):
        if request.symbol not in {row['symbol'] for row in self.rows}:
            raise ValueError('unknown_symbol')
        async with self.fund_lock:
            cached = self.fund_cache.get(request)
            if cached and time.monotonic() < cached[0]:
                return cached[1]
            try:
                result = await asyncio.to_thread(fetch_fundamentals, request)
            except SOURCE_ERRORS as exc:
                raise ValueError('fundamentals_unavailable') from exc
            packet = encode(dict(type='fundamentals', **result))
            if len(self.fund_cache) >= 256:
                self.fund_cache.pop(next(iter(self.fund_cache)))
            ttl = 60 if result['unavailable'] else 900
            self.fund_cache[request] = time.monotonic()+ttl, packet
            self.log(f'FUNDAMENTALS {request.symbol} cutoff={request.end_date} missing={result["unavailable"]}')
            return packet

    async def send_range(self, writer, window):
        if window.symbol not in {row['symbol'] for row in self.rows}:
            raise ValueError('unknown_symbol')
        async with self.range_slots:
            try:
                rows = await asyncio.to_thread(fetch_range, window)
            except SOURCE_ERRORS as exc:
                self.log(f'ERROR history_range {window.symbol} {exc}')
                raise ValueError('history_unavailable') from exc
        self.log(f'RANGE {window.symbol} {window.start_date}..{window.end_date} '
                 f'sessions={window.from_session}:{window.to_session} rows={len(rows)}')
        # Short frames keep the existing 64 KiB protocol limit. EOF alone never means success.
        for i in range(0, len(rows), 180):
            writer.write(encode(dict(type='history', rows=rows[i:i+180])))
            await asyncio.wait_for(writer.drain(), TIMEOUT)
        writer.write(encode(dict(type='history_end', symbol=window.symbol, count=len(rows))))
        await asyncio.wait_for(writer.drain(), TIMEOUT)

    def frame(self, kind, *, all_symbols=False):
        rows = self.rows if all_symbols else self.rows[:self.count]
        return encode(dict(type=kind, seq=self.seq, ts=now_ms(), fetched=self.fetched,
                           stale=self.stale, rows=rows))

    def configure(self, count, hz):
        validate(count, hz)
        self.count, self.hz = count, hz
        self.publish('snapshot')
        self.changed.set()
        self.log(f'CONFIG symbols={count} hz={hz}')

    def publish(self, kind):
        self.seq += 1
        packet = self.frame(kind)
        for writer, queue in list(self.clients.items()):
            if queue.full():
                self.log('ERROR slow_client: queue full')
                writer.close()
                del self.clients[writer]
            else:
                queue.put_nowait(packet)

    async def ticks(self):
        loop = asyncio.get_running_loop()
        deadline = loop.time()
        while True:
            deadline += 1 / self.hz
            try:
                await asyncio.wait_for(self.changed.wait(), max(0, deadline - loop.time()))
                self.changed.clear()
                deadline = loop.time()
                continue
            except asyncio.TimeoutError:
                pass
            self.publish('update')
            deadline = max(deadline, loop.time() - 1 / self.hz)

    async def send(self, writer, queue):
        while True:
            packet = await queue.get()
            writer.write(packet)
            await asyncio.wait_for(writer.drain(), TIMEOUT)
            self.sent_frames += 1
            self.sent_bytes += len(packet)

    def sample_rates(self):
        now = time.monotonic()
        elapsed = now - self.measure_since
        if elapsed < 1:
            return
        self.notify(f'RATE {self.sent_frames/elapsed:.2f} tin/s   |   '
                    f'{self.sent_bytes/1024/elapsed:,.2f} KiB/s   |   {len(self.clients)} Client')
        self.measure_since = now
        self.sent_frames = self.sent_bytes = 0

    async def rates(self):
        while True:
            await asyncio.sleep(1)
            self.sample_rates()

    async def session(self, reader, writer):
        peer = writer.get_extra_info('peername')
        task = asyncio.current_task()
        self.connections.add(task)
        self.log(f'OPEN {peer}')
        try:
            try:
                line = await asyncio.wait_for(reader.readline(), TIMEOUT)
            except ValueError:
                raise ValueError('request_too_long') from None
            symbol = parse_request(line)
            if isinstance(symbol, Range):
                await asyncio.wait_for(self.send_range(writer, symbol), 90)
                return
            if symbol:
                if isinstance(symbol, FundamentalsRequest):
                    packet = await asyncio.wait_for(self.fundamentals(symbol), 24)
                elif symbol == 'universe':
                    packet = self.frame('snapshot', all_symbols=True)
                    self.log(f'UNIVERSE {peer} symbols={len(self.rows)}')
                else:
                    packet = await asyncio.wait_for(self.history(symbol), 14)
                writer.write(packet)
                await asyncio.wait_for(writer.drain(), TIMEOUT)
                return
            queue = asyncio.Queue(maxsize=8)
            queue.put_nowait(self.frame('snapshot'))
            self.clients[writer] = queue
            self.log(f'SUBSCRIBE {peer} clients={len(self.clients)}')
            sender = asyncio.create_task(self.send(writer, queue))
            # A second request is invalid; EOF removes the client even between ticks.
            incoming = asyncio.create_task(reader.read(1))
            try:
                await asyncio.wait([sender, incoming], return_when=asyncio.FIRST_COMPLETED)
                if sender.done():
                    sender.result()
                elif incoming.result():
                    raise ValueError('already_subscribed')
            finally:
                incoming.cancel()
                sender.cancel()
                await asyncio.gather(incoming, sender, return_exceptions=True)
        except (ValueError, asyncio.TimeoutError) as exc:
            code = str(exc) or 'timeout'
            self.log(f'ERROR {peer} {code}')
            if not writer.is_closing():
                writer.write(encode(dict(type='error', code=code)))
                try:
                    await asyncio.wait_for(writer.drain(), 1)
                except (OSError, asyncio.TimeoutError):
                    pass
        except OSError as exc:
            self.log(f'ERROR {peer} {exc}')
        finally:
            self.clients.pop(writer, None)
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), 1)
            except (OSError, asyncio.TimeoutError):
                pass
            self.connections.discard(task)
            self.log(f'CLOSE {peer} clients={len(self.clients)}')

    async def run(self, host, port):
        self.loop = asyncio.get_running_loop()
        await self.refresh_board()
        if self.stop.is_set():
            return
        server = await asyncio.start_server(self.session, host, port, limit=512)
        self.log(f'LISTEN {host}:{server.sockets[0].getsockname()[1]} symbols={self.count} hz={self.hz}')
        ticks = asyncio.create_task(self.ticks())
        poll = asyncio.create_task(self.poll())
        self.measure_since = time.monotonic()
        meter = asyncio.create_task(self.rates())
        try:
            await self.stop.wait()
        finally:
            server.close()
            tasks = [ticks, poll, meter, *self.connections]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await server.wait_closed()
            self.log('STOP')


def setup_log():
    path = Path(__file__).with_name('server.log')
    if getattr(sys, 'frozen', False):
        folder = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'MarketPulse'
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f'server-{os.getpid()}.log'
    logging.basicConfig(format='%(asctime)s %(message)s', level=logging.INFO,
                        handlers=[RotatingFileHandler(path,
                                  maxBytes=2_000_000, backupCount=2, encoding='utf-8')])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description='Market Pulse • TCP server')
    p.add_argument('--host', default=HOST)
    p.add_argument('--port', type=int, default=PORT)
    p.add_argument('--count', type=int, default=12)
    p.add_argument('--hz', type=int, default=2)
    p.add_argument('--headless', action='store_true')
    p.add_argument('--demo', action='store_true')
    args = p.parse_args()
    try:
        setup_log()
        validate(args.count, args.hz)
        if not 1 <= args.port <= 65535:
            raise ValueError('Port: 1–65535')
        if args.headless:
            asyncio.run(Market(args.count, args.hz).run(args.host, args.port))
        else:
            from desktop import Control
            Control(args, Market, validate).mainloop()
    except KeyboardInterrupt:
        pass
    except (ValueError, OSError) as exc:
        logging.error('ERROR %s', exc)
        sys.exit(str(exc))
