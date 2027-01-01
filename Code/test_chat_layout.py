import os
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from client import Board


class ChatLayoutTests(unittest.TestCase):
    def test_search_narrow_layout_and_keep_draft(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=tmp):
            b = Board(autoconnect=False)
            try:
                b.open_analysis()
                w = b.analysis
                errors = []
                b.report_callback_exception = lambda kind,exc,trace: errors.append(str(exc))
                w.store.create('Phân tích FPT')
                other = w.store.create('VIC dài hạn')
                w.search.set('vic')
                self.assertEqual(w.ids,[other])
                w.open_session(other)
                w.suggest('Bản nháp')
                w.ask_period()
                self.assertIn('Bản nháp',w.input.get('1.0','end'))
                for width,height in [(1080,700),(700,450),(1050,720)]:
                    w.geometry(f'{width}x{height}')
                    b.update()
                    self.assertEqual(w.sidebar_hidden,width<920)
                    self.assertGreater(w.output.winfo_height(),80)
                    self.assertTrue(w.send.winfo_ismapped())
                    self.assertGreater(w.input.winfo_width(),200)
                    self.assertFalse(errors,errors)
            finally:
                b.close()
