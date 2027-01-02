import unittest
from indicators import rsi
from candles import Candle
from client import Board


class IndicatorsTest(unittest.TestCase):
    def test_wilder_sequence(self):
        values = rsi([10,12,11,12,11],3)
        self.assertEqual(values[:3],[None]*3)
        self.assertAlmostEqual(values[3],75)
        self.assertAlmostEqual(values[4],600/11)
        self.assertEqual(rsi(list(range(20)))[-1],100)
        self.assertEqual(rsi([20]*15)[-1],50)
        self.assertEqual(rsi(list(range(20,0,-1)))[-1],0)

    def test_pan_and_toggle(self):
        b = Board(autoconnect=False)
        self.addCleanup(b.close)
        b.geometry('1340x760')
        b.update()
        chart = b.chart
        chart.bars = [Candle(1700000000000+i*86400000,100,120,80,90+i%25,1000) for i in range(125)]
        chart.offset=15
        b.change_indicator('rsi_period',21)
        self.assertAlmostEqual(chart.oscillator[-1],rsi([v.close for v in chart.bars],21)[-16])
        b.change_indicator('show_volume',False)
        self.assertIsNotNone(chart.rsi_top)
        b.change_indicator('show_rsi',False)
        self.assertFalse(chart.oscillator)
