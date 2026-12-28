import argparse
import csv
import tkinter as tk
from tkinter import filedialog
import socket
import threading
import time
from datetime import datetime
from tkinter import ttk

from desktop import BG, GOLD, MINT, MUTED, PANEL, RED, TEXT
from charts import Chart, GRID, aggregate, seed
from protocol import HELLO, HOST, LIMIT, PORT, TIMEOUT, decode


class Feed(threading.Thread):
    """Keep every validated tick, independently of the GUI's paint rate."""
    def __init__(self, host, port):
        super().__init__(daemon=True)
        self.address = host, port
        self.cancelled = threading.Event()
        self.sock = None
        self.lock = threading.Lock()
        self.tape = {}
        self.packet = None
        self.error = None
        self.total = 0

    def cancel(self):
        self.cancelled.set()
        if self.sock:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def run(self):
        try:
            with socket.create_connection(self.address, timeout=TIMEOUT) as sock:
                self.sock = sock
                if self.cancelled.is_set():
                    return
                sock.sendall(HELLO)
                with sock.makefile('rb') as source:
                    last = None
                    while not self.cancelled.is_set():
                        packet = decode(source.readline(LIMIT + 1), last)
                        fresh = seed(packet) if packet['type'] == 'snapshot' else None
                        with self.lock:
                            if fresh is not None:
                                self.tape = fresh
                            else:
                                if (packet['ts'] <= self.packet['ts'] or
                                        self.tape.keys() != {r['symbol'] for r in packet['rows']}):
                                    raise ValueError('Bản cập nhật không khớp bảng giá')
                                for r in packet['rows']:
                                    self.tape[r['symbol']].append((packet['ts'], r['price'], r['change'], r.get('volume', 0)))
                            self.packet = packet
                            self.total += 1
                            last = packet['seq']
        except (OSError, ValueError, EOFError, RecursionError, OverflowError) as exc:
            self.error = str(exc) or 'Kết nối thất bại'
        finally:
            self.sock = None


