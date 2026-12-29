from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from client import Board


class MenuTest(unittest.TestCase):
    def test_search_and_switch_views_before_first_snapshot(self):
        with TemporaryDirectory() as folder, patch.dict('os.environ', LOCALAPPDATA=folder), patch.object(Board, 'connect'):
            board = Board()
            try:
                board.update()
                board.query.set('FPT')
                board.nav.menus['Edit'].invoke(1)
                self.assertEqual(board.query.get(), '')
                board.nav.menus['View'].invoke(0)
                self.assertTrue(board.full_table)
                board.nav.interval('1W')
                self.assertEqual(board.period, '1W')
                self.assertFalse(board.full_table)
                board.nav.move(1)
                self.assertEqual(board.symbol, '')
            finally:
                board.close()
