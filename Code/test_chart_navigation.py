import tkinter as tk
import unittest
from types import SimpleNamespace

from candles import Candle
from charts import Chart


class NavigationTests(unittest.TestCase):
    def test_pan_bounds_zoom_and_return(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.geometry('900x460')
        chart = Chart(root)
        chart.pack(fill='both', expand=True)
        root.update()
        chart.bars = [Candle(1700000000000 + i*86400000, 100, 102, 99, 101, i) for i in range(180)]
        chart.draw()
        self.assertEqual(chart.visible[-1], chart.bars[-1])
        chart.begin_drag(SimpleNamespace(x=50))
        chart.drag(SimpleNamespace(x=50 + 15*chart.step))
        self.assertEqual(chart.visible[-1], chart.bars[-16])
        chart.drag(SimpleNamespace(x=9000))
        self.assertEqual(chart.visible[0], chart.bars[0])
        chart.end_drag()
        chart.zoom(20)
        self.assertEqual(len(chart.visible), 92)
        chart.latest()
        self.assertEqual(chart.visible[-1], chart.bars[-1])
        chart.offset = 80
        chart.bars = chart.bars[:7]
        chart.draw()
        self.assertEqual(chart.visible, chart.bars)
        self.assertEqual(chart.offset, 0)
