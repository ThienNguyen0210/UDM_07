"""Tk candlestick chart, moving averages and volume."""
import tkinter as tk

from candles import local_time
from indicators import rsi
from desktop import GOLD, MINT, MUTED, PANEL, RED, TEXT

GRID, PURPLE = '#292e37', '#ba8cff'


def clock(ts):
    return local_time(ts).strftime('%d/%m/%y')


class Chart(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, bg=PANEL, highlightthickness=0, width=1, height=1)
        self.bars = []
        self.show_rsi = True
        self.show_volume = True
        self.rsi_period = 14
        self.config(bg='#0b0e11')
        self.pointer = None
        self.mode, self.ma, self.limit = 'Nến', True, 72
        self.offset = 0
        self.drag_origin = None
        self.bind('<ButtonPress-1>', self.begin_drag)
        self.bind('<B1-Motion>', self.drag)
        self.bind('<ButtonRelease-1>', self.end_drag)
        self.bind('<Double-Button-1>', self.latest)
        self.bind('<Home>', self.latest)
        self.bind('<Configure>', lambda _: self.draw())
        self.bind('<MouseWheel>', lambda e: self.zoom(-10 if e.delta > 0 else 10))
        self.bind('<Motion>', self.hover)
        self.bind('<Leave>', lambda _: self.hover(None))

    def zoom(self, amount):
        self.limit = min(200, max(12, self.limit + amount))
        self.draw()

    def begin_drag(self, event):
        if self.bars and hasattr(self, 'step'):
            self.focus_set()
            self.drag_origin = event.x, self.offset, self.step
            self.configure(cursor='fleur')

    def drag(self, event):
        if not self.drag_origin:
            return
        x, offset, step = self.drag_origin
        new_offset = max(0, offset + round((event.x-x)/step))
        if self.offset != new_offset:
            self.offset = new_offset
            self.pointer = None
            self.draw()

    def end_drag(self, event=None):
        self.drag_origin = None
        self.configure(cursor='')

    def latest(self, event=None):
        self.end_drag()
        self.offset = 0
        self.pointer = None
        self.draw()

    def text(self, x, y, label, color=MUTED, anchor='w', size=9, tag='plot'):
        self.create_text(x, y, anchor=anchor, text=label, fill=color,
                         font=('Consolas', size), tags=tag)

    def draw(self):
        self.delete('all')
        w, h = self.winfo_width(), self.winfo_height()
        if w < 150 or h < 90:
            return
        if not self.bars:
            self.offset = 0
            self.text(w/2, h/2, 'Chưa có dữ liệu', anchor='center')
            return
        compact = h < 260 or w < 520
        self.right = right = w - (64 if compact else 82)
        self.top = top = 24 if compact else 48
        self.bottom = bottom = h - 21
        self.rsi_top = None
        self.oscillator = []
        if self.show_rsi and h >= 245:
            self.rsi_top = bottom - max(68, int((bottom-top)*.24))
            bottom = self.rsi_top - 7
        base = bottom - max(18, (bottom-top)*.19) if self.show_volume else bottom
        count = min(self.limit, max(1, int(right//4)))
        self.offset = min(self.offset, max(0, len(self.bars)-count))
        end = len(self.bars)-self.offset
        offset = max(0, end-count)
        self.visible = bars = self.bars[offset:end]
        self.step = step = (right-12)/max(12, len(bars))
        self.x0 = right-6-(len(bars)-.5)*step
        xs = [self.x0 + i*step for i in range(len(bars))]
        low, high = min(b.low for b in bars), max(b.high for b in bars)
        curves = []
        if self.ma:
            for period, color in [(7, GOLD), (25, PURPLE)]:
                series = [(xs[i-offset], sum(b.close for b in self.bars[i-period+1:i+1])/period)
                          for i in range(max(offset, period-1), end)]
                if series:
                    low = min(low, min(p for _, p in series))
                    high = max(high, max(p for _, p in series))
                    curves.append((period, color, series))
        pad = max(100, (high-low)*.09)
        low, high = low-pad, high+pad

        def y(price):
            return top + (high-price)/(high-low)*(base-top)

        for i in range(1 + (lines := max(2, int((base-top)//53)))):
            price = high - (high-low)*i/lines
            self.create_line(0, y(price), right, y(price), fill=GRID)
            self.text(right+5, y(price), f'{price:,.0f}', size=8)
        spacing = max(1, int(90/step)+1)
        for i in range(len(bars)-1, -1, -spacing):
            x = xs[i]
            if x < 32:
                break
            self.create_line(x, top, x, bottom, fill=GRID)
            self.text(x, h-10, clock(bars[i].ts), anchor='center', size=8)
        peak = max(1, max(b.volume for b in bars))
        half = max(1, min(step*.34, 12))
        for x, bar in zip(xs, bars):
            up = bar.close >= bar.open
            color = MINT if up else RED
            if self.show_volume:
                self.create_rectangle(x-half, bottom, x+half, bottom-(bottom-base-5)*bar.volume/peak,
                                      fill='#167657' if up else '#a53a4d', outline='')
            if self.mode == 'Nến':
                self.create_line(x, y(bar.high), x, y(bar.low), fill=color)
                a, b = sorted((y(bar.open), y(bar.close)))
                self.create_rectangle(x-half, a, x+half, max(a+1.5, b), fill=color, outline='')
        if self.mode == 'Đường':
            points = [(x, y(b.close)) for x, b in zip(xs, bars)]
            if len(points) > 1:
                self.create_line(points, fill=GOLD, width=2)
            self.create_oval(xs[-1]-3, y(bars[-1].close)-3, xs[-1]+3, y(bars[-1].close)+3, fill=GOLD)
        for i, (period, color, series) in enumerate(curves):
            if len(series) >= 2:
                self.create_line([(x, y(p)) for x, p in series], fill=color, width=1.5)
            if not compact:
                self.text(12+i*150, 32, f'MA{period}  {series[-1][1]:,.0f}', color)
        last = bars[-1]
        level = y(last.close)
        color = MINT if last.close >= last.open else RED
        self.create_line(0, level, right, level, fill=color, dash=(3, 4))
        self.create_rectangle(right, level-10, w, level+10, outline='', fill=color)
        self.text(right+5, level, f'{last.close:,}', '#101318')
        if not compact and self.show_volume:
            self.text(right+5, base+15, 'VOL')
            self.text(right+5, base+32, f'{peak:,}', TEXT, size=8)
            if self.offset:
                self.text(right, 32, f'−{self.offset} nến  ·  Home: về cuối', GOLD, 'e', 8)
            elif w > 620:
                self.text(right, 32, 'Kéo để xem lịch sử', MUTED, 'e', 8)
        if self.offset:
            self.text(w-5, 11, f'−{self.offset}', GOLD, 'e', 8)
        if self.rsi_top is not None:
            self.oscillator = rsi([bar.close for bar in self.bars], self.rsi_period)[offset:end]
            self.draw_rsi(xs)
        self.cursor_info()

    def draw_rsi(self, xs):
        top = self.rsi_top
        def level(number):
            return top+14+(100-number)*(self.bottom-top-16)/100
        self.create_line(0,top,self.winfo_width(),top,fill=GRID)
        self.create_rectangle(0,level(70),self.right,level(30),fill='#161324',outline='')
        for threshold in (70, 50, 30):
            self.create_line(0,level(threshold),self.right,level(threshold),fill='#383044',dash=(3,4))
            self.text(self.right+6,level(threshold),str(threshold),MUTED,size=8)
        points = [(x,level(v)) for x,v in zip(xs,self.oscillator) if v is not None]
        if len(points)>1:
            self.create_line(points,fill=PURPLE,width=1.6)
        if points:
            x,y = points[-1]
            self.create_oval(x-2,y-2,x+2,y+2,fill=PURPLE,outline='')
        else:
            self.text(self.right/2,level(50),f'Cần ít nhất {self.rsi_period+1} nến',MUTED,'center')

    def hover(self, event):
        self.pointer = (event.x, event.y) if event else None
        if self.bars and hasattr(self, 'visible'):
            self.cursor_info()

    def cursor_info(self):
        self.delete('cursor')
        bar = self.visible[-1]
        selected = -1
        if self.pointer:
            x, y = self.pointer
            i = round((x-self.x0)/self.step)
            if 0 <= i < len(self.visible) and self.top <= y <= self.bottom:
                bar = self.visible[i]
                selected = i
                x = self.x0 + i*self.step
                self.create_line(x, self.top, x, self.bottom, fill=MUTED, dash=(4, 3), tags='cursor')
                self.create_line(0, y, self.right, y, fill=MUTED, dash=(4, 3), tags='cursor')
                x = max(36, x)
                self.create_rectangle(x-35, self.bottom, x+35, self.bottom+21, fill=GRID, outline='', tags='cursor')
                self.text(x, self.bottom+11, clock(bar.ts), TEXT, 'center', tag='cursor')
        if self.oscillator:
            point = self.oscillator[selected]
            label = '—' if point is None else f'{point:.2f}'
            self.text(9,self.rsi_top+10,f'RSI ({self.rsi_period})  {label}',PURPLE,tag='cursor')
        line = f'O {bar.open:,}   H {bar.high:,}   L {bar.low:,}   C {bar.close:,}   Vol {bar.volume:,}'
        if self.winfo_width() < 480:
            line = f'O{bar.open} H{bar.high} L{bar.low} C{bar.close} V{bar.volume}'
        self.text(8, 11, line, MINT if bar.close >= bar.open else RED, size=8, tag='cursor')
