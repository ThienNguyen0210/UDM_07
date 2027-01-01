"""Desktop chat workspace. Tk owns the database and presentation, workers only handle I/O."""
import queue
import sqlite3
import threading
import tkinter as tk
from tkinter import scrolledtext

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
        self.listbox = tk.Listbox(sidebar, bg=PANEL, fg=TEXT, bd=0, highlightthickness=0,
                                  font=('Segoe UI', 11), activestyle='none', exportselection=False,
                                  selectbackground=EDGE, selectforeground=GOLD, cursor='hand2')
        self.listbox.pack(fill='both', expand=True, pady=12)
        self.listbox.bind('<<ListboxSelect>>', self.choose)
        self.session_menu = SessionMenu(self, sidebar)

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
        scroll = tk.Scrollbar(composer, orient='vertical', width=10)
        scroll.pack(side='right', fill='y', padx=(0, 8))
        self.input = tk.Text(composer, bg=PANEL, fg=TEXT, insertbackground=GOLD, wrap='word', bd=0,
                             yscrollcommand=scroll.set,
                             font=('Segoe UI', 11), width=20, height=3, undo=False)
        self.input.pack(fill='x', expand=True, side='left', padx=(4, 8))
        scroll.config(command=self.input.yview)
        self.input.bind('<Return>', self.enter)
        self.input.bind('<<Modified>>', self.resize_input)
        self.resize_job = None
        self.input.bind('<Shift-Return>', self.newline)
        self.meter = self.board.label(page, 'Ngữ cảnh tối đa 300.000 token', MUTED, 9)
        self.meter.pack(side='bottom', anchor='w')
        self.status = self.board.label(page, 'Enter để gửi • Shift+Enter để xuống dòng', MUTED, 9)
        self.status.pack(side='bottom', anchor='w', pady=5)
        self.status.config(wraplength=430, justify='left')
        quick = tk.Frame(page, bg=BG)
        quick.pack(side='bottom', fill='x')
        self.button(quick, 'Xem câu hỏi', self.inspect_question, 'right')
        self.button(quick, 'Phân tích mã', lambda: self.suggest('Phân tích xu hướng và thanh khoản mã đang xem.'))
        self.button(quick, 'Toàn bảng', lambda: self.suggest('Đánh giá độ rộng toàn bộ bảng và top 5 mã tăng, giảm mạnh.'))
        self.output = scrolledtext.ScrolledText(page, bg=BG, fg=TEXT, font=('Segoe UI', 11),
                                               wrap='word', bd=0, padx=10, pady=8, spacing2=4,
                                               width=30, height=5, state='disabled')
        self.output.pack(fill='both', expand=True, pady=6)
        self.output.bind('<Configure>', self.transcript_size)
        markdown_view.configure(self.output)
        for name, color in [('user', GOLD), ('ai', MINT), ('tool', MUTED), ('error', RED)]:
            self.output.tag_configure(name, foreground=color, font=('Segoe UI', 10, 'bold'),
                                      spacing1=8, spacing3=3)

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
                self.meter.config(text=note)
        self.memory_timer = self.after(350, self.show_memory)

    def settings(self):
        return load_settings(self.path)

    def append(self, text, tag=None, reset=False):
        follow = reset or self.output.yview()[1] >= .98 or tag == 'question'
        self.output.config(state='normal')
        if reset:
            self.output.delete('1.0', 'end')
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
        for row in self.store.sessions():
            self.ids.append(row['id'])
            title = row['title']
            self.listbox.insert('end', title[:22]+('…' if len(title) > 22 else ''))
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
            self.append(row['question']+'\n', 'question')
            if row['tools']:
                self.append(row['tools']+'\n', 'tool')
            if row['answer'] is None:
                if row['partial']:
                    self.append('Pulse AI\n', 'ai')
                    self.markdown(row['partial'])
                self.append('Phản hồi chưa hoàn tất.\n', 'error')
            else:
                self.append('Pulse AI\n', 'ai')
                self.markdown(row['answer'])
                self.append('\n')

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
        self.append(question+'\n', 'question')
        self.input.delete('1.0', 'end')
        self.last_question = question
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
                    self.append('✓  '+value+'\n', 'tool')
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
        self.send.config(text='Gửi  ↵', command=self.start, bg=GOLD)
        self.new_button.config(state='normal')
        self.status.config(text='Đã dừng nhận nội dung.', fg=GOLD)

    def close(self):
        if self.resize_job is not None:
            self.after_cancel(self.resize_job)
        self.after_cancel(self.memory_timer)
        self.stop()
        self.destroy()
