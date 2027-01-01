"""Desktop chat workspace. Tk owns the database and presentation, workers only handle I/O."""
import queue
import sqlite3
import threading
import tkinter as tk
from tkinter import scrolledtext, ttk
from tkinter import font as tkfont
import sys

from candles import local_time
import markdown_view
import memory
from market_tools import TOOLS
from chat_store import ChatStore
from session_menu import SessionMenu
from desktop import BG, GOLD, MINT, MUTED, PANEL, RED, TEXT
from vilao import AnalysisError, chat, config_path, load_settings, market_prompt

EDGE = '#303844'


class ChatDialog(tk.Toplevel):
    def __init__(self, board):
        store = ChatStore(board.watchlist.profile)
        super().__init__(board)
        self.board, self.store = board, store
        self.session = self.cancel_event = self.timer = None
        self.drafts = {}
        self.turn = None
        self.render_timer = None
        self.memory_events = queue.SimpleQueue()
        self.memory_timer = self.after(350, self.show_memory)
        self.path = config_path()
        self.title('Market Pulse   /   Trợ lý thị trường')
        self.configure(bg=BG)
        self.minsize(630, 420)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        width, height = min(1140, sw-48), min(780, sh-125)
        self.geometry(f'{width}x{height}+{max(0,(sw-width)//2)}+{max(0,(sh-height-80)//2)}')
        self.bind('<Map>', self.dark_caption, add='+')
        self.bind('<Control-f>', self.focus_search)
        self.bind('<Control-b>', self.toggle_sidebar)
        self.sidebar_hidden = False
        self.compact = False
        self.last_markdown = ''
        self.full_title = ''
        self.search = tk.StringVar(self)
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.bind('<Escape>', lambda _: self.close())
        self.bind('<Control-n>', lambda _: self.new())
        self.allow_tools = tk.BooleanVar(self, value=True)
        self.build_sidebar()
        self.build_page()
        self.bind('<Configure>', self.on_size, add='+')
        self.refresh_sessions()
        if self.ids:
            self.open_session(self.ids[0])
        else:
            self.new()
        self.input.focus_set()

    def button(self, parent, title, fn, side='left', accent=False):
        widget = self.board.button(parent, title, fn, side)
        widget.config(bg=GOLD if accent else parent['bg'], fg=BG if accent else TEXT, padx=10, pady=6)
        return widget

    def dark_caption(self, event):
        if event.widget is self and sys.platform == 'win32':
            import ctypes as ct
            from ctypes import wintypes as wt
            hwnd = ct.windll.user32.GetParent(self.winfo_id())
            for attr, value in [(20, 1), (35, 0x181310)]:
                color = wt.DWORD(value)
                ct.windll.dwmapi.DwmSetWindowAttribute(wt.HWND(hwnd), attr, ct.byref(color), ct.sizeof(color))

    def build_sidebar(self):
        sidebar = self.sidebar = tk.Frame(self, bg=PANEL, width=236, padx=13, pady=14)
        sidebar.pack(side='left', fill='y')
        sidebar.pack_propagate(False)
        self.board.label(sidebar, '✦  Pulse AI', GOLD, 16, 'bold').pack(anchor='w', pady=(0, 14))
        self.new_button = self.button(sidebar, '＋   Trò chuyện mới', self.new, 'top', True)
        self.new_button.pack_configure(fill='x')
        search = tk.Frame(sidebar, bg=BG, padx=8, pady=7)
        search.pack(fill='x', pady=(14, 18))
        self.board.label(search, 'Tìm', MUTED, 9).pack(side='left')
        self.search_box = tk.Entry(search, textvariable=self.search, bg=BG, fg=TEXT, relief='flat',
                                   insertbackground=GOLD, font=('Segoe UI', 10), width=10)
        self.search_box.pack(side='left', fill='x', expand=True, padx=5)
        tk.Button(search, text='×', command=lambda: self.search.set(''), bg=BG, fg=MUTED,
                  bd=0, activebackground=PANEL, activeforeground=TEXT, cursor='hand2').pack(side='right')
        self.search.trace_add('write', lambda *_: self.refresh_sessions())
        self.history_title = self.board.label(sidebar, 'CUỘC TRÒ CHUYỆN', MUTED, 9, 'bold')
        self.history_title.pack(anchor='w')
        self.listbox = tk.Listbox(sidebar, bg=PANEL, fg=TEXT, bd=0, highlightthickness=0,
                                  font=('Segoe UI', 11), activestyle='none', exportselection=False,
                                  selectbackground=EDGE, selectforeground=GOLD, cursor='hand2',
                                  selectborderwidth=4, relief='flat')
        self.listbox.pack(fill='both', expand=True, pady=10)
        self.listbox.bind('<<ListboxSelect>>', self.choose)
        self.session_menu = SessionMenu(self, sidebar)

    def on_size(self, event):
        if event.widget is not self:
            return
        compact = event.width < 920
        if compact != self.compact:
            self.compact = compact
            self.sidebar_hidden = compact
            self.layout_sidebar()
        self.fit_title()

    def layout_sidebar(self):
        if self.sidebar_hidden:
            self.sidebar.pack_forget()
        else:
            self.sidebar.pack(side='left', fill='y', before=self.page)
            self.sidebar.config(width=202 if self.compact else 236)
        self.toggle.config(text='☰' if self.sidebar_hidden else '☰  Lịch sử')

    def toggle_sidebar(self, event=None):
        self.sidebar_hidden = not self.sidebar_hidden
        self.layout_sidebar()
        return 'break'

    def focus_search(self, event=None):
        if self.sidebar_hidden:
            self.toggle_sidebar()
        self.search_box.focus_set()
        self.search_box.selection_range(0, 'end')
        return 'break'

    def set_title(self, value):
        self.full_title = value
        self.fit_title()

    def fit_title(self, event=None):
        pixels = max(65, self.bar.winfo_width()-self.toggle.winfo_reqwidth()-self.tool_toggle.winfo_reqwidth()-55)
        name = self.full_title
        if self.heading_font.measure(name) > pixels:
            while name and self.heading_font.measure(name+'…') > pixels:
                name = name[:-1]
            name += '…'
        if self.heading['text'] != name:
            self.heading.config(text=name)

    def build_page(self):
        page = self.page = tk.Frame(self, bg=BG, padx=17, pady=12)
        page.pack(side='left', fill='both', expand=True)
        bar = self.bar = tk.Frame(page, bg=BG)
        bar.pack(fill='x')
        self.toggle = self.button(bar, '☰  Lịch sử', self.toggle_sidebar)
        self.toggle.config(fg=MUTED, padx=5)
        self.tool_toggle = tk.Checkbutton(bar, text='Tra cứu dữ liệu', variable=self.allow_tools,
                                    bg=PANEL, fg=MINT, selectcolor=BG, activeforeground=GOLD,
                                    activebackground=PANEL, font=('Segoe UI', 9), padx=6, pady=4,
                                    cursor='hand2', command=self.tools_changed)
        self.tool_toggle.pack(side='right')
        self.heading_font = tkfont.Font(self, family='Segoe UI', size=12, weight='bold')
        self.heading = tk.Label(bar, font=self.heading_font, fg=TEXT, bg=BG, anchor='w')
        self.heading.pack(side='left', padx=(10, 0), fill='x', expand=True)
        bar.bind('<Configure>', self.fit_title)
        tk.Frame(page, height=1, bg=EDGE).pack(fill='x', pady=(8, 0))
        self.build_composer(page)
        self.build_transcript(page)

    def tools_changed(self):
        self.tool_toggle.config(fg=MINT if self.allow_tools.get() else MUTED)
        self.status.config(text='Tra cứu giá khi gửi câu hỏi' if self.allow_tools.get() else 'Đã tắt tra cứu bổ sung', fg=MUTED)

    def build_composer(self, page):
        line = tk.Frame(page, bg=BG)
        line.pack(side='bottom', fill='x', pady=(7, 0))
        self.meter = self.board.label(line, 'Ngữ cảnh  ·  300k token', MUTED, 9)
        self.meter.pack(side='right')
        self.status = self.board.label(line, 'Enter gửi  ·  Shift+Enter xuống dòng', MUTED, 9)
        self.status.pack(side='left', fill='x', expand=True)
        self.status.config(anchor='w', justify='left', wraplength=360)
        line.bind('<Configure>', lambda e: self.status.config(wraplength=max(160, e.width-255)))
        composer = self.composer = tk.Frame(page, bg=PANEL, padx=10, pady=9,
                                            highlightthickness=1, highlightbackground=EDGE)
        composer.pack(side='bottom', fill='x')
        self.send = self.button(composer, 'Gửi  ↑', self.start, 'right', True)
        self.send.config(padx=16, pady=8)
        scroll = ttk.Scrollbar(composer, orient='vertical')
        scroll.pack(side='right', fill='y', padx=(2, 10))
        self.input = tk.Text(composer, bg=PANEL, fg=TEXT, insertbackground=GOLD, wrap='word',
                             highlightthickness=0, bd=0, font=('Segoe UI', 11), width=20,
                             height=3, undo=True, maxundo=40, yscrollcommand=scroll.set)
        self.input.pack(fill='x', expand=True, side='left', padx=(4, 4))
        scroll.config(command=self.input.yview)
        self.input.bind('<Return>', self.enter)
        self.input.bind('<<Modified>>', self.resize_input)
        self.resize_job = None
        self.input.bind('<Shift-Return>', self.newline)
        self.input.bind('<FocusIn>', lambda _: composer.config(highlightbackground='#8c7835'))
        self.input.bind('<FocusOut>', lambda _: composer.config(highlightbackground=EDGE))
        quick = tk.Frame(page, bg=BG)
        quick.pack(side='bottom', fill='x', pady=(4, 8))
        self.copy_btn = self.button(quick, 'Sao chép', self.copy_answer, 'right')
        self.inspect_btn = self.button(quick, 'Câu hỏi', self.inspect_question, 'right')
        self.quick_buttons = []
        for title, command in [('Phân tích mã', self.analyze_symbol), ('Theo kỳ', self.ask_period),
                               ('Toàn bảng', lambda: self.suggest('Xếp hạng 5 mã tăng và giảm mạnh nhất toàn bảng.'))]:
            chip = self.button(quick, title, command)
            chip.config(fg=TEXT, bg=PANEL, padx=8, pady=4)
            self.quick_buttons.append(chip)
        for chip in (self.copy_btn, self.inspect_btn):
            chip.config(fg=MUTED, padx=6, pady=4, disabledforeground='#566071')
        quick.bind('<Configure>', self.arrange_quick)

    def arrange_quick(self, event):
        self.quick_buttons[0].config(text='Mã' if event.width < 510 else 'Phân tích mã')
        self.copy_btn.config(text='Chép' if event.width < 510 else 'Sao chép')
        self.inspect_btn.config(text='Hỏi' if event.width < 510 else 'Câu hỏi')

    def build_transcript(self, page):
        body = self.transcript = tk.Frame(page, bg=BG)
        body.pack(fill='both', expand=True, pady=6)
        self.output = tk.Text(body, bg=BG, fg=TEXT, font=('Segoe UI', 11), selectbackground='#354767',
                              selectforeground=TEXT, wrap='word', bd=0, highlightthickness=0,
                              padx=12, pady=10, spacing2=4, width=30, height=4, state='disabled')
        scroll = ttk.Scrollbar(body, command=self.output.yview)
        scroll.pack(side='right', fill='y')
        self.output.pack(side='left', fill='both', expand=True)
        self.jump = self.button(body, '↓  Mới nhất', lambda: self.output.see('end'))
        self.jump.pack_forget()
        self.jump.config(bg=EDGE, fg=GOLD)

        def scroll_changed(first, last):
            scroll.set(first, last)
            if float(last) < .96:
                self.jump.place(relx=.97, rely=.96, anchor='se')
                self.jump.lift()
            else:
                self.jump.place_forget()

        self.output.config(yscrollcommand=scroll_changed)
        self.output.bind('<Configure>', self.transcript_size)
        markdown_view.configure(self.output)
        for name, color in [('user', GOLD), ('ai', MINT), ('tool', MUTED), ('error', RED)]:
            self.output.tag_configure(name, foreground=color, font=('Segoe UI', 10, 'bold'),
                                      spacing1=8, spacing3=3)
        self.output.tag_configure('intro', font=('Segoe UI', 18, 'bold'), foreground=TEXT,
                                  spacing1=24, spacing3=9)
        self.output.tag_configure('hint', foreground=MUTED, spacing3=9)
        self.output.tag_configure('tool', font=('Segoe UI', 9), foreground=MUTED, spacing1=5)

    def copy_answer(self):
        if self.last_markdown:
            self.clipboard_clear()
            self.clipboard_append(self.last_markdown)
            self.status.config(text='Đã sao chép phản hồi Markdown.', fg=MINT)

    def analyze_symbol(self):
        symbol = self.board.symbol or 'đang xem'
        self.suggest(f'Phân tích xu hướng, thanh khoản và rủi ro mã {symbol} trong 30 phiên gần nhất.')

    def ask_period(self):
        code = self.board.symbol or 'FPT'
        self.suggest(f'So sánh giá và thanh khoản của {code} từ phiên 21 đến phiên 60 tính đến hôm nay.')

    def set_answer(self, source):
        self.last_markdown = source
        self.copy_btn.config(state='normal' if source else 'disabled')
        self.inspect_btn.config(state='normal' if self.session else 'disabled')

    def transcript_size(self, event):
        indent = max(28, int(event.width * .17))
        self.output.tag_configure('user', justify='right', lmargin1=indent, lmargin2=indent, rmargin=8)
        self.output.tag_configure('question', justify='right', lmargin1=indent, lmargin2=indent,
                                  rmargin=8, background='#273443', foreground=TEXT,
                                  spacing1=5, spacing2=4, spacing3=5)
        self.output.tag_configure('ai', justify='left', lmargin1=3, lmargin2=3)
        self.output.tag_configure('response', justify='left', rmargin=16)

    def resize_input(self, event):
        if self.input.edit_modified():
            self.input.edit_modified(False)
            if self.resize_job is not None:
                self.after_cancel(self.resize_job)
            self.resize_job = self.after(70, self.adjust_input)

    def adjust_input(self):
        self.resize_job = None
        height = min(8, max(3, self.winfo_height() // 95))
        lines = int(self.input.index('end-1c').split('.')[0])
        chars = int(self.input.count('1.0', 'end-1c', 'chars')[0] or 0) if self.input.compare('end-1c', '>', '1.0') else 0
        columns = max(24, self.input.winfo_width() // 9)
        self.input.configure(height=min(height, max(3, lines, chars // columns + 1)))

    def show_memory(self):
        while not self.memory_events.empty():
            session, note = self.memory_events.get_nowait()
            if self.session == session:
                self.meter.config(text=note.replace('Ngữ cảnh  ≈ ', '≈ ').replace(' / 300.000 token', ' / 300k token'))
        self.memory_timer = self.after(350, self.show_memory)

    def settings(self):
        return load_settings(self.path)

    def append(self, text, tag=None, reset=False):
        follow = reset or self.output.yview()[1] >= .98 or tag == 'question'
        self.output.config(state='normal')
        if reset:
            self.output.delete('1.0', 'end')
            for mark in ('tool_start', 'answer_start'):
                if mark in self.output.mark_names():
                    self.output.mark_unset(mark)
        if tag == 'question' and len(text) > 2200:
            # Keep long single-line pastes out of the Tk transcript layout engine.
            text = text[:1800] + f'\n[… {len(text)-2100:,} ký tự ẩn trong bản xem trước …]\n' + text[-300:]
        self.output.insert('end', text, tag or 'response')
        if follow:
            self.output.see('end')
        self.output.config(state='disabled')

    def markdown(self, source, replace=False, final=True):
        first, last = self.output.yview()
        self.output.config(state='normal')
        if replace:
            self.output.delete('answer_start', 'end-1c')
            if final:
                self.output.mark_unset('answer_start')
        try:
            markdown_view.render(self.output, source)
        finally:
            self.output.config(state='disabled')
        if last >= .98:
            self.output.see('end')
        elif replace:
            self.output.yview_moveto(first)

    def live_markdown(self):
        self.render_timer = None
        if self.cancel_event and self.answer and 'answer_start' in self.output.mark_names():
            self.markdown(''.join(self.answer), replace=True, final=False)

    def schedule_render(self):
        if self.render_timer is None:
            # Coalesce stream chunks, using a lower refresh rate for large answers.
            size = sum(map(len, self.answer))
            self.render_timer = self.after(min(1100, 115 + size // 60), self.live_markdown)

    def refresh_sessions(self):
        self.ids = []
        self.listbox.delete(0, 'end')
        query = self.search.get().strip().casefold()
        self.titles = {r['id']: r['title'] for r in self.store.sessions()}
        for session, title in self.titles.items():
            if query and query not in title.casefold():
                continue
            self.ids.append(session)
            self.listbox.insert('end', title[:23]+('…' if len(title) > 23 else ''))
        self.history_title.config(text=f'CUỘC TRÒ CHUYỆN   {len(self.ids)}')
        self.highlight()

    def highlight(self):
        self.session_menu.sync()
        self.listbox.selection_clear(0, 'end')
        if self.session in self.ids:
            index = self.ids.index(self.session)
            self.listbox.selection_set(index)
            self.listbox.see(index)

    def new(self):
        if self.cancel_event:
            return
        if self.session is not None:
            self.drafts[self.session] = self.input.get('1.0', 'end-1c')
        self.session = None
        self.highlight()
        self.meter.config(text='Ngữ cảnh  ·  300k token')
        self.set_title('Trò chuyện mới')
        self.set_answer('')
        self.status.config(text='Enter gửi  ·  Shift+Enter xuống dòng', fg=MUTED)
        self.input.delete('1.0', 'end')
        self.input.insert('1.0', self.drafts.pop(None, ''))
        self.input.edit_reset()
        if self.compact and not self.sidebar_hidden:
            self.toggle_sidebar()
        self.append('Bạn muốn phân tích gì hôm nay?\n', 'intro', True)
        self.append('Hỏi về cổ phiếu, so sánh nhiều mã hoặc tra cứu một giai đoạn cụ thể.\n', 'hint')
        self.append('Ví dụ\n', 'ai')
        self.append('So sánh FPT và VIC trong quý IV năm 2024.\n')
        self.append('Tìm 10 mã có khối lượng giao dịch cao nhất.\n')
        self.input.focus_set()

    def choose(self, event):
        selected = self.listbox.curselection()
        if self.cancel_event:
            self.highlight()
            self.status.config(text='Bấm Dừng trước khi chuyển phiên.', fg=GOLD)
        elif selected and self.ids[selected[0]] != self.session:
            self.open_session(self.ids[selected[0]])
            if self.compact and not self.sidebar_hidden:
                self.toggle_sidebar()

    def open_session(self, session):
        self.drafts[self.session] = self.input.get('1.0', 'end-1c')
        self.session = session
        self.meter.config(text='Ngữ cảnh  ·  300k token')
        self.status.config(text='Enter gửi  ·  Shift+Enter xuống dòng', fg=MUTED)
        self.highlight()
        self.input.delete('1.0', 'end')
        self.input.insert('1.0', self.drafts.pop(session, ''))
        self.input.edit_reset()
        self.set_title(self.titles[session])
        self.set_answer('')
        self.append('', reset=True)
        for row in self.store.messages(session):
            self.append(f"Bạn    ·    {row['symbol']}    ·    {row['observed']}\n", 'user')
            self.append(row['question']+'\n', 'question')
            if row['tools']:
                items = row['tools'].splitlines()
                self.append(self.tool_label(items)+'\n', 'tool')
            if row['answer'] is None:
                if row['partial']:
                    self.append('Pulse AI\n', 'ai')
                    self.markdown(row['partial'])
                self.append('Phản hồi chưa hoàn tất.\n', 'error')
            else:
                self.append('Pulse AI\n', 'ai')
                self.set_answer(row['answer'])
                self.markdown(row['answer'])
                self.append('\n')

        self.output.see('end')
        self.input.focus_set()

    @staticmethod
    def tool_label(items):
        if len(items) <= 2:
            return '  ·  '.join(items)
        return f'{len(items)} lượt tra cứu dữ liệu   ·   {items[-1]}'

    def inspect_question(self):
        if not self.session:
            return
        rows = self.store.messages(self.session)
        if not rows:
            return
        dialog = tk.Toplevel(self)
        dialog.title('Nội dung đầy đủ • Câu hỏi')
        dialog.transient(self)
        dialog.configure(bg=BG, padx=12, pady=12)
        options = tk.Frame(dialog, bg=BG)
        options.pack(fill='x', pady=(0, 8))
        pos = tk.IntVar(dialog, value=len(rows))
        text = scrolledtext.ScrolledText(dialog, bg=PANEL, fg=TEXT, font=('Segoe UI', 10),
                                        relief='flat', wrap='word', width=68, height=18)
        text.pack(fill='both', expand=True)

        def display(change):
            pos.set(max(1, min(len(rows), pos.get()+change)))
            counter.config(text=f'{pos.get()} / {len(rows)}')
            text.config(state='normal')
            text.delete('1.0', 'end')
            text.insert('1.0', rows[pos.get()-1]['question'])
            text.config(state='disabled')

        self.button(options, '← Trước', lambda: display(-1))
        counter = self.board.label(options, '', GOLD, 10)
        counter.pack(side='left')
        self.button(options, 'Tiếp →', lambda: display(1))
        self.button(options, 'Chép lại vào ô chat', lambda: self.suggest(rows[pos.get()-1]['question']), 'right')
        display(0)

    def enter(self, event):
        if not self.cancel_event:
            self.start()
        return 'break'

    def newline(self, event):
        self.input.insert('insert', '\n')
        self.input.see('insert')
        return 'break'

    def suggest(self, question):
        if not self.cancel_event:
            if self.input.get('1.0', 'end-1c').strip():
                self.input.insert('end-1c', '\n')
            self.input.insert('end-1c', question)
            self.input.see('end')
            self.input.focus_set()

    def start(self):
        b = self.board
        question = self.input.get('1.0', 'end-1c').strip()
        if self.cancel_event:
            return
        if not question:
            self.status.config(text='Nhập câu hỏi để bắt đầu.', fg=RED)
            return
        try:
            settings = self.settings()
            settings.validate()
        except (ValueError, OSError):
            self.status.config(text='Cần cấu hình VILAO_API_KEY và VILAO_MODEL trong .env. Nội dung bạn nhập vẫn được giữ.', fg=RED)
            return
        packet = b.feed.packet if b.feed else None
        online = bool(packet and b.symbol in b.rows)
        if online:
            symbol = b.symbol
            observed = local_time(b.rows[symbol]['ts']).strftime('%d/%m/%Y %H:%M')
            snapshot = market_prompt(b.rows, symbol, b.history, packet['stale'])
        else:
            symbol, observed = 'Chat', 'Chưa kết nối bảng giá'
            snapshot = ('Bạn là Pulse AI. Trả lời câu hỏi của người dùng bằng tiếng Việt. '
                        'Chưa có bảng giá trực tiếp; không tự tạo giá hoặc khối lượng.')
        snapshot += ' Có thể trình bày bằng Markdown, dùng bảng khi so sánh.'
        try:
            if self.session is None:
                title = ' '.join(question.split())[:80]
                self.session = self.store.create(title)
                self.search.set('')
                self.set_title(title)
                self.set_answer('')
                self.append('', reset=True)
            self.turn = self.store.begin(self.session, question, symbol, observed)
            self.refresh_sessions()
        except sqlite3.Error:
            self.status.config(text='Không ghi được cuộc trò chuyện. Hãy mở lại cửa sổ AI.', fg=RED)
            return
        self.append(f'Bạn    ·    {symbol}    ·    {observed}\n', 'user')
        self.append(question+'\n', 'question')
        self.input.delete('1.0', 'end')
        self.last_question = question
        self.input.focus_set()
        self.send.config(text='Dừng', command=self.stop, bg=RED)
        self.tool_toggle.config(state='disabled')
        self.set_answer('')
        for button in self.quick_buttons:
            button.config(state='disabled', disabledforeground=MUTED)
        self.new_button.config(state='disabled')
        self.status.config(text='Đang trả lời…', fg=GOLD)
        self.cancel_event = threading.Event()
        self.events = queue.SimpleQueue()
        self.answer, self.tools = [], []
        messages = [dict(role='system', content=snapshot), dict(role='user', content=question)]
        address = b.feed.address if online and self.allow_tools.get() else None
        args = (settings, messages, address, self.cancel_event, self.events, self.store,
                self.session, self.memory_events)
        threading.Thread(target=self.worker, args=args, daemon=True).start()
        self.timer = self.after(40, self.receive)

    @staticmethod
    def worker(settings, messages, address, cancel, events, store, session, memory_events):
        def notify(note):
            memory_events.put((session, note))

        try:
            messages, state = memory.recall(store, session, messages)
            schema = TOOLS if address else ()
            count = memory.size(messages, schema)
            if cancel.is_set():
                return
            if memory.size([messages[0], messages[-1]], schema) + memory.OUTPUT > memory.MAX_CONTEXT:
                raise AnalysisError('Câu hỏi quá dài. Hãy rút ngắn và gửi lại.')
            notify(f'Ngữ cảnh  ≈ {count:,} / 300.000 token')
            if count >= memory.THRESHOLD:
                memory.schedule(store, session, state, settings, notify)
            messages = memory.fit(messages, schema)
            for event in chat(settings, messages, address, cancel):
                if cancel.is_set():
                    return
                events.put(event)
            events.put(('ok', (count, settings)))
        except ImportError:
            events.put(('error', 'Cần cài thư viện trong Packaging/requirements.txt.'))
        except AnalysisError as exc:
            events.put(('error', str(exc)))
        except Exception:
            events.put(('error', 'Không nhận được phản hồi hợp lệ. Kiểm tra kết nối và model.'))

    def receive(self):
        self.timer = None
        changed = False
        for _ in range(500):
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == 'text':
                if not self.answer:
                    self.status.config(text='Pulse AI đang viết…', fg=MINT)
                    self.append('Pulse AI\n', 'ai')
                    self.output.mark_set('answer_start', 'end-1c')
                    self.output.mark_gravity('answer_start', 'left')
                self.answer.append(value)
                changed = True
            elif kind == 'progress':
                self.status.config(text=value, fg=GOLD)
            elif kind == 'tool':
                self.status.config(text='AI đang tổng hợp dữ liệu…', fg=GOLD)
                self.tools.append(value)
                if not self.answer:
                    if len(self.tools) == 1:
                        self.output.mark_set('tool_start', 'end-1c')
                        self.output.mark_gravity('tool_start', 'left')
                    self.output.config(state='normal')
                    self.output.delete('tool_start', 'end-1c')
                    self.append(self.tool_label(self.tools)+'\n', 'tool')
                else:
                    self.status.config(text=value, fg=MUTED)
            else:
                if kind == 'ok' and ''.join(self.answer).strip():
                    count, settings = value
                    value = 'Đã lưu cuộc trò chuyện.'
                    self.markdown(''.join(self.answer), replace=True)
                    try:
                        answer = ''.join(self.answer)
                        self.set_answer(answer)
                        self.store.finish(self.turn, answer, '\n'.join(self.tools))
                        if count >= memory.THRESHOLD - memory.OUTPUT - 32:
                            args = (self.store, self.session, settings, self.memory_events)
                            threading.Thread(target=self.check_threshold, args=args, daemon=True).start()
                    except sqlite3.Error:
                        kind, value = 'error', 'Không lưu được câu trả lời.'
                elif kind == 'ok':
                    kind, value = 'error', 'Không có nội dung trả về.'
                if kind == 'error' and self.answer:
                    self.keep_partial()
                self.stop(completed=True)
                if kind == 'error':
                    if not self.answer and not self.input.get('1.0','end-1c').strip():
                        self.input.insert('1.0', self.last_question)
                    self.append('\n'+value+'\n', 'error')
                self.status.config(text=value, fg=MINT if kind == 'ok' else RED)
                return
        if changed:
            self.schedule_render()
        self.timer = self.after(40, self.receive)

    @staticmethod
    def check_threshold(store, session, settings, target):
        try:
            current = [dict(role='system', content=''), dict(role='user', content='')]
            messages, state = memory.recall(store, session, current)
            if memory.size(messages) >= memory.THRESHOLD:
                memory.schedule(store, session, state, settings, lambda note: target.put((session, note)))
        except Exception:
            target.put((session, 'Chưa nén được ngữ cảnh • lịch sử gốc vẫn còn'))

    def keep_partial(self):
        text = ''.join(self.answer)
        if 'answer_start' in self.output.mark_names():
            self.markdown(text, replace=True)
        try:
            self.store.keep_partial(self.turn, text)
        except sqlite3.Error:
            self.append('\nKhông lưu được phần trả lời đang viết.\n', 'error')

    def stop(self, completed=False):
        if self.render_timer is not None:
            self.after_cancel(self.render_timer)
            self.render_timer = None
        if self.cancel_event:
            self.cancel_event.set()
            if not completed and self.answer:
                self.keep_partial()
            self.cancel_event = None
            self.append('\n\n' if completed else '\nĐã dừng • Phản hồi chưa hoàn tất.\n', 'tool')
        if self.timer:
            self.after_cancel(self.timer)
            self.timer = None
        self.send.config(text='Gửi  ↑', command=self.start, bg=GOLD)
        self.tool_toggle.config(state='normal')
        for button in self.quick_buttons:
            button.config(state='normal')
        self.new_button.config(state='normal')
        self.status.config(text='Đã dừng nhận nội dung.', fg=GOLD)

    def close(self):
        if self.resize_job is not None:
            self.after_cancel(self.resize_job)
        self.after_cancel(self.memory_timer)
        self.stop()
        self.destroy()
