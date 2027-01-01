"""Desktop chat workspace. Tk owns the database and presentation, workers only handle I/O."""
import queue
import sqlite3
import threading
import tkinter as tk
from tkinter import messagebox, scrolledtext, simpledialog

from candles import local_time
from chat_store import ChatStore
from desktop import BG, GOLD, MINT, MUTED, PANEL, RED, TEXT
from vilao import AnalysisError, Settings, chat, config_path, load_settings, market_prompt, save_settings

EDGE = '#303844'


class ChatDialog(tk.Toplevel):
    def __init__(self, board):
        store = ChatStore(board.watchlist.profile)
        super().__init__(board)
        self.board, self.store = board, store
        self.session = self.cancel_event = self.timer = None
        self.drafts = {}
        self.turn = None
        self.path = config_path()
        self.title('Market Pulse   /   Trợ lý thị trường')
        self.transient(board)
        self.configure(bg=BG)
        self.minsize(690, 470)
        width = min(1070, self.winfo_screenwidth()-60)
        height = min(740, self.winfo_screenheight()-110)
        self.geometry(f'{width}x{height}+{(self.winfo_screenwidth()-width)//2}+{(self.winfo_screenheight()-height)//2}')
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.bind('<Escape>', lambda _: self.close())
        self.bind('<Control-n>', lambda _: self.new())
        try:
            settings = load_settings(self.path)
        except (OSError, UnicodeError):
            settings = Settings()
        self.key = tk.StringVar(self, value=settings.key)
        self.model = tk.StringVar(self, value=settings.model)
        self.stream = tk.BooleanVar(self, value=settings.stream)
        self.allow_tools = tk.BooleanVar(self, value=True)
        self.build_sidebar()
        self.build_page()
        self.refresh_sessions()
        if self.ids:
            self.open_session(self.ids[0])
        else:
            self.new()
        if not settings.key or not settings.model:
            self.configure_api()
        self.input.focus_set()

    def button(self, parent, title, fn, side='left', accent=False):
        widget = self.board.button(parent, title, fn, side)
        widget.config(bg=GOLD if accent else parent['bg'], fg=BG if accent else TEXT, padx=10, pady=6)
        return widget

    def build_sidebar(self):
        sidebar = tk.Frame(self, bg=PANEL, width=220, padx=12, pady=15)
        sidebar.pack(side='left', fill='y')
        sidebar.pack_propagate(False)
        self.board.label(sidebar, '✦  PULSE AI', GOLD, 14, 'bold').pack(anchor='w')
        self.board.label(sidebar, 'LỊCH SỬ TRÒ CHUYỆN', MUTED, 9, 'bold').pack(anchor='w', pady=(20, 8))
        self.new_button = self.button(sidebar, '+  Trò chuyện mới', self.new, 'top', True)
        self.new_button.pack_configure(fill='x')
        actions = tk.Frame(sidebar, bg=PANEL)
        actions.pack(side='bottom', fill='x', pady=(8, 0))
        self.button(actions, 'Đổi tên', self.rename)
        self.button(actions, 'Xóa', self.delete, 'right').config(fg=RED)
        self.listbox = tk.Listbox(sidebar, bg=PANEL, fg=TEXT, bd=0, highlightthickness=0,
                                  font=('Segoe UI', 11), activestyle='none', exportselection=False,
                                  selectbackground=EDGE, selectforeground=GOLD, cursor='hand2')
        self.listbox.pack(fill='both', expand=True, pady=12)
        self.listbox.bind('<<ListboxSelect>>', self.choose)

    def build_page(self):
        page = tk.Frame(self, bg=BG, padx=14, pady=10)
        page.pack(side='left', fill='both', expand=True)
        bar = tk.Frame(page, bg=BG)
        bar.pack(fill='x')
        self.button(bar, 'Cấu hình AI', self.configure_api, 'right').config(fg=GOLD)
        tk.Checkbutton(bar, text='Stream', variable=self.stream, bg=BG, fg=TEXT, selectcolor=PANEL,
                       activeforeground=GOLD, activebackground=BG, font=('Segoe UI', 10)).pack(side='right')
        tk.Checkbutton(bar, text='Công cụ', variable=self.allow_tools, bg=BG, fg=TEXT, selectcolor=PANEL,
                       activeforeground=GOLD, activebackground=BG, font=('Segoe UI', 10)).pack(side='right')
        self.heading = self.board.label(bar, '', TEXT, 11, 'bold')
        self.heading.pack(side='left')
        self.options = tk.Frame(page, bg=PANEL, padx=10, pady=6)
        self.options.columnconfigure(1, weight=1)
        for index, (title, var) in enumerate([('API key', self.key), ('Model ID', self.model)]):
            self.board.label(self.options, title, MUTED, 9).grid(row=index, column=0, sticky='w')
            tk.Entry(self.options, textvariable=var, bg=BG, fg=TEXT, insertbackground=GOLD,
                     show='•' if index == 0 else '', relief='flat', font=('Consolas', 10)).grid(
                         row=index, column=1, padx=8, pady=3, ipady=4, sticky='ew')
        tk.Button(self.options, text='Lưu .env', command=self.save, bg=GOLD, fg=BG,
                  relief='flat').grid(row=0, column=2, rowspan=2)
        self.board.label(page, 'Vilao nhận ngữ cảnh và giá. Công cụ: tối đa 200 mã, 180 phiên/mã.', MUTED, 9).pack(
            side='bottom', anchor='w', pady=(5, 0))
        composer = tk.Frame(page, bg=PANEL, padx=8, pady=6)
        composer.pack(side='bottom', fill='x')
        self.send = self.button(composer, 'Gửi  ↵', self.start, 'right', True)
        self.input = tk.Text(composer, bg=PANEL, fg=TEXT, insertbackground=GOLD, wrap='word', bd=0,
                             font=('Segoe UI', 11), width=20, height=3, undo=False)
        self.input.pack(fill='x', expand=True, side='left', padx=(4, 8))
        self.input.bind('<Return>', self.enter)
        self.input.bind('<Shift-Return>', self.newline)
        self.status = self.board.label(page, 'Enter để gửi • Shift+Enter để xuống dòng', MUTED, 9)
        self.status.pack(side='bottom', anchor='w', pady=5)
        quick = tk.Frame(page, bg=BG)
        quick.pack(side='bottom', fill='x')
        self.button(quick, 'Phân tích mã', lambda: self.suggest('Phân tích xu hướng và thanh khoản mã đang xem.'))
        self.button(quick, 'Toàn bảng', lambda: self.suggest('Đánh giá độ rộng toàn bộ bảng và top 5 mã tăng, giảm mạnh.'))
        self.output = scrolledtext.ScrolledText(page, bg=BG, fg=TEXT, font=('Segoe UI', 11),
                                               wrap='word', bd=0, padx=10, pady=8, spacing2=4,
                                               width=30, height=5, state='disabled')
        self.output.pack(fill='both', expand=True, pady=6)
        for name, color in [('user', GOLD), ('ai', MINT), ('tool', MUTED), ('error', RED)]:
            self.output.tag_configure(name, foreground=color, font=('Segoe UI', 10, 'bold'),
                                      spacing1=8, spacing3=3)

    def configure_api(self):
        if self.options.winfo_manager():
            self.options.pack_forget()
        else:
            self.options.pack(fill='x', before=self.output.frame, pady=4)

    def settings(self):
        return Settings(self.key.get().strip(), self.model.get().strip(), self.stream.get())

    def save(self):
        try:
            save_settings(self.path, self.settings())
        except (OSError, UnicodeError):
            self.status.config(text='Không ghi được .env.', fg=RED)
        except ValueError as exc:
            self.status.config(text=str(exc), fg=RED)
        else:
            self.configure_api()
            self.status.config(text='Đã lưu cấu hình trên máy.', fg=MINT)

    def append(self, text, tag=None, reset=False):
        self.output.config(state='normal')
        if reset:
            self.output.delete('1.0', 'end')
        self.output.insert('end', text, tag or '')
        self.output.see('end')
        self.output.config(state='disabled')

    def refresh_sessions(self):
        self.ids = []
        self.listbox.delete(0, 'end')
        for row in self.store.sessions():
            self.ids.append(row['id'])
            title = row['title']
            self.listbox.insert('end', title[:22]+('…' if len(title) > 22 else ''))
        self.highlight()

    def highlight(self):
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
        self.heading.config(text='Trò chuyện mới')
        self.status.config(text='Enter để gửi • Shift+Enter để xuống dòng', fg=MUTED)
        self.input.delete('1.0', 'end')
        self.input.insert('1.0', self.drafts.pop(None, ''))
        self.append('✦  Bạn muốn tìm hiểu điều gì?\n', 'ai', True)
        self.append('Hỏi về một mã, so sánh cổ phiếu hoặc xem tình hình thị trường.\n')
        self.input.focus_set()

    def choose(self, event):
        selected = self.listbox.curselection()
        if self.cancel_event:
            self.highlight()
            self.status.config(text='Bấm Dừng trước khi chuyển phiên.', fg=GOLD)
        elif selected and self.ids[selected[0]] != self.session:
            self.open_session(self.ids[selected[0]])

    def open_session(self, session):
        self.drafts[self.session] = self.input.get('1.0', 'end-1c')
        self.session = session
        self.status.config(text='Enter để gửi • Shift+Enter để xuống dòng', fg=MUTED)
        self.highlight()
        self.input.delete('1.0', 'end')
        self.input.insert('1.0', self.drafts.pop(session, ''))
        self.heading.config(text=self.listbox.get(self.ids.index(session))[:20])
        self.append('', reset=True)
        for row in self.store.messages(session):
            self.append(f"Bạn    ·    {row['symbol']}    ·    {row['observed']}\n", 'user')
            self.append(row['question']+'\n')
            if row['tools']:
                self.append(row['tools']+'\n', 'tool')
            if row['answer'] is None:
                self.append('Phản hồi chưa hoàn tất.\n', 'error')
            else:
                self.append('Pulse AI\n', 'ai')
                self.append(row['answer']+'\n\n')

    def rename(self):
        if self.session and not self.cancel_event:
            name = simpledialog.askstring('Đổi tên', 'Tên cuộc trò chuyện:', parent=self)
            if name and name.strip():
                self.store.rename(self.session, name.strip()[:80])
                self.refresh_sessions()
                self.heading.config(text=name.strip()[:20])

    def delete(self):
        if self.session and not self.cancel_event and messagebox.askyesno(
                'Xóa cuộc trò chuyện', 'Xóa toàn bộ tin nhắn của phiên này trên máy?', parent=self):
            self.store.delete(self.session)
            self.drafts.pop(self.session, None)
            self.session = None
            self.refresh_sessions()
            self.new()

    def enter(self, event):
        if not self.cancel_event:
            self.start()
        return 'break'

    def newline(self, event):
        self.input.insert('insert', '\n')
        return 'break'

    def suggest(self, question):
        if not self.cancel_event:
            self.input.delete('1.0', 'end')
            self.input.insert('1.0', question)
            self.input.focus_set()

    def start(self):
        b = self.board
        question = self.input.get('1.0', 'end-1c').strip()
        if self.cancel_event:
            return
        if not question or len(question) > 4000:
            self.status.config(text='Nhập câu hỏi từ 1 đến 4.000 ký tự.', fg=RED)
            return
        if not b.feed or b.symbol not in b.rows or not b.feed.packet:
            self.status.config(text='Hãy kết nối và đợi bảng giá tải xong.', fg=RED)
            return
        settings = self.settings()
        try:
            settings.validate()
        except ValueError as exc:
            self.status.config(text=str(exc), fg=RED)
            if not self.options.winfo_manager():
                self.configure_api()
            return
        row = b.rows[b.symbol]
        observed = local_time(row['ts']).strftime('%d/%m/%Y %H:%M')
        snapshot = market_prompt(b.rows, b.symbol, b.history, b.feed.packet['stale'])
        try:
            if self.session is None:
                title = ' '.join(question.split())[:80]
                self.session = self.store.create(title)
                self.heading.config(text=title[:20])
                self.append('', reset=True)
            context = self.store.context(self.session)
            self.turn = self.store.begin(self.session, question, b.symbol, observed)
            self.refresh_sessions()
        except sqlite3.Error:
            self.status.config(text='Không ghi được cuộc trò chuyện. Hãy mở lại cửa sổ AI.', fg=RED)
            return
        self.append(f'Bạn    ·    {b.symbol}    ·    {observed}\n', 'user')
        self.append(question+'\n')
        self.input.delete('1.0', 'end')
        self.send.config(text='Dừng', command=self.stop, bg=RED)
        self.new_button.config(state='disabled')
        self.status.config(text='Đang phân tích…', fg=GOLD)
        self.cancel_event = threading.Event()
        self.events = queue.SimpleQueue()
        self.answer, self.tools = [], []
        messages = [dict(role='system', content=snapshot), *context, dict(role='user', content=question)]
        address = b.feed.address if self.allow_tools.get() else None
        threading.Thread(target=self.worker, args=(settings, messages, address, self.cancel_event,
                                                    self.events), daemon=True).start()
        self.timer = self.after(40, self.receive)

    @staticmethod
    def worker(settings, messages, address, cancel, events):
        try:
            for event in chat(settings, messages, address, cancel):
                if cancel.is_set():
                    return
                events.put(event)
            events.put(('ok', 'Đã lưu cuộc trò chuyện.'))
        except AnalysisError as exc:
            events.put(('error', str(exc)))
        except Exception:
            events.put(('error', 'Không nhận được phản hồi hợp lệ. Kiểm tra kết nối và model.'))

    def receive(self):
        self.timer = None
        for _ in range(100):
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == 'text':
                if not self.answer:
                    self.append('Pulse AI\n', 'ai')
                self.answer.append(value)
                self.append(value)
            elif kind == 'progress':
                self.status.config(text=value, fg=GOLD)
            elif kind == 'tool':
                self.status.config(text='AI đang tổng hợp dữ liệu…', fg=GOLD)
                self.tools.append(value)
                self.append('\n'+value+'\n', 'tool')
            else:
                if kind == 'ok' and ''.join(self.answer).strip():
                    try:
                        self.store.finish(self.turn, ''.join(self.answer), '\n'.join(self.tools))
                    except sqlite3.Error:
                        kind, value = 'error', 'Không lưu được câu trả lời.'
                elif kind == 'ok':
                    kind, value = 'error', 'Không có nội dung trả về.'
                self.stop(completed=True)
                if kind == 'error':
                    self.append('\n'+value+'\n', 'error')
                self.status.config(text=value, fg=MINT if kind == 'ok' else RED)
                return
        self.timer = self.after(40, self.receive)

    def stop(self, completed=False):
        if self.cancel_event:
            self.cancel_event.set()
            self.cancel_event = None
            self.append('\n\n' if completed else '\nĐã dừng • Phản hồi chưa hoàn tất.\n', 'tool')
        if self.timer:
            self.after_cancel(self.timer)
            self.timer = None
        self.send.config(text='Gửi  ↵', command=self.start, bg=GOLD)
        self.new_button.config(state='normal')
        self.status.config(text='Đã dừng nhận nội dung.', fg=GOLD)

    def close(self):
        self.stop()
        self.destroy()
