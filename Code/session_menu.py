"""Session actions target the clicked conversation, independently of the open one."""
import sqlite3
import tkinter as tk
from tkinter import messagebox, simpledialog

from desktop import BG, GOLD, MUTED, PANEL, RED, TEXT


class SessionMenu:
    def __init__(self, dialog, sidebar):
        self.dialog = dialog
        self.target = None
        self.menu = tk.Menu(sidebar, tearoff=False, bg=PANEL, fg=TEXT,
                            activebackground=BG, activeforeground=GOLD)
        self.menu.add_command(label='Đổi tên phiên…', accelerator='F2', command=self.rename)
        self.menu.add_separator()
        self.menu.add_command(label='Xóa phiên…', accelerator='Del', foreground=RED, command=self.delete)
        box = dialog.listbox
        box.bind('<Button-3>', self.popup)
        box.bind('<F2>', lambda event: self.current(self.rename))
        box.bind('<Delete>', lambda event: self.current(self.delete))
        box.bind('<Shift-F10>', self.keyboard_menu)
        bar = tk.Frame(sidebar, bg=PANEL)
        bar.pack(side='bottom', fill='x', before=box, pady=(4, 0))
        self.rename_button = dialog.button(bar, 'Đổi tên', lambda: self.current(self.rename))
        self.delete_button = dialog.button(bar, 'Xóa phiên', lambda: self.current(self.delete), 'right')
        self.delete_button.config(fg=RED)
        self.sync()

    def sync(self):
        state = 'normal' if self.dialog.session is not None else 'disabled'
        for button in (self.rename_button, self.delete_button):
            button.configure(state=state, disabledforeground=MUTED)

    def current(self, action):
        self.target = self.dialog.session
        if self.target is not None:
            action()
        return 'break'

    def keyboard_menu(self, event):
        box = self.dialog.listbox
        index = box.curselection()
        if index and box.bbox(index[0]):
            _, y, _, height = box.bbox(index[0])
            self.target = self.dialog.ids[index[0]]
            self.menu.tk_popup(box.winfo_rootx()+12, box.winfo_rooty()+y+height)
        return 'break'

    def popup(self, event):
        box = self.dialog.listbox
        index = box.nearest(event.y)
        if index is None or not 0 <= index < len(self.dialog.ids):
            return 'break'
        bounds = box.bbox(index)
        if bounds and bounds[1] <= event.y < bounds[1] + bounds[3]:
            self.target = self.dialog.ids[index]
            self.menu.tk_popup(event.x_root, event.y_root)
        return 'break'

    def title(self, session):
        return next((row['title'] for row in self.dialog.store.sessions() if row['id'] == session), None)

    def rename(self):
        dialog, session = self.dialog, self.target
        try:
            old = self.title(session)
            if old is None:
                return
            value = simpledialog.askstring('Đổi tên phiên', 'Tên cuộc trò chuyện:',
                                           initialvalue=old, parent=dialog)
            if value is None:
                return
            name = ' '.join(value.split())
            if not 1 <= len(name) <= 80:
                messagebox.showinfo('Đổi tên phiên', 'Nhập tên từ 1 đến 80 ký tự.', parent=dialog)
                return
            dialog.store.rename(session, name)
            dialog.refresh_sessions()
            if dialog.session == session:
                dialog.heading.configure(text=name[:20])
        except sqlite3.Error:
            messagebox.showerror('Pulse AI', 'Chưa thể đổi tên. Vui lòng thử lại.', parent=dialog)

    def delete(self):
        dialog, session = self.dialog, self.target
        try:
            title = self.title(session)
            if title is None:
                return
            message = (f'Xóa phiên “{title}” cùng toàn bộ tin nhắn và bản tóm tắt trên máy?'
                       '\nThao tác này không thể hoàn tác.')
            if session == dialog.session and dialog.cancel_event:
                message += '\nCâu trả lời đang tạo cũng sẽ dừng.'
            if not messagebox.askyesno('Xóa phiên', message, default='no', parent=dialog):
                return
            dialog.store.delete(session)
            dialog.drafts.pop(session, None)
            if dialog.session == session:
                dialog.stop()
                dialog.session = None
                dialog.new()
            dialog.refresh_sessions()
        except sqlite3.Error:
            messagebox.showerror('Pulse AI', 'Chưa thể xóa phiên. Vui lòng thử lại.', parent=dialog)
