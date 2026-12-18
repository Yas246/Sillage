"""Test du gestionnaire des tâches avec le chemin plein."""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import actions

m = actions.ouvrir_app("gestionnaire des tâches")
print("retour :", m)
time.sleep(5)
r = subprocess.run(
    ["powershell", "-NoProfile", "-Command",
     "if (Get-Process -Name taskmgr -ErrorAction SilentlyContinue) { 'lance' } else { 'absent' }"],
    capture_output=True, text=True,
)
print("taskmgr :", r.stdout.strip())
subprocess.run(["powershell", "-NoProfile", "-Command",
                "Stop-Process -Name taskmgr -Force -ErrorAction SilentlyContinue"])
