import argparse
import queue
import socket
import threading
import time
from datetime import datetime
from tkinter import ttk

from desktop import BG, GOLD, MINT, MUTED, PANEL, RED, TEXT, Window
from protocol import HELLO, HOST, LIMIT, PORT, TIMEOUT, decode


class Feed(threading.Thread):
    """Network thread. A bounded mailbox keeps only the latest complete board."""
    def __init__(self, host, port):
        super().__init__(daemon=True)
        self.address = host, port
        self.cancelled = threading.Event()
        self.sock = None
        self.mail = queue.Queue(maxsize=1)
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
                        last = packet['seq']
                        self.total += 1
                        try:
                            self.mail.get_nowait()
                        except queue.Empty:
                            pass
                        self.mail.put_nowait(packet)
        except (OSError, ValueError, EOFError, RecursionError, OverflowError) as exc:
            self.error = str(exc) or 'Kết nối thất bại'
        finally:
            self.sock = None


class Board(Window):
    def __init__(self, host=HOST, port=PORT, tile=None):
        super().__init__('Bảng giá' + (f'  •  {tile}' if tile else ''), tile)
        self.host = self.field('Server', host, 19)
        self.port = self.field('Cổng', port, 6)
        self.toggle = self.button('Kết nối', self.connect)
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure('Treeview', background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                        rowheight=27, borderwidth=0, font=('Consolas', 10))
        style.configure('Treeview.Heading', background='#203653', foreground=TEXT,
                        font=('Segoe UI', 9, 'bold'), relief='flat', padding=4)
        style.map('Treeview.Heading', background=[('active', '#294367')])
        style.map('Treeview', background=[('selected', '#30527c')])
        self.table = ttk.Treeview(self, show='headings', columns=('sym', 'price', 'delta', 'pct', 'ts'))
        for col, title, width in zip(self.table['columns'],
                                     ('Mã', 'Giá (₫)', 'Thay đổi', '%', 'Cập nhật'),
                                     (60, 98, 90, 80, 124)):
            self.table.heading(col, text=title)
            self.table.column(col, width=width, anchor='center')
        for tag, color in [('up', MINT), ('down', RED), ('flat', GOLD)]:
            self.table.tag_configure(tag, foreground=color)
        bar = ttk.Scrollbar(self, command=self.table.yview)
        bar.pack(side='right', fill='y')
        self.table.configure(yscrollcommand=bar.set)
        self.table.pack(fill='both', expand=True)
        self.feed = None
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.after(40, self.refresh)
        self.connect()

    def connect(self):
        try:
            host, port = self.host.get().strip(), int(self.port.get())
            if not host or not 1 <= port <= 65535:
                raise ValueError('Nhập địa chỉ Server và cổng 1–65535')
        except ValueError as exc:
            return self.error(exc)
        self.table.delete(*self.table.get_children())
        self.state_text('Đang kết nối', GOLD)
        self.footer.config(text='Đang chờ snapshot…', fg=MUTED)
        self.toggle.config(text='Ngắt', command=self.disconnect, bg=RED)
        for entry in (self.host, self.port):
            entry.config(state='disabled')
        self.rate, self.received, self.last_check = 0, 0, time.monotonic()
        self.feed = Feed(host, port)
        self.feed.start()

    def disconnect(self):
        if self.feed:
            self.feed.cancel()
            self.feed = None
        self.state_text('Đã ngắt', GOLD)
        self.footer.config(text='Đã dừng cập nhật. Bấm Kết nối để nhận bảng mới.', fg=GOLD)
        self.toggle.config(text='Kết nối', command=self.connect, bg=MINT)
        for entry in (self.host, self.port):
            entry.config(state='normal')

    def close(self):
        self.disconnect()
        self.destroy()

    def refresh(self):
        if self.feed:
            if self.feed.error:
                reason = self.feed.error
                self.disconnect()
                self.error(reason)
            else:
                try:
                    self.render(self.feed.mail.get_nowait())
                except queue.Empty:
                    pass
        self.after(40, self.refresh)

    def render(self, packet):
        rows = packet['rows']
        stamp = datetime.fromtimestamp(packet['ts'] / 1000).strftime('%H:%M:%S.%f')[:-3]
        if list(self.table.get_children()) != [r['symbol'] for r in rows]:
            self.table.delete(*self.table.get_children())
            for row in rows:
                self.table.insert('', 'end', iid=row['symbol'])
        for row in rows:
            symbol, price, delta = row['symbol'], row['price'], row['change']
            tag = 'up' if delta > 0 else 'down' if delta < 0 else 'flat'
            values = (symbol, f'{price:,}', f'{delta:+,}', f'{100*delta/(price-delta):+.2f}%', stamp)
            self.table.item(symbol, values=values, tags=(tag,))
        now = time.monotonic()
        if now - self.last_check >= 1:
            self.rate = (self.feed.total - self.received) / (now - self.last_check)
            self.received, self.last_check = self.feed.total, now
        self.state_text('Đã kết nối', MINT)
        self.footer.config(text=f"{len(rows)} mã    •    {packet['type']} #{packet['seq']}    •    "
                           f"{self.rate:.1f} tin/s    •    Dữ liệu giả lập", fg=MUTED)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description='Market Pulse • desktop client')
    p.add_argument('--host', default=HOST)
    p.add_argument('--port', type=int, default=PORT)
    p.add_argument('--tile', type=int, choices=(1, 2, 3))
    Board(**vars(p.parse_args())).mainloop()
