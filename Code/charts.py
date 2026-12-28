"""Bounded tick storage, time-based OHLCV aggregation and Tk chart."""
from collections import deque
from datetime import datetime
import tkinter as tk
from typing import NamedTuple

from desktop import GOLD, MINT, MUTED, PANEL, RED, TEXT

GRID, PURPLE = '#292e37', '#ba8cff'
MAX_TICKS = 2400


class Candle(NamedTuple):
    ts: int
    open: int
    high: int
    low: int
    close: int
    volume: int


def seed(packet):
    """Reconstruct closes backwards from the signed price steps in a snapshot."""
    result = {}
    for i, row in enumerate(packet['rows']):
        ticks = deque(maxlen=MAX_TICKS)
        close = row['price']
        for stamp, moves, lots in reversed(packet.get('trail', [])):
            change = (int(moves[i])-4)*100
            ticks.appendleft((stamp, close, change, int(lots[i])*100))
            close -= change
            if close <= 0:
                raise ValueError('Giá lịch sử không hợp lệ')
        if not ticks:
            ticks.append((packet['ts'], close, row['change'], row.get('volume', 0)))
        result[row['symbol']] = ticks
    return result


def aggregate(ticks, seconds):
    bars = []
    span = seconds * 1000
    for ts, close, change, volume in ticks:
        start = ts - ts % span if span else ts
        if span and bars and bars[-1].ts == start:
            b = bars[-1]
            bars[-1] = Candle(start, b.open, max(close, b.high), min(close, b.low),
                              close, b.volume + volume)
        else:
            opening = close - change
            bars.append(Candle(start, opening, max(opening, close), min(opening, close), close, volume))
    return bars


def clock(ts):
    return datetime.fromtimestamp(ts / 1000).strftime('%H:%M:%S')


class Chart(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, bg=PANEL, highlightthickness=0, width=1, height=1)
        self.bars = []
        self.pointer = None
        self.mode, self.ma, self.limit = 'Nến', True, 72
        self.bind('<Configure>', lambda _: self.draw())
        self.bind('<MouseWheel>', lambda e: self.zoom(-10 if e.delta > 0 else 10))
        self.bind('<Motion>', self.hover)
        self.bind('<Leave>', lambda _: self.hover(None))

    def zoom(self, amount):
        self.limit = min(200, max(12, self.limit + amount))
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
            self.text(w/2, h/2, 'Chưa có dữ liệu', anchor='center')
            return
        compact = h < 260 or w < 520
        self.right = right = w - (64 if compact else 82)
        self.top = top = 24 if compact else 48
        self.bottom = bottom = h - 21
        base = bottom - max(18, (bottom-top)*.22)
        count = min(self.limit, max(1, int(right//4)))
        self.visible = bars = self.bars[-count:]
        offset = len(self.bars) - len(bars)
        self.step = step = (right-12)/max(12, len(bars))
        self.x0 = right-6-(len(bars)-.5)*step
        xs = [self.x0 + i*step for i in range(len(bars))]
        low, high = min(b.low for b in bars), max(b.high for b in bars)
        curves = []
        if self.ma:
            for period, color in [(7, GOLD), (25, PURPLE)]:
                series = [(xs[i-offset], sum(b.close for b in self.bars[i-period+1:i+1])/period)
                          for i in range(max(offset, period-1), len(self.bars))]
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
        if not compact:
            self.text(right+5, base+15, 'VOL')
            self.text(right+5, base+32, f'{peak:,}', TEXT, size=8)
        self.cursor_info()

    def hover(self, event):
        self.pointer = (event.x, event.y) if event else None
        if self.bars and hasattr(self, 'visible'):
            self.cursor_info()

    def cursor_info(self):
        self.delete('cursor')
        bar = self.visible[-1]
        if self.pointer:
            x, y = self.pointer
            i = round((x-self.x0)/self.step)
            if 0 <= i < len(self.visible) and self.top <= y <= self.bottom:
                bar = self.visible[i]
                x = self.x0 + i*self.step
                self.create_line(x, self.top, x, self.bottom, fill=MUTED, dash=(4, 3), tags='cursor')
                self.create_line(0, y, self.right, y, fill=MUTED, dash=(4, 3), tags='cursor')
                x = max(36, x)
                self.create_rectangle(x-35, self.bottom, x+35, self.bottom+21, fill=GRID, outline='', tags='cursor')
                self.text(x, self.bottom+11, clock(bar.ts), TEXT, 'center', tag='cursor')
        line = f'O {bar.open:,}   H {bar.high:,}   L {bar.low:,}   C {bar.close:,}   Vol {bar.volume:,}'
        if self.winfo_width() < 480:
            line = f'O{bar.open} H{bar.high} L{bar.low} C{bar.close} V{bar.volume}'
        self.text(8, 11, line, MINT if bar.close >= bar.open else RED, size=8, tag='cursor')
