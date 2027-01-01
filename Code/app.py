"""Windows entry point. A private child process serves the desktop over loopback."""
import argparse
import asyncio
import multiprocessing as mp
from pathlib import Path
import subprocess
import sys
import tkinter as tk

from client import Board
from desktop import Control, GOLD, MINT, RED, PANEL, TEXT
from protocol import HOST, PORT
from server import Market, setup_log, validate
from updates import UpdateManager


def launch(*args):
    command = [sys.executable]
    if not getattr(sys, 'frozen', False):
        command.append(str(Path(__file__).resolve()))
    subprocess.Popen([*command, *args])


async def serve_local(pipe):
    def notify(line):
        if line.startswith(('LISTEN ', 'RATE ', 'ERROR VNDIRECT', 'CONFIG ')):
            pipe.send(line)

    market = Market(30, 2, notify)
    service = asyncio.create_task(market.run(HOST, 0))
    try:
        while not service.done():
            await asyncio.sleep(.15)
            if pipe.poll():
                settings = pipe.recv()
                if settings is None:
                    break
                market.configure(*settings)
    except (EOFError, BrokenPipeError):
        pass
    finally:
        market.stop.set()
        await service


def local_worker(pipe):
    with pipe:
        try:
            setup_log()
            asyncio.run(serve_local(pipe))
        except Exception as exc:
            try:
                pipe.send('FAILED ' + str(exc))
            except OSError:
                pass


class Workspace(Board):
    def __init__(self):
        self.process = self.pipe = None
        self.local_port = None
        super().__init__(autoconnect=False)
        self.title('Market Pulse   •   Thị trường Việt Nam')
        self.state('zoomed')
        self.server_text = tk.StringVar(value='')
        self.controls = None
        self.count, self.hz = 30, 2
        menu = self.nav.menus['File']
        menu.insert_command(0, label='Khởi động lại máy chủ nội bộ', command=self.restart)
        menu.insert_command(1, label='Mở demo 3 Client', command=lambda: launch('--demo'))
        menu.insert_separator(2)
        self.nav.menus['Window'].add_command(label='Điều khiển máy chủ nội bộ', command=self.settings)
        self.button(self.nav, 'Máy chủ', self.settings, 'right').config(fg=GOLD)
        self.updates = UpdateManager(self)
        self.start_local()

    def start_local(self):
        self.local_port = None
        self.loading.wait('Đang tải bảng giá từ VNDIRECT')
        self.state_text('Đang tải VNDIRECT…', GOLD)
        self.footer.config(text='Đang mở máy chủ nội bộ và tải bảng giá…', fg=GOLD)
        self.server_text.set('Đang kết nối VNDIRECT…')
        self.toggle.config(state='disabled')
        self.pipe, child = mp.Pipe()
        self.process = mp.Process(target=local_worker, args=(child,), daemon=True)
        self.process.start()
        child.close()
        self.read_timer = self.after(100, self.read_server)

    def read_server(self):
        if self.pipe is None:
            return
        failure = 'Máy chủ nội bộ đã dừng.'
        try:
            while self.pipe.poll():
                event = self.pipe.recv()
                if event.startswith('FAILED '):
                    failure = event[7:]
                    raise EOFError
                if event.startswith('LISTEN '):
                    self.local_port = int(event.split()[1].split(':')[-1])
                    for entry, value in ((self.host, HOST), (self.port, self.local_port)):
                        entry.config(state='normal')
                        entry.delete(0, 'end')
                        entry.insert(0, value)
                    self.server_text.set(f'TCP  {HOST}:{self.local_port}')
                    self.toggle.config(state='normal')
                    self.connect()
                elif event.startswith('RATE '):
                    self.server_text.set(f'TCP  {HOST}:{self.local_port}\n' + event[5:])
        except (OSError, EOFError):
            self.stop_local()
            self.server_text.set(failure)
            if not self.feed or self.feed.address == (HOST, self.local_port):
                self.disconnect()
                self.error(failure)
                self.toggle.config(text='Thử lại', state='normal', command=self.restart)
            return
        self.read_timer = self.after(150, self.read_server)

    def settings(self):
        if self.controls and self.controls.winfo_exists():
            self.controls.lift()
            return
        panel = self.controls = tk.Toplevel(self)
        panel.title('Máy chủ nội bộ')
        panel.config(bg=PANEL, padx=22, pady=18)
        panel.transient(self)
        self.label(panel, 'MARKET PULSE   /   TCP', GOLD, 12, 'bold').pack(anchor='w')
        tk.Label(panel, textvariable=self.server_text, bg=PANEL, fg=TEXT, justify='left',
                 wraplength=390, font=('Segoe UI', 10)).pack(anchor='w', pady=12)
        count, hz = tk.StringVar(value=str(self.count)), tk.StringVar(value=str(self.hz))
        for title, var, maximum in [('Số mã', count, 200), ('Bản tin mỗi giây', hz, 30)]:
            row = tk.Frame(panel, bg=PANEL)
            row.pack(fill='x', pady=5)
            self.label(row, title, TEXT, 10).pack(side='left')
            tk.Spinbox(row, textvariable=var, from_=1, to=maximum, font=('Segoe UI', 10),
                       width=7).pack(side='right')
        result = self.label(panel, '', MINT, 10)
        result.pack(pady=6)

        def apply():
            try:
                values = int(count.get()), int(hz.get())
                validate(*values)
                if not self.pipe or not self.local_port:
                    raise ValueError('Máy chủ chưa sẵn sàng')
                self.pipe.send(values)
                self.count, self.hz = values
                result.config(text='Đã gửi cấu hình tới máy chủ', fg=MINT)
            except (ValueError, OSError) as exc:
                result.config(text=str(exc), fg=RED)

        actions = tk.Frame(panel, bg=PANEL)
        actions.pack(fill='x')
        self.button(actions, 'Áp dụng', apply).config(fg=GOLD)
        self.button(actions, 'Khởi động lại', self.restart, 'right')

    def stop_local(self):
        if getattr(self, 'read_timer', None):
            self.after_cancel(self.read_timer)
            self.read_timer = None
        if self.pipe:
            try:
                self.pipe.send(None)
            except OSError:
                pass
            self.pipe.close()
            self.pipe = None
        if self.process:
            self.process.join(.35)
            if self.process.is_alive():
                self.process.terminate()
                self.process.join(.35)
            self.process = None

    def restart(self):
        self.disconnect()
        self.stop_local()
        self.count, self.hz = 30, 2
        self.start_local()

    def close(self):
        self.stop_local()
        super().close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--client', action='store_true')
    parser.add_argument('--demo', action='store_true')
    parser.add_argument('--server', action='store_true')
    parser.add_argument('--host', default=HOST)
    parser.add_argument('--port', type=int, default=PORT)
    parser.add_argument('--count', type=int, default=12)
    parser.add_argument('--hz', type=int, default=2)
    parser.add_argument('--tile', type=int, choices=(1, 2, 3))
    args = parser.parse_args()
    if args.demo or args.server:
        setup_log()
        window = Control(args, Market, validate)
    elif args.client:
        window = Board(args.host, args.port, args.tile)
    else:
        window = Workspace()
    icon = Path(__file__).with_name('market.ico')
    if icon.is_file():
        window.iconbitmap(default=str(icon))
    window.mainloop()


if __name__ == '__main__':
    mp.freeze_support()
    main()
