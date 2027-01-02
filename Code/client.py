import argparse
import csv
import sqlite3
import tkinter as tk
from tkinter import filedialog
import time
from tkinter import ttk

from desktop import BG, GOLD, MINT, MUTED, PANEL, RED, TEXT
from candles import aggregate, local_time
from charts import Chart, GRID
from feed import Feed
from watchlist import Watchlist
from navigation import Navigation
from loading import LoadingCard
from terminal_view import Terminal
from chat_ui import ChatDialog
from protocol import HOST, PORT


class Board(tk.Tk):
    def __init__(self, host=HOST, port=PORT, tile=None, *, autoconnect=True):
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
        self.symbol, self.period = '', '1D'
        self.watchlist = Watchlist(tile or 0)
        try:
            self.favorites = self.watchlist.load()
            self.saved = True
        except (OSError, sqlite3.Error):
            self.favorites = set()
            self.saved = False
        self.last_data = None
        self.history_error = False
        self.sort, self.desc = None, False
        self.only_stars = self.full_table = False
        self.rows, self.history = {}, []
        self.compact, self.dirty = None, True
        self.feed = self.source = None
        self.seq = None
        header = tk.Frame(self, bg=BG, padx=9, pady=4)
        header.pack(fill='x')
        self.logo = self.label(header, '◈  MARKET PULSE', GOLD, 12, 'bold')
        self.logo.pack(side='left', padx=(0, 10))
        self.view = self.button(header, 'Bảng giá', self.switch_view)
        self.button(header, 'CSV', self.export)
        self.analysis = None
        self.button(header, '✦ Chat AI', self.open_analysis).config(fg=GOLD, bg=PANEL, padx=10)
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
        self.quote = tk.Frame(self, bg=PANEL, padx=12, pady=7)
        self.quote.pack(fill='x', pady=(0, 2))
        self.name = self.label(self.quote, '—  /  VND', TEXT, 13, 'bold')
        self.price = self.label(self.quote, '—', MINT, 16, 'bold')
        self.delta = self.label(self.quote, '', TEXT, 10, 'bold')
        for label in (self.name, self.price, self.delta):
            label.pack(side='left', padx=(0, 14))
        self.metrics = tk.Frame(self.quote, bg=PANEL)
        self.metrics.pack(side='left', fill='x', expand=True)
        self.metric_cells = []
        for title in ('Tham chiếu', 'Mở cửa', 'Cao nhất', 'Thấp nhất', 'Khối lượng'):
            group = tk.Frame(self.metrics, bg=PANEL)
            group.pack(side='left', expand=True, fill='x')
            tk.Label(group,text=title,bg=PANEL,fg=MUTED,font=('Segoe UI',8)).pack(anchor='w')
            metric = self.label(group,'—',TEXT,10,'bold')
            metric.pack(anchor='w')
            self.metric_cells.append(metric)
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
        for period in ('1D', '1W', '1M'):
            self.intervals[period] = self.button(tools, period, lambda p=period: self.interval(p))
        self.intervals[self.period].config(fg=GOLD, bg=GRID)
        self.chart = Chart(self.plot)
        self.chart.pack(fill='both', expand=True)
        self.indicator_button = self.button(tools, '▥  Chỉ báo ▾', self.indicators, 'left')
        self.indicator_button.config(fg=GOLD)
        self.ma = self.button(tools, 'MA', self.toggle_ma, 'right')
        self.ma.config(fg=GOLD)
        self.mode = self.button(tools, 'Nến', self.toggle_mode, 'right')
        self.mode.config(fg=GOLD)
        search = tk.Frame(self.book, bg=PANEL, padx=6, pady=6)
        search.pack(fill='x')
        self.star = self.button(search, '☆', self.filter_stars, 'right')
        self.label(search, 'Tìm mã', MUTED, 9).pack(side='left', padx=3)
        self.query = tk.StringVar()
        self.search_box = tk.Entry(search, textvariable=self.query, width=8, relief='flat', bg=GRID,
                                   fg=TEXT, insertbackground=GOLD, font=('Consolas', 10))
        self.search_box.pack(fill='x', expand=True, ipady=4)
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
                                     (24, 46, 68, 62, 64, 94, 144)):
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
        self.terminal = Terminal(self, self.quote)
        self.loading = LoadingCard(self)
        self.nav = Navigation(self)
        self.nav.pack(fill='x', before=header)
        self.bind('<Configure>', self.resize, add='+')
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.refresh_timer = self.after(40, self.refresh)
        if autoconnect:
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
        self.loading.finish()
        self.state_text('Thất bại', RED)
        self.footer.config(text=str(message)[:100], fg=RED)
        if not self.net.winfo_manager():
            self.network()

    def resize(self, event):
        if event.widget is not self:
            return
        compact = event.width < 940
        if self.compact != compact:
            self.compact = compact
            self.logo.config(text='◈' if compact else '◈  MARKET PULSE')
            if compact:
                self.metrics.pack_forget()
            else:
                self.metrics.pack(side='left', fill='x', expand=True, before=self.stamp)
            self.layout()
        else:
            self.terminal.layout()
        if event.height < 440:
            self.terminal.strip.pack_forget()
            self.quote.config(pady=2)
        elif not self.terminal.strip.winfo_manager():
            self.terminal.strip.pack(fill='x', before=self.quote, pady=(0,1))
            self.quote.config(pady=7)

    def layout(self):
        self.terminal.panel.pack_forget()
        self.terminal.mode = None
        self.book.pack_forget()
        self.plot.pack_forget()
        if self.full_table:
            self.book.pack(side='right', fill='both', expand=True)
            self.table.config(displaycolumns='#all')
        else:
            self.book.config(width=202 if self.compact else 286)
            self.book.pack(side='right', fill='y')
            cols = ('star', 'symbol', 'price') if self.compact else ('star', 'symbol', 'price', 'pct')
            self.table.config(displaycolumns=cols)
            self.plot.pack(side='left', fill='both', expand=True, padx=(0, 2))
        self.terminal.layout()
        self.view.config(text='Biểu đồ' if self.full_table else 'Bảng giá')
        self.dirty = True

    def switch_view(self):
        self.full_table = not self.full_table
        self.layout()

    def interval(self, period):
        self.intervals[self.period].config(bg=PANEL, fg=TEXT)
        self.period = period
        self.chart.offset = 0
        self.intervals[period].config(bg=GRID, fg=GOLD)
        self.replot()

    def indicators(self):
        menu = tk.Menu(self, tearoff=False, bg=PANEL, fg=TEXT, activebackground=GRID, activeforeground=GOLD)
        variables = []
        for attr, label in [('ma','Trung bình MA7 / MA25'),('show_volume','Khối lượng'),('show_rsi','RSI')]:
            flag = tk.BooleanVar(self, value=getattr(self.chart,attr))
            variables.append(flag)
            menu.add_checkbutton(label=label, variable=flag,
                                 command=lambda a=attr,v=flag:self.change_indicator(a,v.get()))
        menu.add_separator()
        period = tk.IntVar(self, value=self.chart.rsi_period)
        for n in (7,14,21):
            menu.add_radiobutton(label=f'RSI · {n} kỳ', variable=period, value=n,
                                 command=lambda n=n:self.change_indicator('rsi_period',n))
        b = self.indicator_button
        try:
            menu.tk_popup(b.winfo_rootx(), b.winfo_rooty()+b.winfo_height())
        finally:
            menu.grab_release()
            menu.destroy()

    def change_indicator(self, attr, value):
        setattr(self.chart, attr, value)
        if attr == 'rsi_period':
            self.chart.show_rsi = True
        self.ma.config(fg=GOLD if self.chart.ma else MUTED)
        self.chart.draw()

    def toggle_ma(self):
        self.chart.ma = not self.chart.ma
        self.ma.config(fg=GOLD if self.chart.ma else MUTED)
        self.chart.draw()

    def toggle_mode(self):
        self.chart.mode = 'Đường' if self.chart.mode == 'Nến' else 'Nến'
        self.mode.config(text=self.chart.mode)
        self.chart.draw()

    def open_analysis(self):
        if self.analysis is not None and self.analysis.winfo_exists():
            self.analysis.deiconify()
            self.analysis.lift()
        else:
            try:
                self.analysis = ChatDialog(self)
            except (OSError, sqlite3.Error):
                from tkinter.messagebox import showerror
                showerror('Pulse AI', 'Không mở được cơ sở dữ liệu cuộc trò chuyện.', parent=self)

    def export(self):
        if not self.chart.bars:
            return
        bars = list(self.chart.bars)
        symbol, period = self.symbol, self.period
        path = filedialog.asksaveasfilename(parent=self, initialfile=f'{symbol}_{period}.csv',
                                            defaultextension='.csv', filetypes=[('CSV', '*.csv')])
        if path:
            try:
                with open(path, 'w', encoding='utf-8-sig', newline='') as out:
                    writer = csv.writer(out)
                    writer.writerow(['symbol', 'interval', 'unix_ms', 'open', 'high', 'low', 'close', 'volume'])
                    writer.writerows((symbol, period, *bar) for bar in bars)
            except OSError as exc:
                from tkinter.messagebox import showerror
                showerror('Không thể ghi CSV', str(exc), parent=self)

    def pick(self, event):
        key = self.table.identify_row(event.y)
        if not key:
            return
        if self.table.identify_column(event.x) == '#1':
            self.toggle_star(key)
        else:
            self.select_symbol(key)
        return 'break'

    def select_symbol(self, key):
        self.symbol = key
        self.dirty = True
        self.paint()

    def toggle_star(self, key):
        self.favorites.symmetric_difference_update({key})
        if self.saved:
            try:
                self.watchlist.set_star(key, key in self.favorites)
            except (OSError, sqlite3.Error):
                self.saved = False
        self.refresh_table()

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
        self.rows, self.history, self.chart.bars = {}, [], []
        self.seq = self.last_data = None
        self.history_error = False
        self.chart.draw()
        self.refresh_table()
        self.terminal.render()
        for label in (self.name, self.price, self.delta, self.stamp, *self.metric_cells):
            label.config(text='')
        self.loading.wait('Đang kết nối và nhận bảng giá ban đầu')
        self.state_text('Đang kết nối', GOLD)
        self.footer.config(text='Đang chờ snapshot…', fg=MUTED)
        self.toggle.config(text='Ngắt', command=self.disconnect, bg=GRID, fg=RED)
        for entry in (self.host, self.port):
            entry.config(state='disabled')
        self.rate, self.received, self.last_check = 0, 0, time.monotonic()
        self.feed = self.source = Feed(host, port)
        self.feed.start()

    def disconnect(self):
        self.loading.finish()
        if self.feed:
            self.feed.cancel()
            self.feed = None
        self.state_text('Đã ngắt', GOLD)
        self.footer.config(text='Đã dừng cập nhật. Bấm Kết nối để nhận bảng mới.', fg=GOLD)
        self.toggle.config(text='Kết nối', command=self.connect, bg=GOLD, fg=BG)
        for entry in (self.host, self.port):
            entry.config(state='normal')

    def close(self):
        if self.analysis is not None and self.analysis.winfo_exists():
            self.analysis.close()
        self.after_cancel(self.refresh_timer)
        self.disconnect()
        self.destroy()

    def refresh(self):
        if self.feed and self.feed.error:
            reason = self.feed.error
            self.disconnect()
            self.error(reason)
        self.paint()
        self.refresh_timer = self.after(80, self.refresh)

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
                      f'{delta:+,}', f"{row['pct']:+.2f}%", f"{row.get('volume',0):,}", local_time(row['ts']).strftime('%d/%m/%y %H:%M:%S'))
            self.table.item(key, values=values, tags=(tag,))
        if self.symbol in keys:
            self.table.selection_set(self.symbol)
        up = sum(r['change'] > 0 for r in self.rows.values())
        down = sum(r['change'] < 0 for r in self.rows.values())
        stars = f'★ {len(self.favorites)}' if self.saved else '★ Chỉ phiên này'
        self.terminal.update_tickers()
        self.breadth.config(text=f'▲ {up}   ━ {len(self.rows)-up-down}   ▼ {down}    {stars}')

    def replot(self):
        if self.symbol not in self.rows:
            return
        if getattr(self, 'chart_symbol', None) != self.symbol:
            self.chart.offset = 0
            self.chart_symbol = self.symbol
        self.chart.bars = aggregate(self.history, self.rows[self.symbol], self.period)
        if not self.full_table:
            self.chart.draw()

    def paint(self):
        if not self.source:
            return
        with self.source.lock:
            packet = self.source.packet
        if not packet:
            return
        if self.symbol not in (r['symbol'] for r in packet['rows']):
            self.symbol = packet['rows'][0]['symbol']
        history, failed = self.source.history_for(self.symbol)
        if self.feed and not self.full_table and not history and not failed:
            self.loading.wait(f'Đang tải lịch sử giao dịch của {self.symbol}')
        else:
            self.loading.finish()
        key = (packet['fetched'], self.symbol, len(packet['rows']), len(history), failed)
        if self.dirty or key != self.last_data:
            self.last_data, self.dirty = key, False
            self.history, self.history_error = history, failed
            self.render_board(packet['rows'])
        if self.feed and self.seq != packet['seq']:
            self.seq = packet['seq']
            self.show_rate(packet)

    def render_board(self, rows):
        self.rows = {r['symbol']: dict(r, pct=100*r['change']/(r['price']-r['change'])) for r in rows}
        self.refresh_table()
        self.replot()
        r = self.rows[self.symbol]
        color = MINT if r['change'] > 0 else RED if r['change'] < 0 else GOLD
        self.name.config(text=self.symbol+' / VND')
        self.price.config(text=f"{r['price']:,}", fg=color)
        self.delta.config(text=f"{r['change']:+,}   ({r['pct']:+.2f}%)", fg=color)
        self.stamp.config(text=local_time(r['ts']).strftime('%d/%m/%Y %H:%M:%S'))
        values = (r['price']-r['change'], r['open'], r['high'], r['low'], r['volume'])
        for label, amount, shade in zip(self.metric_cells, values, (GOLD, TEXT, MINT, RED, TEXT)):
            label.config(text=f'{amount:,}', fg=shade)
        self.terminal.render()

    def show_rate(self, packet):
        now = time.monotonic()
        if now - self.last_check >= 1:
            self.rate = (self.feed.total - self.received) / (now - self.last_check)
            self.received, self.last_check = self.feed.total, now
        stale = packet['stale']
        self.state_text('Dùng giá cũ' if stale else 'Đã kết nối', GOLD if stale else MINT)
        note = 'VNDIRECT • có thể trễ'
        if stale:
            note = 'Lỗi nguồn • giá cũ'
        elif self.history_error:
            note = 'Lỗi lịch sử • chỉ phiên cuối'
        elif not self.history:
            note = 'Đang tải lịch sử…'
        self.footer.config(text=f"{len(self.rows)} mã  •  {packet['type']} #{packet['seq']}  •  "
                           f"{self.rate:.1f} tin/s  •  {note}", fg=GOLD if stale else MUTED)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description='Market Pulse • desktop client')
    p.add_argument('--host', default=HOST)
    p.add_argument('--port', type=int, default=PORT)
    p.add_argument('--tile', type=int, choices=(1, 2, 3))
    Board(**vars(p.parse_args())).mainloop()
