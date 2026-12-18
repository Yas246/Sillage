"""Debug UIA : compare descendants() et BFS element_info sur une fenêtre par titre."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import win32gui
from pywinauto import Desktop

morceau = sys.argv[1] if len(sys.argv) > 1 else "Téléchargements"
trouve = []


def cb(h, _):
    t = win32gui.GetWindowText(h)
    if morceau.lower() in t.lower() and win32gui.IsWindowVisible(h):
        trouve.append(h)


win32gui.EnumWindows(cb, None)
if not trouve:
    print("fenêtre introuvable")
    sys.exit(1)
hwnd = trouve[0]
print("hwnd:", hwnd, "|", win32gui.GetWindowText(hwnd)[:60])

fen = Desktop(backend="uia").window(handle=hwnd)
try:
    w = fen.wrapper_object()
    print("wrapper OK:", w.window_text()[:60], "| classe:", w.class_name())
except Exception as e:
    print("wrapper échec:", repr(e))
    sys.exit(1)

try:
    desc = w.descendants()
    print("descendants():", len(desc))
    for c in desc[:25]:
        try:
            print("   ", c.element_info.control_type, "|", (c.element_info.name or "")[:50])
        except Exception as e2:
            print("    err:", repr(e2))
except Exception as e:
    print("descendants échec:", repr(e))

info = fen.element_info
try:
    enfants = info.children
    print("root children:", len(enfants))
except Exception as e:
    print("root children échec:", repr(e))
