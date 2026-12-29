"""Desktop menu and keyboard commands for the market workspace."""
import tkinter as tk
from tkinter import messagebox
import webbrowser

from desktop import GOLD, TEXT, MUTED, PANEL

REPO = 'https://github.com/ThienNguyen0210/UDM_07'


class Navigation(tk.Frame):
    def __init__(self, board):
        super().__init__(board, bg='#1c1d20', padx=8, pady=4)
        self.board = board
        self.menus = {}
        self.fullscreen = False
        tk.Label(self, text='M', bg='#101318', fg=GOLD, font=('Segoe UI', 11, 'bold'),
                 width=3, pady=2).pack(side='left', padx=(0, 8))
        self.menu('File', [
            ('Xuất dữ liệu CSV…', board.export, 'Ctrl+S', '<Control-s>'),
            ('Cấu hình TCP', board.network, 'Ctrl+K', '<Control-k>'),
            None, ('Thoát', board.close, 'Ctrl+Q', '<Control-q>')])
        self.menu('Edit', [
            ('Tìm mã chứng khoán', self.search, 'Ctrl+F', '<Control-f>'),
            ('Xóa bộ lọc', self.clear, 'Ctrl+L', '<Control-l>'),
            None, ('Sao chép mã', lambda: self.copy('symbol')),
            ('Sao chép giá (VND)', lambda: self.copy('price'))])
        self.menu('Selection', [
            ('Mã tiếp theo', lambda: self.move(1), 'Alt+↓', '<Alt-Down>'),
            ('Mã trước', lambda: self.move(-1), 'Alt+↑', '<Alt-Up>'),
            None, ('Thêm / bỏ yêu thích', self.star, 'Ctrl+D', '<Control-d>'),
            ('Lọc mục yêu thích', board.filter_stars)])
        self.menu('View', [
            ('Bảng giá / Biểu đồ', board.switch_view, 'Ctrl+B', '<Control-b>'),
            ('Nến / Đường giá', board.toggle_mode), ('Đường MA7 và MA25', board.toggle_ma),
            None, ('Nến ngày', lambda: self.interval('1D')),
            ('Nến tuần', lambda: self.interval('1W')), ('Nến tháng', lambda: self.interval('1M')),
            ('Về phiên mới nhất', board.chart.latest)])
        self.menu('Window', [
            ('Toàn màn hình', self.toggle_fullscreen, 'F11', '<F11>'),
            ('Phóng to / Khôi phục', self.maximize), ('Thu nhỏ', board.iconify)])
        self.menu('Help', [
            ('Hướng dẫn sử dụng', lambda: webbrowser.open(REPO + '#readme')),
            ('Giới thiệu Market Pulse', self.about, 'F1', '<F1>')])
        board.bind('<Escape>', self.escape)
        self.tag = tk.Label(self, text='UDM_07   /   MARKET PULSE', bg=self['bg'], fg=MUTED,
                            font=('Segoe UI', 9, 'bold'))
        self.tag.pack(side='right', padx=10)
        self.bind('<Configure>', self.resize)

    def resize(self, event):
        self.tag.config(text='UDM_07   /   MARKET PULSE' if event.width > 850 else '')

    def menu(self, name, actions):
        button = tk.Menubutton(self, text=name, fg=TEXT, bg=self['bg'], bd=0,
                               activebackground='#363940', activeforeground='white',
                               font=('Segoe UI', 10), padx=9, pady=3, relief='flat', cursor='hand2')
        button.pack(side='left')
        menu = tk.Menu(button, tearoff=False, bg=PANEL, fg=TEXT, bd=1,
                       activebackground='#363940', activeforeground=GOLD, font=('Segoe UI', 10))
        button.configure(menu=menu)
        self.menus[name] = menu
        for action in actions:
            if action is None:
                menu.add_separator()
                continue
            title, callback, *shortcut = action
            menu.add_command(label=title, command=callback, accelerator=shortcut[0] if shortcut else '')
            if shortcut:
                self.board.bind(shortcut[1], lambda event, fn=callback: self.invoke(fn))

    @staticmethod
    def invoke(fn):
        fn()
        return 'break'

    def move(self, step):
        b = self.board
        keys = b.table.get_children()
        if keys:
            i = keys.index(b.symbol) if b.symbol in keys else (-1 if step > 0 else 0)
            b.select_symbol(keys[(i + step) % len(keys)])
            b.table.see(b.symbol)

    def search(self):
        self.board.search_box.focus_set()
        self.board.search_box.selection_range(0, 'end')

    def clear(self):
        self.board.query.set('')
        if self.board.only_stars:
            self.board.filter_stars()

    def star(self):
        if self.board.symbol in self.board.rows:
            self.board.toggle_star(self.board.symbol)

    def copy(self, key):
        b = self.board
        if b.symbol in b.rows:
            b.clipboard_clear()
            b.clipboard_append(str(b.rows[b.symbol][key]))

    def interval(self, period):
        if self.board.full_table:
            self.board.switch_view()
        self.board.interval(period)

    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        self.board.attributes('-fullscreen', self.fullscreen)

    def escape(self, event):
        if self.fullscreen:
            self.toggle_fullscreen()

    def maximize(self):
        if self.fullscreen:
            self.toggle_fullscreen()
        self.board.state('normal' if self.board.state() == 'zoomed' else 'zoomed')

    def about(self):
        messagebox.showinfo('Market Pulse', 'Market Pulse  •  UDM_07\n\nBảng giá cổ phiếu Việt Nam'
                            '\nNguồn: VNDIRECT  •  Giờ Việt Nam (UTC+7)\nDữ liệu có thể trễ.',
                            parent=self.board)
