"""Liste les fenêtres visibles avec un titre (debug UIA)."""
import win32gui

fenetres = []


def cb(h, _):
    if win32gui.IsWindowVisible(h):
        t = win32gui.GetWindowText(h)
        if t:
            fenetres.append((h, t))


win32gui.EnumWindows(cb, None)
for h, t in fenetres[:20]:
    print(h, "|", t[:80])
