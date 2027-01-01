import asyncio
from io import BytesIO
import json
import threading
import unittest
from unittest.mock import patch

from feed import request_history, request_universe
from market_tools import MarketTools
from protocol import HOST, HELLO, decode, now_ms
from server import Market
from vilao import Settings, chat


def row(symbol, change=100):
    return dict(symbol=symbol, ts=1798530730000, price=45400, change=change, open=44600,
                high=45600, low=44600, volume=3642900, unrelated='never forward')


class Response(BytesIO):
    status = 200

    def getheader(self, name, default):
        return 'text/event-stream'


def sse(*deltas):
    lines = ['data: '+json.dumps({'choices':[{'delta':delta}]}) for delta in deltas]
    return Response(('\n\n'.join(lines)+'\n\ndata: [DONE]\n\n').encode())


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings('test-only', 'demo/model', True)
        self.messages = [dict(role='user',content='So sánh các mã')]
        self.packet = dict(rows=[row('FPT'),row('VCB',-500)],fetched=now_ms(),stale=False)

    def test_sse_split_calls_then_final_answer(self):
        start = dict(index=0, id='call_1', function={'name':'stock_', 'arguments':'{"sym'})
        end = dict(index=0, function={'name':'history','arguments':'bol":"VCB"}'})
        calls = sse({'tool_calls':[start]},{'tool_calls':[end]})
        answer = sse({'content':'Giá '},{'content':'VCB'})
        with patch('vilao.http.client.HTTPSConnection') as make, \
                patch('market_tools.request_universe',return_value=self.packet), \
                patch('market_tools.request_history',return_value=[row('VCB')]) as lookup:
            conn = make.return_value
            conn.getresponse.side_effect = [calls, answer]
            events = list(chat(self.settings,self.messages,('127.0.0.1',1234),threading.Event()))
            self.assertEqual(''.join(v for k,v in events if k=='text'), 'Giá VCB')
            lookup.assert_called_once_with(('127.0.0.1',1234),'VCB')
            last = json.loads(conn.request.call_args.kwargs['body'])['messages']
            self.assertEqual(last[-2]['tool_calls'][0]['function']['name'], 'stock_history')
            self.assertEqual(last[-1]['role'], 'tool')
            self.assertEqual(last[-1]['tool_call_id'], 'call_1')
            self.assertNotIn('never forward',last[-1]['content'])
            self.assertEqual(json.loads(last[-1]['content'])['rows'][0][0],'VCB')
            self.assertEqual(len(self.messages),1)

    def test_json_parallel_calls_and_disabled_mode(self):
        calls = [dict(id=str(i), type='function', function=dict(name='market_snapshot',
                 arguments=json.dumps(dict(sort=order,limit=1)))) for i,order in enumerate(['gainers','losers'])]
        result = Response(json.dumps({'choices':[{'message':{'tool_calls':calls}}]}).encode())
        answer = b'{"choices":[{"message":{"content":"OK"}}]}'
        with patch('vilao.http.client.HTTPSConnection') as make, \
                patch('market_tools.request_universe',return_value=self.packet) as lookup:
            conn = make.return_value
            conn.getresponse.side_effect = [result, Response(answer), Response(answer)]
            settings = Settings('test-only','demo/model',False)
            list(chat(settings,self.messages,('127.0.0.1',1234),threading.Event()))
            last = json.loads(conn.request.call_args.kwargs['body'])['messages']
            self.assertEqual([json.loads(m['content'])['rows'][0][0] for m in last[-2:]],['FPT','VCB'])
            self.assertEqual(lookup.call_count,1)
            list(chat(settings,self.messages,None,threading.Event()))
            self.assertNotIn('tools',json.loads(conn.request.call_args.kwargs['body']))

    def test_only_valid_read_only_parameters_reach_tcp(self):
        tools = MarketTools((HOST,1234))
        with patch('market_tools.request_universe') as lookup:
            for name, arg in [('other',{}),('stock_history',{'symbol':'X?'}),
                              ('market_snapshot',{'limit':True}),('market_snapshot',{'host':'example'}),
                              ('stock_history',{'symbol':'FPT','sessions':181})]:
                self.assertIn('error', tools.run(name,json.dumps(arg)))
            lookup.assert_not_called()


class TcpToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_full_scope_does_not_change_subscription(self):
        market = Market(3,2,lambda line: None)
        market.rows = [row(f'X{i:03}') for i in range(200)]
        market.fetched = now_ms()
        listener = await asyncio.start_server(market.session,HOST,0,limit=512)
        async with listener:
            address = listener.sockets[0].getsockname()
            reader,writer = await asyncio.open_connection(*address)
            try:
                writer.write(HELLO)
                snap = decode(await asyncio.wait_for(reader.readline(), 3))
                self.assertEqual(len(snap['rows']),3)
                all_data = await asyncio.to_thread(request_universe,address)
                self.assertEqual(len(all_data['rows']),200)
                with patch('server.fetch_history',return_value=[row('X199')]):
                    historic = await asyncio.to_thread(request_history,address,'X199')
                    self.assertEqual(historic[0]['symbol'],'X199')
                with self.assertRaisesRegex(ValueError,'unknown_symbol'):
                    await asyncio.to_thread(request_history,address,'BAD')
                market.publish('update')
                update = decode(await asyncio.wait_for(reader.readline(), 3),snap['seq'])
                self.assertEqual(len(update['rows']),3)
            finally:
                writer.close()
                await writer.wait_closed()
