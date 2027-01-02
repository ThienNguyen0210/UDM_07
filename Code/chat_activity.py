"""Collapsible per-turn activity in the transcript, independent of the composer."""
from datetime import datetime
import tkinter as tk

from desktop import GOLD, MINT, MUTED, PANEL, TEXT


class Activity:
    def __init__(self, output, turn, lines=(), finished=False):
        self.output = output
        self.turn = turn
        self.lines = list(lines)
        self.expanded = False
        self.finished = finished
        self.title = 'Nhật ký AI' if finished else 'Đang xử lý…'
        self.panel = tk.Frame(output, bg=PANEL, padx=7, pady=3)
        self.header = tk.Button(self.panel, command=self.toggle, bg=PANEL, activebackground=PANEL,
                                fg=MUTED, activeforeground=GOLD, font=('Segoe UI', 9, 'bold'),
                                bd=0, relief='flat', cursor='hand2', anchor='w', justify='left')
        self.header.pack(fill='x')
        self.details = None
        output.configure(state='normal')
        output.window_create('end', window=self.panel, padx=2, pady=5)
        output.insert('end', '\n', 'tool')
        output.configure(state='disabled')
        self.refresh()

    def resize(self):
        width = max(210, self.output.winfo_width()-60)
        self.header.configure(wraplength=width-28)
        if self.details:
            self.details.config(width=max(15, min(85, (width-30)//9)))

    def refresh(self):
        marker = '▾' if self.expanded else '▸'
        count = f'  ·  {len(self.lines)} sự kiện' if self.lines else ''
        self.header.configure(text=f'{marker}  {self.title}{count}', fg=MUTED if self.finished else MINT)
        self.resize()

    def toggle(self):
        self.expanded = not self.expanded
        if self.expanded:
            if self.details is None:
                self.details = tk.Text(self.panel, height=min(7, max(2, len(self.lines))),
                                       bg=PANEL, fg=TEXT, bd=0, highlightthickness=0, wrap='word',
                                       font=('Segoe UI', 9), padx=6, pady=4, spacing3=3)
                self.details.insert('1.0', '\n'.join(self.lines))
                self.details.config(state='disabled')
                self.details.bind('<MouseWheel>', self.wheel)
                self.details.see('end')
            self.details.pack(fill='x')
        elif self.details:
            self.details.pack_forget()
        self.refresh()

    def wheel(self, event):
        first, last = self.details.yview()
        target = self.output if (event.delta > 0 and first == 0) or (event.delta < 0 and last == 1) else self.details
        target.yview_scroll(-3 if event.delta > 0 else 3, 'units')
        return 'break'

    def record(self, label, *, final=False):
        label = ' '.join(label.split())
        if not label or not self.panel.winfo_exists():
            return
        line = datetime.now().strftime('%H:%M:%S') + '   ' + label
        self.lines.append(line)
        if self.details:
            follow = self.details.yview()[1] >= .98
            self.details.config(state='normal', height=min(7, max(2, len(self.lines))))
            self.details.insert('end', '\n'+line)
            self.details.config(state='disabled')
            if follow:
                self.details.see('end')
        if not self.finished:
            self.title = label if not final else 'Nhật ký AI  ·  '+label
        self.finished |= final
        self.refresh()
