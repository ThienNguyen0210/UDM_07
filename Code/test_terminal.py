import unittest
from client import Board
from terminal_view import estimate


class TerminalTests(unittest.TestCase):
    def test_estimate(self):
        self.assertEqual(estimate('44000','100',45500,False),(4400000,150000))
        self.assertEqual(estimate('44000','100',45500,True),(4400000,-150000))
        for value in ('0','-5','1.5','NaN','1e8',''):
            with self.assertRaises(ValueError):
                estimate('44000',value,45500,False)

    def test_switch_and_resize(self):
        b=Board(autoconnect=False)
        self.addCleanup(b.close)
        errors=[]
        b.report_callback_exception=lambda kind,ex,tb:errors.append(str(ex))
        b.geometry('1280x700')
        b.update()
        b.symbol='FPT'
        row=dict(symbol='FPT',price=44000,change=100,open=43900,low=43400,high=44600,volume=3000,ts=1798530730000)
        b.history=[row]
        b.render_board([row])
        b.update()
        self.assertTrue(b.terminal.panel.winfo_ismapped())
        self.assertEqual(b.terminal.price.get(),'44000')
        self.assertEqual(b.terminal.lines[0][1]['text'],'44,000')
        self.assertEqual(b.terminal.lines[1][1]['text'],'')
        b.terminal.price.set('44500')
        b.render_board([row])
        self.assertEqual(b.terminal.price.get(),'44500')
        for w,h in [(750,500),(550,330),(1260,690)]:
            b.geometry(f'{w}x{h}')
            b.update()
            self.assertGreater(b.chart.winfo_width(),240)
            b.switch_view()
            b.update()
            self.assertTrue(b.book.winfo_ismapped())
            self.assertFalse(b.terminal.panel.winfo_ismapped())
            b.switch_view()
            b.update()
        self.assertFalse(errors,errors)
