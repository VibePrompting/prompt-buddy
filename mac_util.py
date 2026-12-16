"""macOS helpers with the same names as winutil.py: clipboard, keys, foreground, screen pixels, windows.

A window "handle" of another app is its CGWindowID; one of our own is Qt's winId (an NSView pointer).
Coordinates are points from the top left of the main screen, the same as Qt's logical pixels.
"""

from __future__ import annotations

import ctypes
import os
import time

import objc
import Quartz
from AppKit import NSApp, NSPasteboard, NSPasteboardTypeString, NSRunningApplication, NSWorkspace
from ApplicationServices import (AXIsProcessTrusted, AXIsProcessTrustedWithOptions, AXUIElementCreateApplication,
                                 AXUIElementSetAttributeValue, kAXTrustedCheckOptionPrompt)

# virtual key codes; VK_CONTROL is the Command key, as Qt's ControlModifier is on macOS
VK_CONTROL, VK_SHIFT, VK_MENU, VK_RETURN, VK_A, VK_V = 0x37, 0x38, 0x3A, 0x24, 0x00, 0x09
VK_HOME, VK_END = 0x7E, 0x7D            # with Command: up / down, the start / end of the text
_FLAGS = {VK_CONTROL: Quartz.kCGEventFlagMaskCommand, VK_SHIFT: Quartz.kCGEventFlagMaskShift,
          VK_MENU: Quartz.kCGEventFlagMaskAlternate}
_VIEW_MIN = 1 << 32                     # window ids are 32-bit numbers, pointers are above them


def trusted() -> bool:
    """Whether the user has allowed Accessibility: without it no other app's window can be read."""
    return bool(AXIsProcessTrusted())


def ask_trust() -> bool:
    """Shows the system's own question if it is not allowed yet."""
    return bool(AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True}))


def can_see_screen(ask: bool = False) -> bool:
    """Screen Recording permission: "Chameleon" needs it to read the input box's colour."""
    return bool(Quartz.CGPreflightScreenCaptureAccess() or (ask and Quartz.CGRequestScreenCaptureAccess()))


def reduced_motion() -> bool:
    return bool(NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion())


# -- clipboard ------------------------------------------------------------------
def clipboard_get_text() -> str | None:
    text = NSPasteboard.generalPasteboard().stringForType_(NSPasteboardTypeString)
    return None if text is None else str(text)


def clipboard_set_text(text: str) -> None:
    board = NSPasteboard.generalPasteboard()
    board.clearContents()
    if not board.setString_forType_(text, NSPasteboardTypeString):
        raise RuntimeError("NSPasteboard")


# -- windows --------------------------------------------------------------------
def _info(hwnd: int):
    if not hwnd or hwnd >= _VIEW_MIN:
        return None
    found = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionIncludingWindow, hwnd)
    return found[0] if found else None


def window_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    w = _info(hwnd)
    if w is None:
        return None
    b = w[Quartz.kCGWindowBounds]
    return (round(b["X"]), round(b["Y"]), round(b["X"] + b["Width"]), round(b["Y"] + b["Height"]))


frame_rect = window_rect


def window_pid(hwnd: int) -> int:
    w = _info(hwnd)
    return int(w[Quartz.kCGWindowOwnerPID]) if w is not None else 0


def front_pid() -> int:
    app = NSWorkspace.sharedWorkspace().frontmostApplication()
    return int(app.processIdentifier()) if app else 0


def front_window(pid: int) -> int:
    """The window id of the app's topmost ordinary window (0: none on the screen)."""
    opts = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
    for w in Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID) or ():
        if w.get(Quartz.kCGWindowOwnerPID) == pid and w.get(Quartz.kCGWindowLayer) == 0 \
                and w[Quartz.kCGWindowBounds]["Height"] > 120:
            return int(w[Quartz.kCGWindowNumber])
    return 0


def _ns_window(view: int):
    return objc.objc_object(c_void_p=ctypes.c_void_p(view)).window()


class _PSN(ctypes.Structure):
    _fields_ = [("high", ctypes.c_uint32), ("low", ctypes.c_uint32)]


try:
    _process = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    _process.GetProcessForPID.argtypes = [ctypes.c_int, ctypes.POINTER(_PSN)]
    _process.SetFrontProcessWithOptions.argtypes = [ctypes.POINTER(_PSN), ctypes.c_uint32]
except (OSError, AttributeError):
    _process = None


def activate_pid(pid: int) -> None:
    """Brings an app to the front, ours or another. Since macOS 14 the ordinary calls are only requests
    that the system may ignore, so the old process call goes first."""
    psn = _PSN()
    if _process is not None and _process.GetProcessForPID(pid, ctypes.byref(psn)) == 0 \
            and _process.SetFrontProcessWithOptions(ctypes.byref(psn), 1) == 0:     # 1: only its front window
        return
    AXUIElementSetAttributeValue(AXUIElementCreateApplication(pid), "AXFrontmost", True)
    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if app:
        app.activateWithOptions_(2)             # NSApplicationActivateIgnoringOtherApps


