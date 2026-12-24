"""Windows only: put the two StarCraft II windows of a Human vs Bot game side by side, or keep the human's full screen in front.

Ported from the PowerShell script verified on Noah's laptop. SC2 clamps its client area to at
least 1024x819 and keeps that aspect ratio, so on a 1920x1080 screen the best fit is the left
client at x=-32 and the right one at x=960, both centred vertically. SC2 resizes itself while
it loads, so the layout is re-applied for about 75 seconds. The first SC2 process started is
the human's ("Challenger"), the second is the bot's. A StarCraft II that was open before is left alone.

When the human plays on the full screen, nothing is moved. The bot's window opens last and comes to the front while it loads:
whenever it is the active one in that time, the human's game gets its place back.
"""

from __future__ import annotations

import sys
import threading
import time

MIN_CLIENT_W, MIN_CLIENT_H = 1024, 819


def start(duration: float = 75.0, full_screen: bool = False) -> threading.Thread | None:
    """Start the layout thread. Does nothing outside Windows. full_screen: the human's game fills the screen."""
    if sys.platform != "win32":
        return None
    t = threading.Thread(target=_run, args=(duration, time.time(), full_screen), name="sc2-window-layout", daemon=True)
    t.start()
    return t


def _run(duration: float, since: float, full_screen: bool) -> None:
    try:
        arrange(duration, since, full_screen)
    except Exception as e:  # never break the game because of window cosmetics
        print(f"(window layout skipped: {e})")


def filetime(seconds: float) -> int:
    """time.time() in the unit Windows notes the start of a program in: 100 ns since 1601."""
    return int((seconds + 11_644_473_600) * 10_000_000)


def arrange(duration: float, since: float = 0.0, full_screen: bool = False) -> None:
    """Keep the windows of the two games started after `since` (time.time()) side by side for some seconds, or the human's in front."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    # Handles are pointer-sized; the ctypes default (32-bit int) would truncate them.
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.c_void_p]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.c_void_p]
    user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.c_void_p]
    user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.c_void_p]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]

    # Per-monitor-v2 DPI awareness for this thread, so coordinates are real pixels.
    try:
        user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        pass

    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", wintypes.DWORD)]

    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    SWP_NOZORDER, SWP_NOACTIVATE = 0x0004, 0x0010
    SW_RESTORE = 9

    def process_info(pid: int) -> tuple[str, int] | None:
        h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return None
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if not kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return None
            created, exited, kern, user = (wintypes.FILETIME() for _ in range(4))
            kernel32.GetProcessTimes(h, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(kern), ctypes.byref(user))
            start_time = (created.dwHighDateTime << 32) | created.dwLowDateTime
            return buf.value, start_time
        finally:
            kernel32.CloseHandle(h)

    EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def sc2_windows() -> list[int]:
        found: list[tuple[int, int]] = []

        def cb(hwnd, _):
            if not user32.IsWindowVisible(hwnd):
                return True
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            info = process_info(pid.value)
            # Windows' clock for this runs up to 16 ms late.
            if info and info[0].lower().endswith("sc2_x64.exe") and info[1] >= filetime(since - 1):
                found.append((info[1], hwnd))
            return True

        user32.EnumWindows(EnumProc(cb), 0)
        found.sort()  # by process start time: the human's client starts first
        return [h for _, h in found]

    # Work area of the monitor the first window is on (primary if unknown).
    def work_area(hwnd: int) -> RECT:
        mon = user32.MonitorFromWindow(hwnd, 1)  # MONITOR_DEFAULTTOPRIMARY
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        user32.GetMonitorInfoW(mon, ctypes.byref(mi))
        return mi.rcWork

    def place(hwnd: int, cx: int, cy: int, cw: int, ch: int) -> None:
        """Move the window so its *client area* lands at (cx, cy) with size (cw, ch)."""
        user32.ShowWindow(hwnd, SW_RESTORE)
        wr, cr = RECT(), RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(wr))
        user32.GetClientRect(hwnd, ctypes.byref(cr))
        origin = POINT(0, 0)
        user32.ClientToScreen(hwnd, ctypes.byref(origin))
        left_border = origin.x - wr.left
        top_border = origin.y - wr.top
        extra_w = (wr.right - wr.left) - (cr.right - cr.left)
        extra_h = (wr.bottom - wr.top) - (cr.bottom - cr.top)
        user32.SetWindowPos(hwnd, None, cx - left_border, cy - top_border, cw + extra_w, ch + extra_h,
                            SWP_NOZORDER | SWP_NOACTIVATE)

    def to_front(hwnd: int) -> None:
        VK_MENU, KEYEVENTF_KEYUP = 0x12, 0x0002
        # A tap of Alt lets this process move the foreground window.
        user32.keybd_event(VK_MENU, 0, 0, 0)
        user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
        if user32.IsIconic(hwnd):      # a full screen game hides when another window becomes active
            user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetForegroundWindow(hwnd)

    deadline = time.time() + duration
    wins: list[int] = []
    while time.time() < deadline:
        wins = sc2_windows()
        if len(wins) >= 2:
            human, bot = wins[0], wins[1]
            if full_screen:
                if user32.GetForegroundWindow() == bot:
                    to_front(human)
            else:
                wa = work_area(human)
                work_w, work_h = wa.right - wa.left, wa.bottom - wa.top
                half = work_w // 2
                cw = max(MIN_CLIENT_W, half)
                ch = max(MIN_CLIENT_H, cw * MIN_CLIENT_H // MIN_CLIENT_W)
                y = wa.top + (work_h - ch) // 2
                place(human, wa.left + (half - cw) // 2, y, cw, ch)
                place(bot, wa.left + half, y, cw, ch)
        time.sleep(0.5)

    if len(wins) >= 2 and not full_screen:
        human, bot = wins[0], wins[1]
        to_front(bot)
        time.sleep(0.2)
        to_front(human)
