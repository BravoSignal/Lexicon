"""Windows access: focused text box, word positions, typing and window styles."""

from __future__ import annotations

import ctypes
import os
import threading
import time
from ctypes import wintypes

import comtypes.client

from .core import normalize

comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as uia  # noqa: E402

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

_START, _END, _CHARACTER = 0, 1, 0


def make_dpi_aware() -> None:
    """Use real pixels, as UI Automation does."""
    ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)


def process_name(pid: int) -> str:
    handle = kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return ""
    try:
        buffer = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buffer))
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return ""
        return os.path.basename(buffer.value)
    finally:
        kernel32.CloseHandle(handle)


def foreground_process_name() -> str:
    """Program of the active window, also for web views running inside it."""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
    return process_name(pid.value)


class TextBox:
    """The focused text box."""

    def __init__(self, element, pattern):
        self.element = element
        self.pattern = pattern
        self.pid = element.CurrentProcessId
        self.identity = tuple(element.GetRuntimeId())

    def text(self, limit: int) -> str:
        return normalize(self.pattern.DocumentRange.GetText(limit + 1) or "")

    def bounds(self) -> tuple[int, int, int, int]:
        rect = self.element.CurrentBoundingRectangle
        return rect.left, rect.top, rect.right, rect.bottom

    def find(self, text: str, offset: int, length: int):
        """Return the range for a span, or None if Windows counts differently."""
        wanted = text[offset : offset + length]
        document = self.pattern.DocumentRange
        # A line break is one or two characters depending on the program.
        for shift in (0, text.count("\n", 0, offset)):
            span = document.Clone()
            span.MoveEndpointByRange(_END, document, _START)
            span.MoveEndpointByUnit(_END, _CHARACTER, offset + shift)
            span.MoveEndpointByRange(_START, span, _END)
            span.MoveEndpointByUnit(_END, _CHARACTER, length)
            if normalize(span.GetText(-1) or "") == wanted:
                return span
        return None

    def rectangles(self, span) -> list[tuple[float, float, float, float]]:
        values = span.GetBoundingRectangles() or ()
        return [tuple(values[i : i + 4]) for i in range(0, len(values) - 3, 4)]

    def selection(self) -> str:
        ranges = self.pattern.GetSelection()
        if not ranges or not ranges.Length:
            return ""
        return normalize(ranges.GetElement(0).GetText(-1) or "")


class Desktop:
    def __init__(self):
        self.automation = comtypes.client.CreateObject(
            uia.CUIAutomation, interface=uia.IUIAutomation
        )

    def focused_text_box(self) -> TextBox | None:
        """None for password fields and for anything without readable text."""
        try:
            element = self.automation.GetFocusedElement()
            if element is None or element.CurrentIsPassword:
                return None
            if element.CurrentControlType not in (
                uia.UIA_EditControlTypeId,
                uia.UIA_DocumentControlTypeId,
            ):
                return None
            raw = element.GetCurrentPattern(uia.UIA_TextPatternId)
            if not raw:
                return None
            value = element.GetCurrentPattern(uia.UIA_ValuePatternId)
            if value and value.QueryInterface(uia.IUIAutomationValuePattern).CurrentIsReadOnly:
                return None
            return TextBox(element, raw.QueryInterface(uia.IUIAutomationTextPattern))
        except (OSError, ValueError, comtypes.COMError):
            return None


class _KeyboardInput(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _MouseInput(ctypes.Structure):
    # Only here so the union has the size Windows expects.
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _InputUnion(ctypes.Union):
    _fields_ = [("ki", _KeyboardInput), ("mi", _MouseInput)]


class _Input(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _InputUnion)]


def type_text(text: str) -> None:
    """Type over the current selection, independent of the keyboard layout."""
    data = text.encode("utf-16-le")
    # The Windows 11 Notepad garbles keys that arrive faster than about 30 ms.
    for i in range(0, len(data), 2):
        unit = int.from_bytes(data[i : i + 2], "little")
        for flags in (0x0004, 0x0004 | 0x0002):
            event = _Input(type=1, ki=_KeyboardInput(0, unit, flags, 0, 0))
            user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(_Input))
            time.sleep(0.02)


def style_window(window_id: int, click_through: bool) -> None:
    """Never take the focus; optionally let clicks pass through."""
    handle = user32.GetParent(window_id) or window_id
    style = user32.GetWindowLongW(handle, -20)
    style |= 0x08000000 | 0x00000080  # no activate, tool window
    if click_through:
        style |= 0x00080000 | 0x00000020  # layered, transparent
    user32.SetWindowLongW(handle, -20, style)


def dpi_scale() -> float:
    return user32.GetDpiForSystem() / 96


def round_corners(window_id: int) -> None:
    """Smooth rounded corners and a shadow, on Windows 11."""
    handle = user32.GetParent(window_id) or window_id
    value = ctypes.c_int(2)  # DWMWCP_ROUND
    ctypes.WinDLL("dwmapi").DwmSetWindowAttribute(
        handle, 33, ctypes.byref(value), ctypes.sizeof(value)
    )


def show_window(window_id: int, visible: bool) -> None:
    """Show or hide without activating."""
    handle = user32.GetParent(window_id) or window_id
    user32.ShowWindow(handle, 8 if visible else 0)  # SW_SHOWNA, SW_HIDE


def listen_hotkey(pressed: threading.Event) -> None:
    """Ctrl+Alt+K corrects the selected text.

    Runs in its own thread, because the Tk loop would swallow the message.
    """

    def loop():
        if not user32.RegisterHotKey(None, 1, 0x0001 | 0x0002 | 0x4000, ord("K")):
            print("Strg+Alt+K is already in use.")
            return
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == 0x0312:
                pressed.set()

    threading.Thread(target=loop, daemon=True).start()


def hotkey_released() -> bool:
    return not any(user32.GetAsyncKeyState(key) & 0x8000 for key in (0x11, 0x12, ord("K")))


def virtual_screen() -> tuple[int, int, int, int]:
    """Left, top, width and height across all monitors."""
    return tuple(user32.GetSystemMetrics(index) for index in (76, 77, 78, 79))
