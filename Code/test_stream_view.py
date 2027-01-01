import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from client import Board


class StreamingViewTests(unittest.TestCase):
    def test_formatted_while_provider_still_running_then_reopen(self):
        hold = threading.Event()

        def provider(*args):
            yield 'text', '### Phiên hiện tại\n\n| Chỉ tiêu | Giá trị |\n|---|---|\n'
            yield 'text', '| Giá | **44.050 VND** |\n| Thay đổi | -1,23% |\n\n'
            hold.wait(8)
            yield 'text', '**Kết luận**: chú ý thanh khoản.'

        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, LOCALAPPDATA=folder), \
             patch('chat_ui.config_path', return_value=Path(folder)/'.env'), patch('chat_ui.chat', provider):
            board = Board(autoconnect=False)
            errors = []
            board.report_callback_exception = lambda typ, exc, tb: errors.append(str(exc))
            try:
                board.open_analysis()
                w = board.analysis
                w.path.write_text('VILAO_API_KEY=test-only\nVILAO_MODEL=demo/model\n',encoding='utf8')
                w.suggest('Phân tích')
                w.start()

                def until(condition):
                    end = time.monotonic()+6
                    while not condition():
                        board.update()
                        self.assertFalse(errors, errors)
                        self.assertLess(time.monotonic(),end)
                        time.sleep(.01)

                until(lambda: w.output.tag_ranges('thead'))
                self.assertIsNotNone(w.cancel_event)
                visible = w.output.get('1.0','end')
                self.assertIn('44.050 VND',visible)
                self.assertNotIn('###',visible)
                self.assertNotIn('|---|',visible)
                hold.set()
                until(lambda: not w.cancel_event)
                self.assertEqual(w.output.get('1.0','end').count('44.050 VND'),1)
                self.assertIn('**Kết luận**',w.store.messages(w.session)[0]['answer'])
                w.open_session(w.session)
                self.assertTrue(w.output.tag_ranges('strong'))
            finally:
                hold.set()
                board.close()
