import unittest
from types import SimpleNamespace
from threading import Lock
from unittest.mock import Mock, patch

from client import Board


class LoadingTests(unittest.TestCase):
    def test_wait_then_switch_symbol_and_finish_or_fail(self):
        board = Board(autoconnect=False)
        self.addCleanup(board.close)
        errors = []
        board.report_callback_exception = lambda kind, error, trace: errors.append(str(error))
        card = board.loading
        card.delay = 0
        board.update()
        source = SimpleNamespace(lock=Lock(), error=None, cancel=Mock(), history_for=Mock(return_value=([], False)),
                                 packet=dict(seq=1, fetched=1, rows=[dict(symbol='FPT'), dict(symbol='VCB')]))
        board.feed = board.source = source
        with patch.object(board, 'render_board'), patch.object(board, 'show_rate'):
            board.paint()
            board.update()
            self.assertTrue(card.winfo_ismapped())
            board.select_symbol('VCB')
            self.assertIn('VCB', card.detail['text'])
            card.hide()
            board.paint()
            board.update()
            self.assertFalse(card.winfo_ismapped())
            source.history_for.return_value = ([{}], False)
            board.paint()
            self.assertFalse(card.active)
            source.history_for.return_value = ([], False)
            board.select_symbol('FPT')
            board.update()
            self.assertTrue(card.winfo_ismapped())
            source.history_for.return_value = ([], True)
            board.paint()
            board.update()
            self.assertFalse(card.winfo_ismapped())
            self.assertFalse(errors, errors)

    def test_no_flash_after_fast_load_or_disconnect(self):
        board = Board(autoconnect=False)
        self.addCleanup(board.close)
        board.loading.delay = 0
        board.loading.wait('snapshot')
        board.disconnect()
        board.update()
        self.assertFalse(board.loading.winfo_ismapped())
        self.assertIsNone(board.loading.timer)