def set_foreground(hwnd: int) -> None:
    if hwnd >= _VIEW_MIN:
        if not NSApp.isActive():
            activate_pid(os.getpid())
        win = _ns_window(hwnd)
        if win is not None:
            win.makeKeyAndOrderFront_(None)
    elif pid := window_pid(hwnd):
        activate_pid(pid)


def foreground_is(hwnd: int) -> bool:
    if hwnd >= _VIEW_MIN:
        win = _ns_window(hwnd)
        return win is not None and bool(win.isKeyWindow())
    return bool(hwnd) and front_pid() == window_pid(hwnd)


def float_everywhere(view: int) -> None:
    """Our small windows stay visible while another app is active, on every space and over full screen."""
    win = _ns_window(view)
    if win is not None:
        if win.respondsToSelector_("setHidesOnDeactivate:"):
            win.setHidesOnDeactivate_(False)
        win.setCollectionBehavior_(1 | 256)     # CanJoinAllSpaces | FullScreenAuxiliary
        win.setHasShadow_(False)                # the cover must not stand out from the app's box


# -- keys -----------------------------------------------------------------------
def keys_held() -> bool:
    state = Quartz.kCGEventSourceStateHIDSystemState
    flags = Quartz.CGEventSourceFlagsState(state)
    held = (Quartz.kCGEventFlagMaskCommand | Quartz.kCGEventFlagMaskShift | Quartz.kCGEventFlagMaskAlternate
            | Quartz.kCGEventFlagMaskControl)
    return bool(flags & held) or any(Quartz.CGEventSourceButtonState(state, b) for b in (0, 1, 2))


def _post(key: int, down: bool, flags: int = 0, text: str = "") -> None:
    ev = Quartz.CGEventCreateKeyboardEvent(None, key, down)
    Quartz.CGEventSetFlags(ev, flags)
    if text:
        Quartz.CGEventKeyboardSetUnicodeString(ev, len(text), text)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)


def key_combo(*vks: int) -> None:
    flags = 0
    for vk in vks:
        flags |= _FLAGS.get(vk, 0)
    keys = [vk for vk in vks if vk not in _FLAGS]
    for down in (True, False):
        for vk in keys if down else reversed(keys):
            _post(vk, down, flags)
            time.sleep(0.02)


def type_char(ch: str) -> None:
    end = time.monotonic() + 0.15
    while keys_held() and time.monotonic() < end:
        time.sleep(0.01)
    _post(0, True, text=ch)
    _post(0, False, text=ch)


# -- screen ---------------------------------------------------------------------
def grab_screen(x: int, y: int, w: int, h: int, hwnd: int = 0) -> bytes | None:
    """The pixels of a rect (points) of one window, without what lies over it, as BGRX rows.
    None without the Screen Recording permission: the system would return the wallpaper."""
    if w <= 0 or h <= 0 or not can_see_screen():
        return None
    img = Quartz.CGWindowListCreateImage(
        Quartz.CGRectMake(x, y, w, h),
        Quartz.kCGWindowListOptionIncludingWindow if hwnd else Quartz.kCGWindowListOptionOnScreenOnly, hwnd,
        Quartz.kCGWindowImageNominalResolution | Quartz.kCGWindowImageBoundsIgnoreFraming)
    if img is None:
        return None
    buf = bytearray(w * h * 4)
    # the display's own colour values, so that our window painted with them looks the same
    ctx = Quartz.CGBitmapContextCreate(buf, w, h, 8, w * 4, Quartz.CGColorSpaceCreateWithName(Quartz.kCGColorSpaceSRGB),
                                       Quartz.kCGImageAlphaPremultipliedFirst | Quartz.kCGBitmapByteOrder32Little)
    if ctx is None:
        return None
    Quartz.CGContextDrawImage(ctx, Quartz.CGRectMake(0, 0, w, h), img)
    return bytes(buf)


# -- the app --------------------------------------------------------------------
def prepare(app) -> None:
    """Call once after QApplication: our tool windows must not hide when the chat app is active."""
    from PySide6.QtCore import QEvent, QObject, Qt
    NSApp.setActivationPolicy_(1)               # no Dock icon: the menu bar icon is the app

    class Floating(QObject):
        def eventFilter(self, obj, event) -> bool:
            kind = event.type()
            if kind == QEvent.Type.Show and obj.isWidgetType() and obj.isWindow() \
                    and obj.windowType() == Qt.WindowType.Dialog:
                set_foreground(int(obj.winId()))            # Settings, the permission message
            elif kind in (QEvent.Type.Polish, QEvent.Type.Show) and obj.isWidgetType() and obj.isWindow() \
                    and obj.windowType() == Qt.WindowType.Tool:
                if kind == QEvent.Type.Polish:
                    obj.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
                else:
                    float_everywhere(int(obj.winId()))
            return False
    app._mac_floating = Floating(app)
    app.installEventFilter(app._mac_floating)


def open_privacy(page: str = "Privacy_Accessibility") -> None:
    os.spawnlp(os.P_NOWAIT, "open", "open", f"x-apple.systempreferences:com.apple.preference.security?{page}")
