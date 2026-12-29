import asyncio
import unittest
from unittest.mock import patch

from server import Market


class RateTests(unittest.IsolatedAsyncioTestCase):
    async def test_count_fanout_and_reset_when_idle(self):
        events = []
        market = Market(12, 2, events.append)
        clients = []
        tasks = []

        async def connected(reader, writer):
            q = asyncio.Queue()
            market.clients[writer] = q
            q.put_nowait(b'x'*1024)
            tasks.append(asyncio.create_task(market.send(writer, q)))

        listener = await asyncio.start_server(connected, '127.0.0.1', 0)
        async with listener:
            port = listener.sockets[0].getsockname()[1]
            try:
                for _ in range(3):
                    reader, writer = await asyncio.open_connection('127.0.0.1', port)
                    clients.append(writer)
                    await asyncio.wait_for(reader.readexactly(1024), 2)
                async def wait_for_writes():
                    while market.sent_frames < 3:
                        await asyncio.sleep(0)

                await asyncio.wait_for(wait_for_writes(), 2)
                market.measure_since = 10
                with patch('server.time') as clock:
                    clock.monotonic.side_effect = [12, 13]
                    market.sample_rates()
                    market.sample_rates()
                self.assertIn('1.50 tin/s', events[0])
                self.assertIn('1.50 KiB/s', events[0])
                self.assertIn('3 Client', events[0])
                self.assertIn('0.00 tin/s', events[1])
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                for writer in [*clients, *market.clients]:
                    writer.close()
                    await writer.wait_closed()
