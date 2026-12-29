import unittest
from tempfile import TemporaryDirectory

from watchlist import Watchlist


class WatchlistTests(unittest.TestCase):
    def test_reopen_and_isolate_demo_profiles(self):
        with TemporaryDirectory() as folder:
            first = Watchlist(1, folder)
            self.assertEqual(first.load(), set())
            first.set_star('FPT', True)
            self.assertEqual(Watchlist(1, folder).load(), {'FPT'})
            self.assertEqual(Watchlist(2, folder).load(), set())
            first.set_star('FPT', False)
            self.assertEqual(Watchlist(1, folder).load(), set())

    def test_two_windows_do_not_clobber_other_stars(self):
        with TemporaryDirectory() as folder:
            a, b = Watchlist(0, folder), Watchlist(0, folder)
            a.load()
            b.load()
            a.set_star('VCB', True)
            b.set_star('VNM', True)
            a.set_star('VCB', False)
            self.assertEqual(a.load(), {'VNM'})
