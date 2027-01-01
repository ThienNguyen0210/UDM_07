from io import BytesIO
import json
import threading
import unittest
from unittest.mock import patch

import memory
from vilao import chat, Settings


class Stream(BytesIO):
    status = 200

    def getheader(self, name, default):
        return 'text/event-stream'


def reply(delta):
    data = json.dumps({'choices':[{'delta':delta}]})
    return Stream(('data: '+data+'\n\ndata: [DONE]\n\n').encode())


def batch(start, size):
    return reply({'tool_calls': [dict(index=i, id='call_'+str(i+start), type='function',
                  function=dict(name='market_snapshot',arguments=json.dumps({'limit':i+start+1})))
                  for i in range(size)]})


class LargeBatchTests(unittest.TestCase):
    def test_stream_more_than_six_calls_and_more_than_three_rounds(self):
        with patch('vilao.http.client.HTTPSConnection') as make, patch('vilao.MarketTools') as data:
            conn = make.return_value
            conn.getresponse.side_effect = [batch(i*12,12) for i in range(5)] + [reply({'content':'Done'})]
            data.return_value.run.return_value = dict(rows=[],universe_size=200,stale=False)
            events = list(chat(Settings('test-only','demo/model'),[dict(role='user',content='Q')],
                               ('127.0.0.1',1),threading.Event()))
            self.assertEqual(events[-1], ('text','Done'))
            messages = json.loads(conn.request.call_args.kwargs['body'])['messages']
            ids = [m['tool_call_id'] for m in messages if m['role']=='tool']
            self.assertEqual(ids, [f'call_{i}' for i in range(60)])
            self.assertEqual(data.return_value.run.call_count,60)

    def test_repeated_round_requests_final_answer(self):
        with patch('vilao.http.client.HTTPSConnection') as make, patch('vilao.MarketTools') as data:
            conn = make.return_value
            conn.getresponse.side_effect = [batch(0,1), batch(0,1),reply({'content':'Done'})]
            data.return_value.run.return_value = dict(rows=[],universe_size=200,stale=False)
            list(chat(Settings('test-only','demo/model'),[dict(role='user',content='Q')],('127.0.0.1',1),threading.Event()))
            self.assertNotIn('tools', json.loads(conn.request.call_args.kwargs['body']))

    def test_overflow_keeps_valid_json_and_full_period_bounds(self):
        rows = [['VCB',str(i),100+i,0,0,20,100+i,105+i,96+i] for i in range(300)]
        tool = dict(role='tool',tool_call_id='abc',content=json.dumps(dict(interval='1D',rows=rows)))
        messages = [dict(role='system',content='S'),dict(role='user',content='Q'),
                    dict(role='assistant',content=None,tool_calls=[dict(id='abc')]),tool]
        with patch('memory.MAX_CONTEXT', 1800):
            result = memory.fit(messages,output=200)
            self.assertLessEqual(memory.size(result)+200,1800)
            data = json.loads(result[-1]['content'])
            self.assertTrue(data['sampled'])
            self.assertEqual(data['total_volume'],6000)
            self.assertEqual(data['rows'][-1],rows[-1])
            self.assertEqual(result[-1]['tool_call_id'],'abc')
            self.assertEqual(len(json.loads(tool['content'])['rows']),300)
