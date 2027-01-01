import json
from io import BytesIO
import tempfile
import threading
import unittest
from unittest.mock import patch

from chat_store import ChatStore
from vilao import chat, Settings, AnalysisError


class Reply(BytesIO):
    status = 200

    def getheader(self, name, default):
        return 'text/event-stream'


def packet(text, reason, stream):
    field = 'delta' if stream else 'message'
    raw = json.dumps({'choices': [{field: {'content': text}, 'finish_reason': reason}]}, ensure_ascii=False)
    if stream:
        raw = 'data: '+raw+'\n\ndata: [DONE]\n\n'
    return Reply(raw.encode())


class LongReplies(unittest.TestCase):
    def test_preserve_last_delta_and_join_continuation_after_length(self):
        question = 'Bảng giá ' * 4000
        messages = [dict(role='system', content='system'),dict(role='user',content=question)]
        first = '# Kết quả\n' + 'Dữ liệu. ' * 1800 + '**F'
        for stream in (False, True):
            with self.subTest(stream=stream), patch('vilao.http.client.HTTPSConnection') as make:
                conn = make.return_value
                conn.getresponse.side_effect = [packet(first, 'length', stream), packet('PT**', 'stop', stream)]
                events = list(chat(Settings('test-only','demo/model',stream), messages, ('127.0.0.1',1), threading.Event()))
                self.assertEqual(''.join(value for kind,value in events if kind=='text'),first+'PT**')
                body = json.loads(conn.request.call_args.kwargs['body'])
                self.assertEqual(body['messages'][1]['content'],question)
                self.assertEqual(body['messages'][-2]['content'],first)
                self.assertNotIn('tools', body)
                self.assertEqual(len(messages), 2)

    def test_bounded_continuation_and_partial_storage(self):
        with patch('vilao.http.client.HTTPSConnection') as make:
            conn = make.return_value
            conn.getresponse.side_effect = [packet('fragment', 'length', False) for _ in range(4)]
            fragments = []
            with self.assertRaises(AnalysisError):
                for kind,value in chat(Settings('test-only','demo/model',False),
                                       [dict(role='user',content='Q')],None,threading.Event()):
                    if kind=='text':
                        fragments.append(value)
            self.assertEqual(conn.request.call_count,4)
        with tempfile.TemporaryDirectory() as folder:
            db = ChatStore(1, folder)
            session = db.create('test')
            turn = db.begin(session, 'question', 'VIC', 'today')
            db.keep_partial(turn, ''.join(fragments))
            self.assertEqual(db.messages(session)[0]['partial'],'fragment'*4)
            self.assertFalse(db.memory(session)[2])
            db.delete(session)
            self.assertFalse(db.messages(session))
