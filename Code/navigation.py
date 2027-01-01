"""Desktop menu and keyboard commands for the market workspace."""
import tkinter as tk
from tkinter import messagebox
import webbrowser

from desktop import BG, GOLD, TEXT, MUTED, PANEL
from window_frame import begin_move, integrate

REPO = 'https://github.com/ThienNguyen0210/UDM_07'


class Navigation(tk.Frame):
    def __init__(self, board):
        super().__init__(board, bg=BG, height=36)
        self.board = board
        self.menus = {}
        self.fullscreen = False
        self.buttons = []
        self.window_buttons = []
        self.compact = None
        self.mark = tk.Label(self, text='M', bg=PANEL, fg=GOLD, font=('Segoe UI', 11, 'bold'),
                             width=2, pady=1)
        self.mark.pack(side='left', padx=(8, 6), pady=4)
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
            ('Trò chuyện với Pulse AI', board.open_analysis, 'Ctrl+I', '<Control-i>'),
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
        self.controls = tk.Frame(self, bg=BG)
        self.controls.pack(side='right', fill='y')
        self.tag = tk.Label(self, bg=BG, fg=MUTED, font=('Segoe UI', 9), anchor='center')
        self.tag.pack(side='left', expand=True, fill='both')
        for area in (self, self.mark, self.tag):
            area.bind('<ButtonPress-1>', self.move_window)
            area.bind('<Double-Button-1>', lambda _: self.maximize())
        board.bind('<Map>', self.on_map, add='+')
        board.bind('<Configure>', self.on_state, add='+')
        self.bind('<Configure>', self.resize)

    def on_map(self, event):
        if event.widget is not self.board or self.fullscreen:
            return
        if integrate(self.board) and not self.window_buttons:
            for glyph, action in [('\ue921', self.board.iconify), ('\ue922', self.maximize),
                                  ('\ue8bb', self.board.close)]:
                button = tk.Button(self.controls, text=glyph, command=action, font=('Segoe MDL2 Assets', 10),
                                   bg=BG, fg=TEXT, activebackground='#c42b3b' if glyph == '\ue8bb' else PANEL,
                                   activeforeground=TEXT, relief='flat', bd=0, highlightthickness=0,
                                   width=3 if self.compact else 5)
                button.pack(side='left', fill='y', ipadx=4)
                self.window_buttons.append(button)
        self.on_state(event)

    def on_state(self, event):
        if event.widget is self.board and self.window_buttons:
            zoomed = self.board.state() == 'zoomed' or self.fullscreen
            glyph = '\ue923' if zoomed else '\ue922'
            if self.window_buttons[1]['text'] != glyph:
                self.window_buttons[1].configure(text=glyph)

    def move_window(self, event):
        if not self.fullscreen:
            begin_move(self.board, event)

    def resize(self, event):
        compact = event.width < 850
        if self.compact != compact:
            self.compact = compact
            for button in self.buttons:
                button.config(padx=4 if compact else 10, font=('Segoe UI', 9 if compact else 10))
            for button in self.window_buttons:
                button.config(width=3 if compact else 5)
        title = self.board.title() if event.width >= 930 else ''
        if self.tag['text'] != title:
            self.tag.config(text=title)

    def menu(self, name, actions):
        button = tk.Menubutton(self, text=name, fg=TEXT, bg=self['bg'], bd=0,
                               activebackground=PANEL, activeforeground=GOLD,
                               font=('Segoe UI', 10), padx=9, pady=3, relief='flat', cursor='hand2')
        button.pack(side='left', fill='y')
        self.buttons.append(button)
        menu = tk.Menu(button, tearoff=False, bg=PANEL, fg=TEXT, bd=1,
                       activebackground=BG, activeforeground=GOLD, font=('Segoe UI', 10))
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
