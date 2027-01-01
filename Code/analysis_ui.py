"""Non-blocking AI analysis of one user-selected market snapshot."""
import queue
import threading
import tkinter as tk
from tkinter import scrolledtext

from candles import local_time
from desktop import BG, GOLD, MINT, MUTED, PANEL, RED, TEXT
from vilao import AnalysisError, Settings, analyze, config_path, load_settings, market_prompt, save_settings


class AnalysisDialog(tk.Toplevel):
    def __init__(self, board):
        super().__init__(board)
        self.board = board
        self.title('Market Pulse   /   Phân tích AI')
        self.transient(board)
        self.geometry(f'680x{min(700, max(470, self.winfo_screenheight()-120))}')
        self.minsize(520, 440)
        self.configure(bg=BG, padx=18, pady=14)
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.cancel_event = None
        self.timer = None
        self.path = config_path()
        try:
            settings = load_settings(self.path)
            hint = 'Sẵn sàng' if settings.key and settings.model else 'Nhập API key và model ID của bạn để bắt đầu.'
        except (OSError, UnicodeError):
            settings = Settings()
            hint = 'Không đọc được .env. Hãy kiểm tra tệp cấu hình.'
        board.label(self, '✦  PHÂN TÍCH THỊ TRƯỜNG    /    VILAO AI', GOLD, 13, 'bold').pack(anchor='w')
        self.context = board.label(self, '', TEXT, 10, 'bold')
        self.context.pack(anchor='w', pady=(6, 8))
        config = tk.Frame(self, bg=PANEL, padx=12, pady=10)
        config.pack(fill='x')
        config.columnconfigure(1, weight=1)
        self.key = tk.StringVar(value=settings.key)
        self.model = tk.StringVar(value=settings.model)
        self.stream = tk.BooleanVar(value=settings.stream)
        for i, (label, variable) in enumerate([('API key', self.key), ('Model ID', self.model)]):
            board.label(config, label, MUTED, 10).grid(row=i, column=0, sticky='w', padx=(0, 12))
            entry = tk.Entry(config, textvariable=variable, show='•' if not i else '', bg=BG,
                             fg=TEXT, relief='flat', insertbackground=GOLD, font=('Consolas', 10))
            entry.grid(row=i, column=1, sticky='ew', ipady=5, pady=3)
        options = tk.Frame(config, bg=PANEL)
        options.grid(row=2, column=0, columnspan=2, sticky='ew', pady=(6, 0))
        tk.Checkbutton(options, text='Stream • Hiện từng phần', variable=self.stream, bg=PANEL,
                       activebackground=PANEL, fg=TEXT, selectcolor=BG, activeforeground=GOLD,
                       font=('Segoe UI', 10)).pack(side='left')
        board.button(options, 'Lưu .env', self.save, 'right').config(fg=GOLD)
        tk.Label(self, text='Khi bấm Phân tích, dữ liệu giá, khối lượng và thống kê nhóm mã sẽ được gửi tới '
                 'api.vilao.ai. Có thể phát sinh phí theo tài khoản của bạn.', bg=BG, fg=MUTED,
                 wraplength=465, justify='left', font=('Segoe UI', 9)).pack(anchor='w', pady=(8, 5))
        buttons = tk.Frame(self, bg=BG)
        buttons.pack(fill='x')
        self.start_btn = board.button(buttons, '✦  Phân tích', self.start)
        self.start_btn.config(bg=GOLD, fg=BG, padx=16)
        self.stop_btn = board.button(buttons, 'Dừng', self.stop, 'right')
        self.stop_btn.config(state='disabled', fg=RED)
        self.status = board.label(self, hint, MUTED, 9)
        self.status.pack(anchor='w', pady=5)
        self.output = scrolledtext.ScrolledText(self, font=('Segoe UI', 11), bg=PANEL, fg=TEXT,
                       wrap='word', padx=14, pady=12, relief='flat', state='disabled', height=6)
        self.output.pack(fill='both', expand=True)
        self.bind('<Escape>', lambda event: self.close())
        self.describe()

    def describe(self):
        b = self.board
        row = b.rows.get(b.symbol)
        if not row:
            self.context.config(text='Chưa nhận bảng giá')
            return
        stamp = local_time(row['ts']).strftime('%d/%m/%Y %H:%M')
        self.context.config(text=f"{b.symbol}   •   {row['price']:,} ₫   •   {stamp}   •   {len(b.rows)} mã")

    def settings(self):
        return Settings(self.key.get().strip(), self.model.get().strip(), self.stream.get())

    def save(self):
        try:
            save_settings(self.path, self.settings())
            self.status.config(text='Đã lưu .env trên máy này.', fg=MINT)
        except ValueError as exc:
            self.status.config(text='Không đọc được .env' if isinstance(exc, UnicodeError) else str(exc), fg=RED)
        except OSError:
            self.status.config(text='Không ghi được tệp .env trên máy.', fg=RED)

    def append(self, text, reset=False):
        self.output.config(state='normal')
        if reset:
            self.output.delete('1.0', 'end')
        self.output.insert('end', text)
        self.output.see('end')
        self.output.config(state='disabled')

    def start(self):
        b = self.board
        if self.cancel_event:
            return
        if not b.feed or b.symbol not in b.rows or not b.feed.packet:
            self.status.config(text='Cần kết nối và nhận bảng giá trước khi phân tích.', fg=RED)
            return
        settings = self.settings()
        try:
            settings.validate()
        except ValueError as exc:
            self.status.config(text=str(exc), fg=RED)
            return
        self.describe()
        prompt = market_prompt(b.rows, b.symbol, b.history, b.feed.packet['stale'])
        self.append('', reset=True)
        self.start_btn.config(state='disabled')
        self.stop_btn.config(state='normal')
        self.status.config(text='Đang phân tích dữ liệu…', fg=GOLD)
        self.cancel_event = threading.Event()
        self.events = queue.Queue()
        threading.Thread(target=self.worker, args=(settings, prompt, self.cancel_event, self.events),
                         daemon=True).start()
        self.timer = self.after(50, self.receive)

    @staticmethod
    def worker(settings, prompt, cancel, events):
        received = False
        try:
            for token in analyze(settings, prompt, cancel):
                if cancel.is_set():
                    return
                events.put(('text', token))
                received = True
            if not received:
                raise AnalysisError('Không có nội dung trả về.')
            events.put(('ok', 'Hoàn tất • Nhận định tham khảo theo dữ liệu đã gửi.'))
        except AnalysisError as exc:
            events.put(('error', str(exc)))
        except Exception:
            events.put(('error', 'Không nhận được phản hồi hợp lệ. Kiểm tra kết nối và model ID.'))

    def receive(self):
        self.timer = None
        for _ in range(100):
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == 'text':
                self.append(value)
            else:
                self.stop()
                self.status.config(text=value, fg=MINT if kind == 'ok' else RED)
                return
        self.timer = self.after(50, self.receive)

    def stop(self):
        if self.cancel_event:
            self.cancel_event.set()
            self.cancel_event = None
        if self.timer:
            self.after_cancel(self.timer)
            self.timer = None
        self.start_btn.config(state='normal')
        self.stop_btn.config(state='disabled')
        self.status.config(text='Đã dừng nhận nội dung.', fg=GOLD)

    def close(self):
        self.stop()
        self.destroy()
