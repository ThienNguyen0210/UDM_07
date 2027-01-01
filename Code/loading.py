"""Non-modal, delayed loading card owned by one Tk window."""
import tkinter as tk
from tkinter import ttk

from desktop import PANEL, TEXT, MUTED, GOLD


class LoadingCard(tk.Frame):
    def __init__(self, parent, delay=800):
        super().__init__(parent, bg=PANEL, highlightthickness=1, highlightbackground='#424b59',
                         padx=21, pady=16)
        self.delay = delay
        self.timer = None
        self.active = False
        tk.Label(self, text='Đang tải dữ liệu...', font=('Segoe UI', 13, 'bold'),
                 bg=PANEL, fg=TEXT).pack(anchor='w')
        self.detail = tk.Label(self, bg=PANEL, fg=MUTED, font=('Segoe UI', 10), wraplength=310)
        self.detail.pack(anchor='w', pady=(4, 12))
        ttk.Style(self).configure('Pulse.Horizontal.TProgressbar', background=GOLD,
                                  troughcolor='#303742', borderwidth=0, thickness=4)
        self.progress = ttk.Progressbar(self, length=292, mode='indeterminate',
                                       style='Pulse.Horizontal.TProgressbar')
        self.progress.pack(fill='x')
        tk.Button(self, text='Ẩn • Tiếp tục tải', command=self.hide, cursor='hand2', font=('Segoe UI', 9),
                  bg=PANEL, fg=GOLD, activebackground=PANEL, activeforeground=TEXT,
                  relief='flat', bd=0).pack(anchor='e', pady=(10, 0))

    def wait(self, detail):
        if self.detail['text'] != detail:
            self.detail.config(text=detail)
        if not self.active:
            self.active = True
            self.timer = self.after(self.delay, self.show)

    def show(self):
        self.timer = None
        self.place(relx=.5, rely=.5, anchor='center')
        self.lift()
        self.progress.start(14)

    def hide(self):
        if self.timer is not None:
            self.after_cancel(self.timer)
            self.timer = None
        self.progress.stop()
        self.place_forget()

    def finish(self):
        if self.active:
            self.hide()
            self.active = False