class Board(tk.Tk):
    def __init__(self, host=HOST, port=PORT, tile=None):
        super().__init__()
        self.title('Market Pulse   /   Thị trường' + (f'   •   {tile}' if tile else ''))
        self.configure(bg=BG)
        self.minsize(550, 310)
        w, h = self.winfo_screenwidth(), self.winfo_screenheight()
        if tile:
            w, h = w//2, (h-54)//2
            self.geometry(f'{w-18}x{h-42}+{tile%2*w}+{tile//2*h}')
        else:
            self.geometry(f'{min(1340,w-50)}x{min(790,h-110)}')
        self.symbol, self.seconds, self.favorites = '', 1, set()
        self.sort, self.desc = None, False
        self.only_stars = self.full_table = False
        self.rows, self.ticks = {}, []
        self.compact, self.dirty = None, True
        self.feed = self.source = None
        self.seq = None
        header = tk.Frame(self, bg=BG, padx=9, pady=4)
        header.pack(fill='x')
        self.logo = self.label(header, '▰  MARKET PULSE', GOLD, 12, 'bold')
        self.logo.pack(side='left', padx=(0, 10))
        self.view = self.button(header, 'Bảng giá', self.switch_view)
        self.button(header, 'CSV', self.export)
        self.toggle = self.button(header, 'Kết nối', self.connect, 'right')
        self.button(header, 'TCP', self.network, 'right')
        self.status = self.label(header, '', MINT, 9)
        self.status.pack(side='right', padx=5)
        self.net = tk.Frame(self, bg=GRID, padx=10, pady=5)
        self.host = self.field('Server', host, 20)
        self.port = self.field('Cổng', port, 7)
        self.footer = self.label(self, '', MUTED, 9)
        self.footer.pack(side='bottom', fill='x', padx=8, pady=2)
        self.footer.config(anchor='w')
        self.quote = tk.Frame(self, bg=PANEL, padx=10, pady=4)
        self.quote.pack(fill='x', pady=(0, 2))
        self.name = self.label(self.quote, '—  /  VND', TEXT, 13, 'bold')
        self.price = self.label(self.quote, '—', MINT, 16, 'bold')
        self.delta = self.label(self.quote, '', TEXT, 10, 'bold')
        for label in (self.name, self.price, self.delta):
            label.pack(side='left', padx=(0, 14))
        self.info = self.label(self.quote, '', MUTED, 9)
        self.info.pack(side='left')
        self.stamp = self.label(self.quote, '', MUTED, 9)
        self.stamp.pack(side='right')
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill='both', expand=True)
        self.book = tk.Frame(self.body, bg=PANEL, width=315)
        self.book.pack_propagate(False)
        self.book.pack(side='right', fill='y')
        self.plot = tk.Frame(self.body, bg=PANEL)
        self.plot.pack(side='left', fill='both', expand=True, padx=(0, 2))
        tools = tk.Frame(self.plot, bg=PANEL, padx=4, pady=3)
        tools.pack(fill='x')
        self.intervals = {}
        for label, seconds in [('Tick', 0), ('1s', 1), ('5s', 5), ('15s', 15), ('1m', 60)]:
            self.intervals[seconds] = self.button(tools, label, lambda n=seconds: self.interval(n))
        self.intervals[1].config(fg=GOLD, bg=GRID)
        self.chart = Chart(self.plot)
        self.chart.pack(fill='both', expand=True)
        self.ma = self.button(tools, 'MA', self.toggle_ma, 'right')
        self.ma.config(fg=GOLD)
        self.mode = self.button(tools, 'Nến', self.toggle_mode, 'right')
        self.mode.config(fg=GOLD)
        search = tk.Frame(self.book, bg=PANEL, padx=5, pady=4)
        search.pack(fill='x')
        self.star = self.button(search, '☆', self.filter_stars, 'right')
        self.label(search, 'Tìm', MUTED, 9).pack(side='left', padx=3)
        self.query = tk.StringVar()
        tk.Entry(search, textvariable=self.query, width=8, relief='flat', bg=GRID, fg=TEXT,
                 insertbackground=GOLD, font=('Consolas', 10)).pack(fill='x', expand=True, ipady=4)
        self.query.trace_add('write', lambda *_: self.refresh_table())
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure('Treeview', background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                        rowheight=28, borderwidth=0, font=('Consolas', 10))
        style.configure('Treeview.Heading', background=GRID, foreground=MUTED,
                        font=('Segoe UI', 9), relief='flat', padding=3)
        style.map('Treeview.Heading', background=[('active', BG)])
        style.map('Treeview', background=[('selected', '#383830')], foreground=[('selected', GOLD)])
        style.configure('Vertical.TScrollbar', background=GRID, troughcolor=PANEL, borderwidth=0, arrowsize=10)
        self.table = ttk.Treeview(self.book, show='headings', selectmode='browse',
                                  columns=('star', 'symbol', 'price', 'change', 'pct', 'volume', 'ts'))
        for col, title, width in zip(self.table['columns'], ('★', 'Mã', 'Giá ₫', '+/−', '%', 'KL', 'Cập nhật'),
                                     (24, 46, 68, 62, 64, 64, 116)):
            self.table.heading(col, text=title, command=lambda key=col: self.order(key))
            self.table.column(col, width=width, anchor='center', stretch=col != 'star')
        for tag, color in [('up', MINT), ('down', RED), ('flat', GOLD)]:
            self.table.tag_configure(tag, foreground=color)
        self.empty = self.label(self.book, 'Không có mã phù hợp', MUTED, 9)
        self.breadth = self.label(self.book, '', TEXT, 9)
        self.breadth.pack(side='bottom', fill='x', pady=4)
        bar = ttk.Scrollbar(self.book, command=self.table.yview)
        bar.pack(side='right', fill='y')
        self.table.configure(yscrollcommand=bar.set)
        self.table.pack(fill='both', expand=True)
        self.table.bind('<Button-1>', self.pick)
        self.table.bind('<Double-Button-1>', self.open_chart)
        self.bind('<Configure>', self.resize)
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.after(40, self.refresh)
        self.connect()

    def label(self, parent, text, color, size, weight='normal'):
        return tk.Label(parent, text=text, bg=parent['bg'], fg=color, font=('Segoe UI', size, weight))

    def button(self, parent, text, command, side='left'):
        b = tk.Button(parent, text=text, command=command, bg=parent['bg'], fg=TEXT,
                      font=('Segoe UI', 9, 'bold'), relief='flat', bd=0, cursor='hand2',
                      activebackground=GRID, activeforeground=GOLD, padx=6, pady=3)
        b.pack(side=side, padx=1)
        return b

    def field(self, name, value, width):
        self.label(self.net, name, MUTED, 9).pack(side='left', padx=5)
        field = tk.Entry(self.net, width=width, bg=PANEL, fg=TEXT, disabledbackground=PANEL,
                         disabledforeground=MUTED, relief='flat', insertbackground=GOLD)
        field.insert(0, value)
        field.pack(side='left', ipady=3)
        return field

    def network(self):
        if self.net.winfo_manager():
            self.net.pack_forget()
        else:
            self.net.pack(fill='x', before=self.quote)

    def state_text(self, text, color):
        self.status.config(text='●  '+text, fg=color)

    def error(self, message):
        self.state_text('Thất bại', RED)
        self.footer.config(text=str(message)[:100], fg=RED)
        if not self.net.winfo_manager():
            self.network()

    def resize(self, event):
        if event.widget is self and self.compact != (event.width < 920):
            self.compact = event.width < 920
            self.logo.config(text='▰  PULSE' if self.compact else '▰  MARKET PULSE')
            self.layout()

    def layout(self):
        if self.full_table:
            self.plot.pack_forget()
            self.book.pack_configure(fill='both', expand=True)
            self.table.config(displaycolumns='#all')
        else:
            self.book.pack_configure(fill='y', expand=False)
            self.book.config(width=210 if self.compact else 320)
            cols = ('star', 'symbol', 'price') if self.compact else ('star', 'symbol', 'price', 'pct')
            self.table.config(displaycolumns=cols)
            self.plot.pack(side='left', fill='both', expand=True, padx=(0, 2))
        self.view.config(text='Biểu đồ' if self.full_table else 'Bảng giá')
        self.dirty = True

    def switch_view(self):
        self.full_table = not self.full_table
        self.layout()

    def interval(self, seconds):
        self.intervals[self.seconds].config(bg=PANEL, fg=TEXT)
        self.seconds = seconds
        self.intervals[seconds].config(bg=GRID, fg=GOLD)
        self.replot()

    def toggle_ma(self):
        self.chart.ma = not self.chart.ma
        self.ma.config(fg=GOLD if self.chart.ma else MUTED)
        self.chart.draw()

    def toggle_mode(self):
        self.chart.mode = 'Đường' if self.chart.mode == 'Nến' else 'Nến'
        self.mode.config(text=self.chart.mode)
        self.chart.draw()

    def export(self):
        if not self.chart.bars:
            return
        bars = list(self.chart.bars)
        symbol, seconds = self.symbol, self.seconds
        path = filedialog.asksaveasfilename(parent=self, initialfile=f'{symbol}_{seconds}s.csv',
                                            defaultextension='.csv', filetypes=[('CSV', '*.csv')])
        if path:
            try:
                with open(path, 'w', encoding='utf-8-sig', newline='') as out:
                    writer = csv.writer(out)
                    writer.writerow(['symbol', 'interval_s', 'unix_ms', 'open', 'high', 'low', 'close', 'volume'])
                    writer.writerows((symbol, seconds, *bar) for bar in bars)
            except OSError as exc:
                from tkinter.messagebox import showerror
                showerror('Không thể ghi CSV', str(exc), parent=self)

    def pick(self, event):
        key = self.table.identify_row(event.y)
        if not key:
            return
        if self.table.identify_column(event.x) == '#1':
            self.favorites.symmetric_difference_update({key})
            self.refresh_table()
        else:
            self.symbol = key
            self.dirty = True
            self.paint()
        return 'break'

    def open_chart(self, event):
        if self.full_table and self.table.identify_row(event.y) and self.table.identify_column(event.x) != '#1':
            self.switch_view()

    def filter_stars(self):
        self.only_stars = not self.only_stars
        self.star.config(text='★' if self.only_stars else '☆', fg=GOLD if self.only_stars else TEXT)
        self.refresh_table()

    def order(self, key):
        self.desc = not self.desc if self.sort == key else key != 'symbol'
        self.sort = key
        self.refresh_table()

    def connect(self):
        try:
            host, port = self.host.get().strip(), int(self.port.get())
            if not host or not 1 <= port <= 65535:
                raise ValueError('Nhập địa chỉ Server và cổng 1–65535')
        except ValueError as exc:
            return self.error(exc)
        self.net.pack_forget()
        self.rows, self.ticks, self.chart.bars = {}, [], []
        self.seq = None
        self.chart.draw()
        self.refresh_table()
        for label in (self.name, self.price, self.delta, self.info, self.stamp):
            label.config(text='')
        self.state_text('Đang kết nối', GOLD)
        self.footer.config(text='Đang chờ snapshot…', fg=MUTED)
        self.toggle.config(text='Ngắt', command=self.disconnect, bg=GRID, fg=RED)
        for entry in (self.host, self.port):
            entry.config(state='disabled')
        self.rate, self.received, self.last_check = 0, 0, time.monotonic()
        self.feed = self.source = Feed(host, port)
        self.feed.start()

    def disconnect(self):
        if self.feed:
            self.feed.cancel()
            self.feed = None
        self.state_text('Đã ngắt', GOLD)
        self.footer.config(text='Đã dừng cập nhật. Bấm Kết nối để nhận bảng mới.', fg=GOLD)
        self.toggle.config(text='Kết nối', command=self.connect, bg=GOLD, fg=BG)
        for entry in (self.host, self.port):
            entry.config(state='normal')

    def close(self):
        self.disconnect()
        self.destroy()

    def refresh(self):
        if self.feed and self.feed.error:
            reason = self.feed.error
            self.disconnect()
            self.error(reason)
        self.paint()
        self.after(80, self.refresh)

    def refresh_table(self):
        query = self.query.get().strip().upper()
        keys = [k for k in self.rows if query in k and (not self.only_stars or k in self.favorites)]
        if self.sort:
            def sort_key(key):
                if self.sort == 'star':
                    return key in self.favorites
                return self.rows[key].get(self.sort, 0)
            keys.sort(key=sort_key, reverse=self.desc)
        old = self.table.get_children()
        if tuple(keys) != old:
            removed = set(old) - set(keys)
            if removed:
                self.table.delete(*removed)
            for i, key in enumerate(keys):
                if self.table.exists(key):
                    self.table.move(key, '', i)
                else:
                    self.table.insert('', i, iid=key)
        if not keys and self.rows:
            self.empty.place(relx=.5, rely=.55, anchor='center')
        else:
            self.empty.place_forget()
        for key in keys:
            row = self.rows[key]
            delta = row['change']
            tag = 'up' if delta > 0 else 'down' if delta < 0 else 'flat'
            values = ('★' if key in self.favorites else '☆', key, f"{row['price']:,}",
                      f'{delta:+,}', f"{row['pct']:+.2f}%", f"{row.get('volume',0):,}", self.time_label)
            self.table.item(key, values=values, tags=(tag,))
        if self.symbol in keys:
            self.table.selection_set(self.symbol)
        up = sum(r['change'] > 0 for r in self.rows.values())
        down = sum(r['change'] < 0 for r in self.rows.values())
        self.breadth.config(text=f'▲ {up}     ━ {len(self.rows)-up-down}     ▼ {down}')

    def replot(self):
        self.chart.bars = aggregate(self.ticks, self.seconds)
        if not self.full_table:
            self.chart.draw()

    def paint(self):
        if not self.source:
            return
        with self.source.lock:
            packet = self.source.packet
            if packet is None or (packet['seq'] == self.seq and not self.dirty):
                return
            if self.symbol not in self.source.tape:
                self.symbol = packet['rows'][0]['symbol']
            self.ticks = list(self.source.tape[self.symbol])
        self.dirty = False
        self.seq = packet['seq']
        self.time_label = datetime.fromtimestamp(packet['ts']/1000).strftime('%H:%M:%S.%f')[:-3]
        self.rows = {r['symbol']: dict(r, pct=100*r['change']/(r['price']-r['change'])) for r in packet['rows']}
        self.refresh_table()
        self.replot()
        r = self.rows[self.symbol]
        color = MINT if r['change'] > 0 else RED if r['change'] < 0 else GOLD
        self.name.config(text=self.symbol+' / VND')
        self.price.config(text=f"{r['price']:,}", fg=color)
        self.delta.config(text=f"{r['change']:+,}   ({r['pct']:+.2f}%)", fg=color)
        self.stamp.config(text=self.time_label)
        bars = self.chart.bars
        self.info.config(text='' if self.compact else
                         f"  Cao  {max(b.high for b in bars):,}     Thấp  {min(b.low for b in bars):,}     KL  {sum(b.volume for b in bars):,}")
        if not self.feed:
            return
        now = time.monotonic()
        if now - self.last_check >= 1:
            self.rate = (self.feed.total - self.received) / (now - self.last_check)
            self.received, self.last_check = self.feed.total, now
        self.state_text('Đã kết nối', MINT)
        self.footer.config(text=f"{len(self.rows)} mã    •    {packet['type']} #{packet['seq']}    •    "
                           f"{self.rate:.1f} tin/s    •    Dữ liệu giả lập", fg=MUTED)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description='Market Pulse • desktop client')
    p.add_argument('--host', default=HOST)
    p.add_argument('--port', type=int, default=PORT)
    p.add_argument('--tile', type=int, choices=(1, 2, 3))
    Board(**vars(p.parse_args())).mainloop()
