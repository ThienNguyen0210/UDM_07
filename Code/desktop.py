import asyncio
import logging
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path

BG, PANEL, TEXT, MUTED = '#101318', '#191d24', '#eaecef', '#929dad'
MINT, RED, GOLD = '#14c784', '#ff5268', '#fcd535'


class Window(tk.Tk):
    def __init__(self, title, tile=None):
        super().__init__()
        self.title('Market Pulse   /   ' + title)
        self.configure(bg=BG, padx=15, pady=12)
        self.minsize(550, 310)
        if tile is not None:
            w, h = self.winfo_screenwidth() // 2, (self.winfo_screenheight() - 54) // 2
            self.geometry(f'{w-18}x{h-42}+{tile%2*w}+{tile//2*h}')
        else:
            self.geometry('820x540')
        bar = self.line()
        self.label(bar, '▰  MARKET PULSE', GOLD, 13, 'bold').pack(side='left')
        self.label(bar, '    /    ' + title, MUTED).pack(side='left')
        self.status = self.label(bar, '●  Chưa kết nối', GOLD, 10, 'bold')
        self.status.pack(side='right')
        self.controls = self.line(9)
        self.footer = self.label(self, '', MUTED, 10)
        self.footer.pack(side='bottom', fill='x', pady=(6, 0))
        self.footer.configure(anchor='w')

    def line(self, pad=0):
        bar = tk.Frame(self, bg=BG)
        bar.pack(fill='x', pady=pad)
        return bar

    def label(self, parent, text, color=TEXT, size=10, weight='normal'):
        return tk.Label(parent, text=text, font=('Segoe UI', size, weight), bg=BG, fg=color)

    def field(self, name, value, width):
        self.label(self.controls, name, MUTED, 9).pack(side='left')
        entry = tk.Entry(self.controls, width=width, bg=PANEL, fg=TEXT, relief='flat',
                         insertbackground=TEXT, disabledbackground=PANEL, disabledforeground=MUTED,
                         font=('Consolas', 10))
        entry.insert(0, value)
        entry.pack(side='left', padx=(4, 9), ipady=5)
        return entry

    def button(self, name, action, color=MINT):
        b = tk.Button(self.controls, text=name, command=action, bg=color, fg=BG,
                      relief='flat', cursor='hand2', font=('Segoe UI', 9, 'bold'), padx=9)
        b.pack(side='right', padx=(5, 0))
        return b

    def state_text(self, text, color):
        self.status.config(text='●  ' + text, fg=color)

    def error(self, reason):
        self.state_text('Thất bại', RED)
        self.footer.config(text=str(reason)[:100], fg=RED)


class Control(Window):
    def __init__(self, args, market_type, validate):
        super().__init__('Máy chủ', 0 if args.demo else None)
        self.market_type, self.validate = market_type, validate
        self.host = self.field('IP', args.host, 13)
        self.port = self.field('Cổng', args.port, 5)
        self.count = self.field('Mã', args.count, 4)
        self.hz = self.field('Hz', args.hz, 3)
        self.toggle = self.button('Bật', self.start)
        self.apply = self.button('Áp dụng', self.configure_market, GOLD)
        self.apply.config(state='disabled')
        self.rates = self.label(self, 'TCP  /  Chưa có mẫu đo', GOLD, 10, 'bold')
        self.rates.pack(fill='x', anchor='w', pady=(0, 8))
        self.rates.config(anchor='w')
        self.console = tk.Text(self, bg=PANEL, fg=TEXT, relief='flat', font=('Consolas', 10),
                               state='disabled', padx=10, pady=8, wrap='word')
        self.console.pack(fill='both', expand=True)
        self.events = queue.SimpleQueue()
        self.market = None
        self.demo, self.closing = args.demo, False
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.after(40, self.refresh)
        self.start()

    def settings(self):
        count, hz = int(self.count.get()), int(self.hz.get())
        self.validate(count, hz)
        return count, hz

    def start(self):
        try:
            self.address, self.number = self.host.get().strip(), int(self.port.get())
            if not self.address or not 1 <= self.number <= 65535:
                raise ValueError('Nhập IP và cổng 1–65535')
            self.market = self.market_type(*self.settings(), self.events.put)
        except ValueError as exc:
            return self.error(exc)
        for w in (self.toggle, self.host, self.port):
            w.config(state='disabled')
        self.state_text('Đang tải VNDIRECT…', GOLD)
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        try:
            asyncio.run(self.market.run(self.address, self.number))
        except Exception as exc:
            logging.exception('ERROR')
            self.events.put(exc)
        finally:
            self.events.put(None)

    def configure_market(self):
        try:
            self.market.loop.call_soon_threadsafe(self.market.configure, *self.settings())
        except (ValueError, RuntimeError) as exc:
            self.footer.config(text=str(exc), fg=RED)

    def stop(self):
        self.state_text('Đang dừng', GOLD)
        self.toggle.config(state='disabled')
        self.apply.config(state='disabled')
        if hasattr(self.market, 'loop') and self.market.loop.is_running():
            self.market.loop.call_soon_threadsafe(self.market.stop.set)

    def close(self):
        if self.market is None:
            self.destroy()
        else:
            self.closing = True
            self.stop()

    def refresh(self):
        for _ in range(100):
            if self.events.empty():
                break
            event = self.events.get()
            if event is None:
                self.market = None
                self.rates.config(text='TCP  /  Đã dừng đo')
                if self.closing:
                    return self.destroy()
                self.toggle.config(text='Bật', command=self.start, state='normal', bg=MINT)
                self.apply.config(state='disabled')
                for field in (self.host, self.port):
                    field.config(state='normal')
                continue
            if isinstance(event, Exception):
                self.error(event)
                continue
            if event.startswith('RATE '):
                self.rates.config(text='TCP  /  ' + event[5:])
                continue
            self.console.config(state='normal')
            self.console.insert('end', time.strftime('%H:%M:%S  ') + event + '\n')
            if int(self.console.index('end-1c').split('.')[0]) > 300:
                self.console.delete('1.0', '2.0')
            self.console.see('end')
            self.console.config(state='disabled')
            if event.startswith('LISTEN'):
                self.rates.config(text='TCP  /  Đang đo…')
                if self.closing:
                    self.stop()
                    continue
                self.toggle.config(text='Dừng', command=self.stop, state='normal', bg=RED)
                self.apply.config(state='normal')
                self.state_text('Đang phát', MINT)
                if self.demo:
                    self.demo = False
                    for n in range(1, 4):
                        client = '--client' if getattr(sys, 'frozen', False) else str(Path(__file__).with_name('client.py'))
                        subprocess.Popen([sys.executable, client,
                                          '--host', '127.0.0.1' if self.address == '0.0.0.0' else self.address,
                                          '--port', str(self.number), '--tile', str(n)])
            if event.startswith(('LISTEN', 'CONFIG')):
                self.footer.config(text=f'{self.market.count} mã   •   {self.market.hz} lần/giây   •   TCP {self.address}:{self.number}', fg=MINT)
            if 'clients=' in event:
                self.state_text(event.split('clients=')[-1] + ' client', MINT)
            if event == 'STOP':
                self.state_text('Đã dừng', GOLD)
                self.footer.config(text='Có thể đổi IP và cổng rồi bật lại.', fg=MUTED)
        self.after(40, self.refresh)
