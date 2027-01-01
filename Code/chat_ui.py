"""Desktop chat workspace. Tk owns the database and presentation, workers only handle I/O."""
import queue
import sqlite3
import threading
import tkinter as tk
from tkinter import messagebox, scrolledtext, simpledialog

from candles import local_time
import markdown_view
import memory
from market_tools import TOOLS
from chat_store import ChatStore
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
        self.memory_events = queue.SimpleQueue()
        self.memory_timer = self.after(350, self.show_memory)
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
        self.allow_tools = tk.BooleanVar(self, value=True)
        self.build_sidebar()
        self.build_page()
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
        tk.Checkbutton(bar, text='Công cụ', variable=self.allow_tools, bg=BG, fg=TEXT, selectcolor=PANEL,
                       activeforeground=GOLD, activebackground=BG, font=('Segoe UI', 10)).pack(side='right')
        self.heading = self.board.label(bar, '', TEXT, 11, 'bold')
        self.heading.pack(side='left')
        composer = tk.Frame(page, bg=PANEL, padx=8, pady=6)
        composer.pack(side='bottom', fill='x')
        self.send = self.button(composer, 'Gửi  ↵', self.start, 'right', True)
        self.input = tk.Text(composer, bg=PANEL, fg=TEXT, insertbackground=GOLD, wrap='word', bd=0,
                             font=('Segoe UI', 11), width=20, height=3, undo=False)
        self.input.pack(fill='x', expand=True, side='left', padx=(4, 8))
        self.input.bind('<Return>', self.enter)
        self.input.bind('<Shift-Return>', self.newline)
        self.meter = self.board.label(page, 'Ngữ cảnh tối đa 300.000 token', MUTED, 9)
        self.meter.pack(side='bottom', anchor='w')
        self.status = self.board.label(page, 'Enter để gửi • Shift+Enter để xuống dòng', MUTED, 9)
        self.status.pack(side='bottom', anchor='w', pady=5)
        self.status.config(wraplength=430, justify='left')
        quick = tk.Frame(page, bg=BG)
        quick.pack(side='bottom', fill='x')
        self.button(quick, 'Phân tích mã', lambda: self.suggest('Phân tích xu hướng và thanh khoản mã đang xem.'))
        self.button(quick, 'Toàn bảng', lambda: self.suggest('Đánh giá độ rộng toàn bộ bảng và top 5 mã tăng, giảm mạnh.'))
        self.output = scrolledtext.ScrolledText(page, bg=BG, fg=TEXT, font=('Segoe UI', 11),
                                               wrap='word', bd=0, padx=10, pady=8, spacing2=4,
                                               width=30, height=5, state='disabled')
        self.output.pack(fill='both', expand=True, pady=6)
        markdown_view.configure(self.output)
        for name, color in [('user', GOLD), ('ai', MINT), ('tool', MUTED), ('error', RED)]:
            self.output.tag_configure(name, foreground=color, font=('Segoe UI', 10, 'bold'),
                                      spacing1=8, spacing3=3)

    def show_memory(self):
        while not self.memory_events.empty():
            session, note = self.memory_events.get_nowait()
            if self.session == session:
                self.meter.config(text=note)
        self.memory_timer = self.after(350, self.show_memory)

    def settings(self):
        return load_settings(self.path)

    def append(self, text, tag=None, reset=False):
        self.output.config(state='normal')
        if reset:
            self.output.delete('1.0', 'end')
        self.output.insert('end', text, tag or '')
        self.output.see('end')
        self.output.config(state='disabled')

    def markdown(self, source, replace=False):
        self.output.config(state='normal')
        if replace:
            self.output.delete('answer_start', 'end-1c')
            self.output.mark_unset('answer_start')
        markdown_view.render(self.output, source)
        self.output.config(state='disabled')
        self.output.see('end')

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
        self.meter.config(text='Ngữ cảnh tối đa 300.000 token')
        self.heading.config(text='Trò chuyện mới')
        self.status.config(text='Enter để gửi • Shift+Enter để xuống dòng', fg=MUTED)
        self.input.delete('1.0', 'end')
        self.input.insert('1.0', self.drafts.pop(None, ''))
        self.append('✦  Bạn muốn tìm hiểu điều gì?\n', 'ai', True)
        self.append('Nhập câu hỏi bên dưới để bắt đầu. Bạn có thể hỏi về một mã hoặc so sánh nhiều cổ phiếu.\n')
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
        self.meter.config(text='Ngữ cảnh tối đa 300.000 token')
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
                self.markdown(row['answer'])
                self.append('\n')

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
                self.heading.config(text=title[:20])
                self.append('', reset=True)
            self.turn = self.store.begin(self.session, question, symbol, observed)
            self.refresh_sessions()
        except sqlite3.Error:
            self.status.config(text='Không ghi được cuộc trò chuyện. Hãy mở lại cửa sổ AI.', fg=RED)
            return
        self.append(f'Bạn    ·    {symbol}    ·    {observed}\n', 'user')
        self.append(question+'\n')
        self.input.delete('1.0', 'end')
        self.input.focus_set()
        self.send.config(text='Dừng', command=self.stop, bg=RED)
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
        for _ in range(100):
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == 'text':
                if not self.answer:
                    self.append('Pulse AI\n', 'ai')
                    self.output.mark_set('answer_start', 'end-1c')
                    self.output.mark_gravity('answer_start', 'left')
                self.answer.append(value)
                self.append(value)
            elif kind == 'progress':
                self.status.config(text=value, fg=GOLD)
            elif kind == 'tool':
                self.status.config(text='AI đang tổng hợp dữ liệu…', fg=GOLD)
                self.tools.append(value)
                if not self.answer:
                    self.append('\n'+value+'\n', 'tool')
                else:
                    self.status.config(text=value, fg=MUTED)
            else:
                if kind == 'ok' and ''.join(self.answer).strip():
                    count, settings = value
                    value = 'Đã lưu cuộc trò chuyện.'
                    self.markdown(''.join(self.answer), replace=True)
                    try:
                        answer = ''.join(self.answer)
                        self.store.finish(self.turn, answer, '\n'.join(self.tools))
                        if count >= memory.THRESHOLD - memory.OUTPUT - 32:
                            args = (self.store, self.session, settings, self.memory_events)
                            threading.Thread(target=self.check_threshold, args=args, daemon=True).start()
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

    @staticmethod
    def check_threshold(store, session, settings, target):
        try:
            current = [dict(role='system', content=''), dict(role='user', content='')]
            messages, state = memory.recall(store, session, current)
            if memory.size(messages) >= memory.THRESHOLD:
                memory.schedule(store, session, state, settings, lambda note: target.put((session, note)))
        except Exception:
            target.put((session, 'Chưa nén được ngữ cảnh • lịch sử gốc vẫn còn'))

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
        self.after_cancel(self.memory_timer)
        self.stop()
        self.destroy()
