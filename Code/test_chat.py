import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from chat_store import ChatStore
from memory import recall
from client import Board


class SessionTests(unittest.TestCase):
    def test_persistence_isolation_and_deletion(self):
        with tempfile.TemporaryDirectory() as folder:
            a = ChatStore(1, folder)
            b = ChatStore(2, folder)
            first = a.create('FPT')
            second = a.create('VCB')
            for i in range(15):
                turn = a.begin(first, 'Question '+str(i), 'FPT', '02/01/2027')
                a.finish(turn, 'Answer '+str(i), '')
            a.begin(first, 'Cancelled', 'FPT', '02/01/2027')
            a.rename(first, 'FPT notes')
            b.delete(first)
            self.assertEqual(b.sessions(), [])
            self.assertEqual(b.memory(first)[2], [])
            self.assertEqual(a.memory(second)[2], [])
            reopened = ChatStore(1, folder)
            self.assertEqual(len(reopened.messages(first)), 16)
            prompts = [dict(role='system', content=''), dict(role='user', content='Next')]
            history = recall(reopened, first, prompts)[0][1:-1]
            self.assertEqual(len(history), 30)
            self.assertIn('Question 0', history[0]['content'])
            self.assertEqual(history[-1]['content'], 'Answer 14')
            reopened.delete(first)
            self.assertFalse(a.messages(first))
            self.assertEqual([item['title'] for item in a.sessions()], ['VCB'])

    def test_gui_follows_up_in_same_session_after_reopen(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, LOCALAPPDATA=folder), \
                patch('chat_ui.config_path', return_value=Path(folder)/'.env'), \
                patch('chat_ui.chat') as provider:
            provider.side_effect = lambda *args: iter([('text', '**Đã nhận '), ('text', 'FPT**')])
            board = Board(autoconnect=False)
            errors = []
            board.report_callback_exception = lambda typ, exc, tb: errors.append(str(exc))
            board.rows = {'FPT': dict(symbol='FPT', ts=1798530730000, price=45400, change=600,
                                      open=44600, high=45600, low=44600, volume=3642900)}
            board.symbol = 'FPT'
            board.feed = SimpleNamespace(packet={'stale':False}, error=None, cancel=lambda: None,
                                         address=('127.0.0.1', 9070))

            def ask(text):
                ui = board.analysis
                ui.suggest(text)
                ui.start()
                until = time.monotonic() + 15
                while ui.cancel_event and time.monotonic() < until:
                    board.update()
                    time.sleep(.01)
                self.assertFalse(errors, errors)
                self.assertIsNone(ui.cancel_event)
                self.assertIn('Đã nhận FPT', ui.output.get('1.0', 'end'))
                return provider.call_args.args[1]

            try:
                board.open_analysis()
                ui = board.analysis
                ui.path.write_text('VILAO_API_KEY=test-only\nVILAO_MODEL=demo/model\n', encoding='utf8')
                self.assertFalse(hasattr(ui, 'options'))
                long_question = 'Phân tích FPT và VCB. ' * 550
                self.assertEqual(ask(long_question)[-1]['content'], long_question.strip())
                self.assertEqual(ui.output.tag_cget('question', 'justify'), 'right')
                self.assertEqual(ui.output.tag_cget('ai', 'justify'), 'left')
                session = ui.session
                ui.close()
                board.open_analysis()
                ui = board.analysis
                self.assertEqual(ui.session, session)
                messages = ask('Còn thanh khoản?')
                self.assertEqual([m['role'] for m in messages], ['system', 'user', 'assistant', 'user'])
                self.assertEqual(messages[2]['content'], '**Đã nhận FPT**')
                self.assertTrue(ui.output.tag_ranges('strong'))
                ui.new()
                board.feed = None
                self.assertEqual(len(ask('Phiên khác')), 2)
                self.assertIsNone(provider.call_args.args[2])
                self.assertNotEqual(session, ui.session)
                self.assertEqual(len(ui.ids), 2)
                self.assertNotIn(b'test-only', ui.store.path.read_bytes())
            finally:
                board.close()
