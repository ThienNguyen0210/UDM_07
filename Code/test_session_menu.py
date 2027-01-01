import os
import tempfile
import unittest
from unittest.mock import patch

from client import Board


class SessionActionTests(unittest.TestCase):
    def test_rename_and_delete_target_without_losing_active_draft(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, LOCALAPPDATA=folder):
            board = Board(autoconnect=False)
            try:
                board.open_analysis()
                ui = board.analysis
                first = ui.store.create('FPT')
                other = ui.store.create('VCB')
                turn = ui.store.begin(other, 'Giá?', 'VCB', 'today')
                ui.store.finish(turn, 'Một câu trả lời', '')
                ui.store.save_memory(other, 0, turn, 'Tóm tắt')
                ui.refresh_sessions()
                ui.open_session(first)
                ui.suggest('Chưa gửi')
                menu = ui.session_menu
                menu.target = other
                with patch('session_menu.simpledialog.askstring', return_value='  So sánh  VCB '):
                    menu.rename()
                self.assertEqual(menu.title(other), 'So sánh VCB')
                with patch('session_menu.messagebox.askyesno', return_value=False):
                    menu.delete()
                self.assertEqual(ui.store.memory(other)[1], 'Tóm tắt')
                with patch('session_menu.messagebox.askyesno', return_value=True):
                    menu.delete()
                    self.assertNotIn(other, ui.ids)
                    self.assertEqual(ui.session, first)
                    self.assertEqual(ui.input.get('1.0', 'end-1c'), 'Chưa gửi')
                    self.assertEqual(ui.store.memory(other), (0, '', []))
                    menu.delete_button.invoke()
                    self.assertIsNone(ui.session)
                    self.assertFalse(ui.store.sessions())
            finally:
                board.close()
