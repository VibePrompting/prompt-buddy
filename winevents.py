"""Event-based window tracking (SetWinEventHook): reports every movement of the Claude window
immediately, no polling needed to catch up.

The hook must be registered on Qt's main thread: the out-of-context callback runs on the
message queue of the thread that registered it, and Qt's event loop pumps that.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

WINEVENTPROC = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND,
                                  wintypes.LONG, wintypes.LONG, wintypes.DWORD, wintypes.DWORD)
user32.SetWinEventHook.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.HMODULE,
                                   WINEVENTPROC, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD]
user32.SetWinEventHook.restype = wintypes.HANDLE
user32.UnhookWinEvent.argtypes = [wintypes.HANDLE]
user32.UnhookWinEvent.restype = wintypes.BOOL

EVENT_SYSTEM_MOVESIZEEND = 0x000B
EVENT_OBJECT_LOCATIONCHANGE = 0x800B
WINEVENT_OUTOFCONTEXT = 0x0000
OBJID_WINDOW = 0


class WindowWatcher:
    def __init__(self, on_move, on_move_end) -> None:
        self._on_move, self._on_move_end = on_move, on_move_end
        self._proc = WINEVENTPROC(self._callback)   # a reference is needed, otherwise the GC collects it
        self._hooks: list[int] = []
        self._pid = 0
        self._hwnd = 0

    def watch(self, pid: int, hwnd: int) -> None:
        self._hwnd = hwnd
        if pid == self._pid:
            return
        self.unwatch()
        self._pid = pid
        if not pid:
            return
        for lo, hi in ((EVENT_OBJECT_LOCATIONCHANGE, EVENT_OBJECT_LOCATIONCHANGE),
                       (EVENT_SYSTEM_MOVESIZEEND, EVENT_SYSTEM_MOVESIZEEND)):
            h = user32.SetWinEventHook(lo, hi, None, self._proc, pid, 0, WINEVENT_OUTOFCONTEXT)
            if h:
                self._hooks.append(h)

    def unwatch(self) -> None:
        for h in self._hooks:
            user32.UnhookWinEvent(h)
        self._hooks.clear()
        self._pid = 0

    def _callback(self, _hook, event, hwnd, id_object, id_child, _thread, _time) -> None:
        if hwnd != self._hwnd or id_object != OBJID_WINDOW or id_child != 0:
            return
        try:
            if event == EVENT_OBJECT_LOCATIONCHANGE:
                self._on_move()
            elif event == EVENT_SYSTEM_MOVESIZEEND:
                self._on_move_end()
        except Exception:
            pass  # an exception escaping the callback cannot be handled through ctypes
