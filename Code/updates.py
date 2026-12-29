"""Release checks run off the Tk thread. The installed program never pulls source."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading
from tkinter import messagebox
from urllib.request import Request, urlopen

from navigation import REPO

LATEST = 'https://api.github.com/repos/ThienNguyen0210/UDM_07/releases/latest'
INSTALLER = 'MarketPulse-Setup.exe'
MAX_SIZE = 120 * 1024 * 1024
VERSION_FILE = Path(__file__).with_name('version.txt')
VERSION = VERSION_FILE.read_text(encoding='ascii').strip() if VERSION_FILE.exists() else '1.0.0'


@dataclass(frozen=True)
class Release:
    version: str
    url: str
    digest: str
    size: int


def parse_release(payload, current):
    tag = payload.get('tag_name', '')
    if not re.fullmatch(r'v\d{1,4}\.\d{1,4}\.\d{1,4}', tag) or payload.get('draft') or payload.get('prerelease'):
        raise ValueError('Không đọc được phiên bản phát hành')
    if tuple(map(int, tag[1:].split('.'))) <= tuple(map(int, current.split('.'))):
        return None
    expected = f'{REPO}/releases/download/{tag}/{INSTALLER}'
    for asset in payload['assets']:
        if asset['name'] != INSTALLER or asset['browser_download_url'] != expected:
            continue
        digest = asset.get('digest') or ''
        size = asset['size']
        if re.fullmatch(r'sha256:[0-9a-f]{64}', digest) and type(size) is int and 0 < size <= MAX_SIZE:
            return Release(tag[1:], expected, digest[7:], size)
    raise ValueError('Thiếu bộ cài hoặc mã SHA-256 từ GitHub')


def check_latest():
    request = Request(LATEST, headers={'Accept': 'application/vnd.github+json',
                                       'User-Agent': 'MarketPulse/' + VERSION})
    with urlopen(request, timeout=10) as response:
        return parse_release(json.loads(response.read(512 * 1024)), VERSION)


def download(release):
    folder = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'MarketPulse' / 'Updates'
    folder.mkdir(parents=True, exist_ok=True)
    checksum = hashlib.sha256()
    count = 0
    with tempfile.NamedTemporaryFile(dir=folder, suffix='.part', delete=False) as out:
        path = Path(out.name)
    try:
        with urlopen(release.url, timeout=30) as response, path.open('wb') as output:
            while block := response.read(128 * 1024):
                count += len(block)
                if count > release.size:
                    raise ValueError('Tệp vượt kích thước công bố')
                output.write(block)
                checksum.update(block)
        if count != release.size or checksum.hexdigest() != release.digest:
            raise ValueError('Xác minh bộ cài thất bại')
        installer = folder / f'MarketPulse-{release.version}.exe'
        path.replace(installer)
        return installer
    finally:
        path.unlink(missing_ok=True)


class UpdateManager:
    def __init__(self, window):
        self.window = window
        self.results = queue.SimpleQueue()
        self.busy = False
        self.menu = window.nav.menus['Help']
        self.menu.insert_command(0, label='Kiểm tra cập nhật…', command=self.check)
        self.menu.insert_separator(1)
        window.title(f'Market Pulse   •   Thị trường Việt Nam   /   v{VERSION}')
        if getattr(sys, 'frozen', False):
            window.after(3500, self.automatic)

    def automatic(self):
        self.check(quiet=True)
        self.window.after(6 * 60 * 60 * 1000, self.automatic)

    def check(self, quiet=False):
        if not self.busy:
            self.start(check_latest, 'Đang kiểm tra…', quiet)

    def start(self, work, label, quiet):
        self.busy = True
        self.menu.entryconfigure(0, state='disabled', label=label)

        def worker():
            try:
                self.results.put(work())
            except Exception as error:
                self.results.put(error)

        threading.Thread(target=worker, daemon=True).start()
        self.window.after(150, self.finish, quiet)

    def finish(self, quiet):
        try:
            result = self.results.get_nowait()
        except queue.Empty:
            self.window.after(150, self.finish, quiet)
            return
        self.busy = False
        self.menu.entryconfigure(0, state='normal', label='Kiểm tra cập nhật…')
        title = 'Cập nhật Market Pulse'
        if isinstance(result, Exception):
            if not quiet:
                messagebox.showerror(title, str(result), parent=self.window)
        elif result is None:
            if not quiet:
                messagebox.showinfo(title, f'Bạn đang dùng bản mới nhất: {VERSION}', parent=self.window)
        elif isinstance(result, Release):
            prompt = (f'Có bản {result.version} (hiện tại: {VERSION}).\n\n'
                      'Tải bộ cài từ GitHub và cập nhật ngay? Ứng dụng sẽ đóng sau khi xác minh tệp. '
                      'Hãy đóng các cửa sổ demo khác trước khi cập nhật.')
            if messagebox.askyesno(title, prompt, parent=self.window):
                self.start(lambda: download(result), 'Đang tải bộ cài…', False)
        else:
            try:
                subprocess.Popen([str(result), '/SILENT', '/NORESTART', '/CLOSEAPPLICATIONS', '/UPDATE=1'])
            except OSError as exc:
                messagebox.showerror(title, str(exc), parent=self.window)
            else:
                self.window.close()
