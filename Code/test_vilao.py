from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

from client import Board
from vilao import AnalysisError, Settings, analyze, load_settings, market_prompt, save_settings


class Response(BytesIO):
    status = 200

    def getheader(self, name, default):
        return 'text/event-stream'


class VilaoTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings('test-only', 'demo/model', True)
        self.cancel = threading.Event()

    def test_local_settings_roundtrip(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'.env'
            path.write_text('OTHER=keep\nVILAO_MODEL=old\n', encoding='utf8')
            save_settings(path, self.settings)
            self.assertEqual(load_settings(path), self.settings)
            self.assertIn('OTHER=keep', path.read_text())
            self.assertNotIn('test-only', repr(self.settings))

    def test_stream_and_request_format(self):
        packet = ': ping\n\ndata: {"choices":[{"delta":{"content":"Giá"}}]}\n\ndata: {"choices":[{"delta":{"content":" tăng"}}]}\n\ndata: [DONE]\n\n'
        with patch('vilao.http.client.HTTPSConnection') as make:
            conn = make.return_value
            conn.getresponse.return_value = Response(packet.encode())
            self.assertEqual(list(analyze(self.settings, 'Xin chào', self.cancel)), ['Giá', ' tăng'])
            args, fields = conn.request.call_args
            self.assertEqual(args, ('POST', '/v1/chat/completions'))
            self.assertEqual(make.call_args.args[0], 'api.vilao.ai')
            self.assertEqual(fields['headers']['Authorization'], 'Bearer test-only')
            self.assertEqual(json.loads(fields['body']), dict(model='demo/model', max_tokens=16384,
                             stream=True, messages=[dict(role='user', content='Xin chào')]))
            conn.close.assert_called_once()

    def test_json_and_partial_stream(self):
        with patch('vilao.http.client.HTTPSConnection') as make:
            conn = make.return_value
            conn.getresponse.return_value = Response(b'{"choices":[{"message":{"content":"OK"}}]}')
            regular = Settings('test-only', 'demo/model', False)
            self.assertEqual(list(analyze(regular, 'a', self.cancel)), ['OK'])
            self.assertFalse(json.loads(conn.request.call_args.kwargs['body'])['stream'])
            conn.getresponse.return_value = Response(b'data: {"choices":[]}\n')
            with self.assertRaises(AnalysisError):
                list(analyze(self.settings, 'a', self.cancel))
            self.cancel.set()
            self.assertEqual(list(analyze(regular,'a', self.cancel)), [])
            self.assertEqual(conn.request.call_count, 2)

    def test_market_context_and_dialog(self):
        with TemporaryDirectory() as folder, patch('chat_ui.config_path', return_value=Path(folder)/'.env'):
            board = Board(autoconnect=False)
            try:
                board.open_analysis()
                board.update()
                window = board.analysis
                window.suggest('Xin chào')
                window.start()
                self.assertEqual(window.input.get('1.0', 'end-1c'), 'Xin chào')
                self.assertIsNone(window.cancel_event)
                save_settings(window.path, self.settings)
                window.close()
                board.open_analysis()
                self.assertEqual(board.analysis.settings(), self.settings)
                board.analysis.start()
                self.assertIsNone(board.analysis.cancel_event)
                row = dict(symbol='VCB',ts=1798530730000,price=45400,change=600,volume=3642900,
                           open=44600,high=45600,low=44600,extra='private')
                prompt = market_prompt({'VCB':row}, 'VCB', [row], True)
                self.assertNotIn('private',prompt)
                self.assertNotIn('test-only',prompt)
                self.assertIn('VCB',prompt)
                self.assertIn('45400',prompt)
            finally:
                board.close()
