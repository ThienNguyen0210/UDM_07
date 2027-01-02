import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from client import Board


class ActivityTests(unittest.TestCase):
    def test_log_survives_late_tool_calls_and_reopen(self):
        def provider(*args):
            yield 'progress', 'Đang đọc dữ liệu'
            yield 'tool', 'Bảng giá 200 mã'
            yield 'text', '**Nhận định**'
            yield 'tool', 'Lịch sử FPT'
            yield 'text', ' đã xong.'

        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=tmp), \
                patch('chat_ui.config_path', return_value=Path(tmp)/'.env'), patch('chat_ui.chat',provider):
            board = Board(autoconnect=False)
            errors = []
            board.report_callback_exception = lambda t,e,tb: errors.append(str(e))
            try:
                board.open_analysis()
                ui = board.analysis
                ui.path.write_text('VILAO_API_KEY=test-only\nVILAO_MODEL=demo/model\n', encoding='utf8')
                ui.suggest('Phân tích FPT')
                ui.start()
                ui.input.insert('1.0','Câu hỏi tiếp theo')
                deadline = time.monotonic()+12
                while ui.cancel_event and time.monotonic()<deadline:
                    board.update()
                    time.sleep(.01)
                self.assertFalse(errors,errors)
                self.assertFalse(ui.cancel_event)
                self.assertEqual(ui.input.get('1.0','end-1c'),'Câu hỏi tiếp theo')
                self.assertNotIn('Lịch sử',ui.status['text'])
                turn = ui.turn
                for _ in range(2):
                    activity = ui.activities[turn]
                    activity.header.invoke()
                    board.update()
                    log = activity.details.get('1.0','end')
                    self.assertIn('Bảng giá 200 mã',log)
                    self.assertIn('Lịch sử FPT',log)
                    self.assertIn('Hoàn tất',log)
                    self.assertNotIn('test-only',log)
                    self.assertIn('Nhận định đã xong.',ui.output.get('1.0','end'))
                    self.assertNotIn('Lịch sử FPT',str(ui.store.memory(ui.session)[1]))
                    ui.open_session(ui.session)
            finally:
                board.close()
