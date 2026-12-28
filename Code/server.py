import argparse
import asyncio
from collections import deque
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import random
import sys

from protocol import HOST, PORT, TIMEOUT, HISTORY, encode, now_ms, subscribe

SYMBOLS = 'FPT VCB HPG VIC VNM MWG SSI BID TCB GAS VHM MBB ACB VRE VJC SAB VPB CTG MSN PLX GVR BVH VIB HDB POW STB TPB SHB BCM SSB'.split()
SYMBOLS += [f'S{i:03}' for i in range(31, 201)]


def validate(count, hz):
    if not 1 <= count <= 200 or not 1 <= hz <= 30:
        raise ValueError('Cần 1–200 mã và 1–30 lần/giây')


class Market:
    def __init__(self, count, hz, notify=print):
        validate(count, hz)
        self.count, self.hz, self.notify = count, hz, notify
        self.rows = [dict(symbol=s, price=random.randrange(250, 1300) * 100, change=0)
                     for s in SYMBOLS]
        self.seq, self.ts = 0, now_ms()
        # Warm up once on the server so late joiners see the same tape.
        self.trail = deque(maxlen=HISTORY)
        for age in reversed(range(HISTORY)):
            self.advance(self.ts - round(age * 1000 / hz))
        self.clients = {}
        self.connections = set()
        self.stop = asyncio.Event()
        self.changed = asyncio.Event()

    def log(self, message):
        logging.info(message)
        self.notify(message)

    def advance(self, stamp):
        moves, lots = [], []
        for row in self.rows:
            price = row['price']
            new = min(999900, max(1000, price + random.randint(-4, 4) * 100))
            size = random.randint(1, 9)
            row.update(price=new, change=new-price, volume=size*100)
            moves.append(str((new-price)//100 + 4))
            lots.append(str(size))
        self.trail.append((stamp, ''.join(moves), ''.join(lots)))

    def frame(self, kind):
        message = dict(type=kind, seq=self.seq, ts=self.ts, rows=self.rows[:self.count])
        if kind == 'snapshot':
            message['trail'] = [[ts, moves[:self.count], lots[:self.count]]
                                for ts, moves, lots in self.trail]
        return encode(message)

    def configure(self, count, hz):
        validate(count, hz)
        self.count, self.hz = count, hz
        self.publish('snapshot')
        self.changed.set()
        self.log(f'CONFIG symbols={count} hz={hz}')

    def publish(self, kind):
        self.seq += 1
        if kind == 'update':
            self.ts = max(now_ms(), self.ts + 1)
            self.advance(self.ts)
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
            writer.write(await queue.get())
            await asyncio.wait_for(writer.drain(), TIMEOUT)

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
            subscribe(line)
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
        server = await asyncio.start_server(self.session, host, port, limit=512)
        self.log(f'LISTEN {host}:{server.sockets[0].getsockname()[1]} symbols={self.count} hz={self.hz}')
        ticks = asyncio.create_task(self.ticks())
        try:
            await self.stop.wait()
        finally:
            server.close()
            tasks = [ticks, *self.connections]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await server.wait_closed()
            self.log('STOP')


def setup_log():
    logging.basicConfig(format='%(asctime)s %(message)s', level=logging.INFO,
                        handlers=[RotatingFileHandler(Path(__file__).with_name('server.log'),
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
