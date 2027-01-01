"""Let Tk draw in the Windows caption while keeping native resize and taskbar behavior."""
import ctypes as ct
from ctypes import wintypes as wt
import sys


if sys.platform == 'win32':
    user = ct.WinDLL('user32')
    controls = ct.WinDLL('comctl32')
    result = ct.c_ssize_t
    callback = ct.WINFUNCTYPE(result, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM,
                              ct.c_size_t, ct.c_size_t)
    user.GetParent.argtypes = [wt.HWND]
    user.GetParent.restype = wt.HWND
    user.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ct.c_int, ct.c_int, ct.c_int, ct.c_int, wt.UINT]
    user.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    controls.SetWindowSubclass.argtypes = [wt.HWND, callback, ct.c_size_t, ct.c_size_t]
    controls.RemoveWindowSubclass.argtypes = [wt.HWND, callback, ct.c_size_t]
    controls.DefSubclassProc.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    controls.DefSubclassProc.restype = result

    WM_NCCALCSIZE, WM_NCDESTROY = 0x83, 0x82
    WM_NCLBUTTONDOWN, HTCAPTION = 0xA1, 2
    FRAME_CHANGED = 0x20 | 0x10 | 0x04 | 0x02 | 0x01

    @callback
    def frame_proc(hwnd, msg, wparam, lparam, subclass_id, data):
        if msg == WM_NCCALCSIZE and wparam:
            # The first RECT is the proposed outer window. Keep the standard side
            # and bottom insets, plus a thin resize border instead of the caption.
            rect = wt.RECT.from_address(lparam)
            left, top = rect.left, rect.top
            controls.DefSubclassProc(hwnd, msg, wparam, lparam)
            rect.top = top + max(0, rect.left - left)
            return 0
        if msg == WM_NCDESTROY:
            controls.RemoveWindowSubclass(hwnd, frame_proc, subclass_id)
        return controls.DefSubclassProc(hwnd, msg, wparam, lparam)


def integrate(window):
    if sys.platform != 'win32':
        return False
    hwnd = user.GetParent(window.winfo_id())
    if not hwnd or not controls.SetWindowSubclass(hwnd, frame_proc, 1, 0):
        return False
    # Color the residual Windows resize edge on supported Windows versions.
    dark = wt.BOOL(True)
    ct.windll.dwmapi.DwmSetWindowAttribute(wt.HWND(hwnd), 20, ct.byref(dark), ct.sizeof(dark))
    user.SetWindowPos(hwnd, None, 0, 0, 0, 0, FRAME_CHANGED)
    return True


def begin_move(window, event):
    if sys.platform == 'win32':
        user.ReleaseCapture()
        coords = (event.x_root & 0xffff) | ((event.y_root & 0xffff) << 16)
        user.PostMessageW(user.GetParent(window.winfo_id()), WM_NCLBUTTONDOWN, HTCAPTION, coords)
