"""Text injection into the focused window.

Two delivery methods, chosen by config `delivery_method`:
  - "clipboard": set clipboard text, send Ctrl+V, restore previous clipboard.
  - "sendinput": type the text directly via ctypes SendInput with
    KEYEVENTF_UNICODE (works in apps that block paste; slower for long text).
"""

import ctypes
import struct
import time
from ctypes import wintypes

# --- SendInput KEYEVENTF_UNICODE plumbing -----------------------------------

KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_KEYUP = 0x0002
INPUT_KEYBOARD = 1

ULONG_PTR = ctypes.POINTER(ctypes.c_ulong)


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUTUNION)]


def _utf16_units(text: str) -> list[int]:
    """Text as UTF-16 code units. Characters above the BMP (emoji, some CJK
    extensions) become a surrogate pair — two 16-bit units — which is exactly
    what SendInput's 16-bit wScan field expects."""
    data = text.encode("utf-16-le")
    return list(struct.unpack(f"<{len(data) // 2}H", data))


def _unicode_key_events(text: str) -> list:
    events = []
    for unit in _utf16_units(text):
        for flags in (KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP):
            inp = INPUT()
            inp.type = INPUT_KEYBOARD
            inp.union.ki = KEYBDINPUT(0, unit, flags, 0, None)
            events.append(inp)
    return events


def inject_sendinput(text: str) -> None:
    """Type `text` into the focused window via SendInput KEYEVENTF_UNICODE."""
    events = _unicode_key_events(text)
    n = len(events)
    array = (INPUT * n)(*events)
    sent = ctypes.windll.user32.SendInput(n, array, ctypes.sizeof(INPUT))
    if sent != n:
        raise OSError(f"SendInput injected {sent}/{n} events")


# --- Clipboard + Ctrl+V ------------------------------------------------------

def _open_clipboard(win32clipboard, attempts: int = 10) -> None:
    """Open the clipboard, retrying briefly: another app (a clipboard manager,
    Office) may hold it open for a few milliseconds."""
    last: Exception | None = None
    for _ in range(attempts):
        try:
            win32clipboard.OpenClipboard()
            return
        except Exception as exc:  # pywintypes.error while another app holds it
            last = exc
            time.sleep(0.02)
    raise OSError(f"clipboard busy after {attempts} attempts") from last


def inject_clipboard(text: str) -> None:
    """Paste `text` at the cursor via the clipboard, restoring what was there.

    Note: only the previous *text* (CF_UNICODETEXT) is restored. Non-text
    clipboard contents (images, copied files) are lost — a Windows limitation
    of the empty/set/restore dance. Use ``delivery_method = "sendinput"`` to
    avoid touching the clipboard entirely.
    """
    import win32clipboard
    import win32con

    _open_clipboard(win32clipboard)
    try:
        previous = None
        if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
            previous = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardText(text, win32con.CF_UNICODETEXT)
    finally:
        win32clipboard.CloseClipboard()

    _press_ctrl_v()
    time.sleep(0.15)  # let the focused app read the clipboard before restoring

    if previous is not None:
        _open_clipboard(win32clipboard)
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardText(previous, win32con.CF_UNICODETEXT)
        finally:
            win32clipboard.CloseClipboard()


def _press_ctrl_v() -> None:
    import win32api
    import win32con

    win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
    win32api.keybd_event(ord("V"), 0, 0, 0)
    win32api.keybd_event(ord("V"), 0, win32con.KEYEVENTF_KEYUP, 0)
    win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)


# --- Dispatcher ---------------------------------------------------------------

def inject_text(text: str, delivery_method: str) -> str:
    """Inject text via the configured method. Returns the method used."""
    if not text:
        return "none"
    if delivery_method == "sendinput":
        inject_sendinput(text)
        return "sendinput"
    if delivery_method == "clipboard":
        inject_clipboard(text)
        return "clipboard"
    raise ValueError(f"Unknown delivery_method: {delivery_method!r}")
