# -*- coding: utf-8 -*-
"""Windows 文件拖放（纯 ctypes，无第三方依赖）

关键设计：窗口过程回调里**绝不调用任何 Tk 方法**。
只把拖入的路径追加到 _pending 列表，由 Tk 主循环定时轮询取走。
在 C 消息回调里直接调 Tk（after/event_generate 等）会造成 Tcl 解释器重入，
表现为拖一下就闪退。
"""
import os
import sys
import ctypes
from ctypes import wintypes

WM_DROPFILES = 0x0233
GWLP_WNDPROC = -4
EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif", ".tif", ".tiff")

_pending = []        # 待处理路径（只由窗口过程写、主循环读）
_keep = []           # 保持回调引用，防止被 GC
_state = {"ok": False}


def take_pending():
    """由 Tk 主循环调用，取走并清空待处理列表"""
    if not _pending:
        return []
    out = list(_pending)
    del _pending[:]
    return out


def is_enabled():
    return _state["ok"]


def _top_hwnd(root):
    try:
        return int(root.wm_frame(), 16)
    except Exception:
        return int(root.winfo_id())


def enable_drop(root):
    """注册拖放。成功返回 True。不接收回调，只负责把路径放进 _pending。"""
    if not sys.platform.startswith("win"):
        return False
    if _state["ok"]:
        return True
    try:
        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32
        ptr_size = ctypes.sizeof(ctypes.c_void_p)
        mask = (1 << (ptr_size * 8)) - 1

        shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
        shell32.DragAcceptFiles.restype = None
        shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                           ctypes.c_wchar_p, ctypes.c_uint]
        shell32.DragQueryFileW.restype = ctypes.c_uint
        shell32.DragFinish.argtypes = [ctypes.c_void_p]
        shell32.DragFinish.restype = None
        user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, ctypes.c_uint,
                                           wintypes.WPARAM, wintypes.LPARAM]
        user32.CallWindowProcW.restype = ctypes.c_ssize_t

        root.update_idletasks()
        hwnd = _top_hwnd(root)
        shell32.DragAcceptFiles(wintypes.HWND(hwnd), True)

        if ptr_size == 8:
            get_long = user32.GetWindowLongPtrW
            set_long = user32.SetWindowLongPtrW
        else:
            get_long = user32.GetWindowLongW
            set_long = user32.SetWindowLongW
        get_long.argtypes = [wintypes.HWND, ctypes.c_int]
        get_long.restype = ctypes.c_ssize_t
        set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        set_long.restype = ctypes.c_ssize_t

        old_proc = get_long(hwnd, GWLP_WNDPROC)
        if not old_proc:
            return False

        WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, ctypes.c_uint,
                                     wintypes.WPARAM, wintypes.LPARAM)

        def _proc(h, msg, wp, lp):
            if msg == WM_DROPFILES:
                try:
                    hd = ctypes.c_void_p(wp)
                    total = shell32.DragQueryFileW(hd, 0xFFFFFFFF, None, 0)
                    for i in range(total):
                        n = shell32.DragQueryFileW(hd, i, None, 0)
                        if n <= 0:
                            continue
                        buf = ctypes.create_unicode_buffer(n + 1)
                        shell32.DragQueryFileW(hd, i, buf, n + 1)
                        if buf.value:
                            _pending.append(buf.value)      # 只动 Python 列表
                    shell32.DragFinish(hd)
                except Exception:
                    pass
                return 0
            try:
                return user32.CallWindowProcW(ctypes.c_void_p(old_proc & mask), h, msg, wp, lp)
            except Exception:
                return 0

        cb = WNDPROC(_proc)
        set_long(hwnd, GWLP_WNDPROC, ctypes.cast(cb, ctypes.c_void_p).value)
        _keep.append((cb, old_proc, hwnd))
        _state["ok"] = True
        return True
    except Exception:
        return False
