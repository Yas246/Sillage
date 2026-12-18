"""Helpers Win32 sans dépendances lourdes : nom de process d'une fenêtre."""
import ctypes
import ctypes.wintypes as wt


def get_process_name(hwnd: int) -> str:
    pid = wt.DWORD(0)
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return "?"
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = wt.DWORD(512)
        if ctypes.windll.kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            exe = buf.value.replace("\\", "/").split("/")[-1]
            return exe
        return "?"
    finally:
        ctypes.windll.kernel32.CloseHandle(h)
