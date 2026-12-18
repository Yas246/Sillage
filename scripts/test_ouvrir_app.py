"""Test réel du lanceur : ouvre OBS / gestionnaire des tâches / Paramètres,
vérifie qu'un process apparaît, puis referme."""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import actions

ESSAIS = [
    ("obs", "obs64"),
    ("gestionnaire des tâches", "taskmgr"),
    ("paramètres windows", "SystemSettings"),
]

for nom, processus in ESSAIS:
    message = actions.ouvrir_app(nom)
    time.sleep(5)
    etat = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         f"if (Get-Process -Name '{processus}' -ErrorAction SilentlyContinue) {{ 'lance' }} else {{ 'absent' }}"],
        capture_output=True, text=True,
    ).stdout.strip()
    print(f"{nom:28s} -> {message} | process {processus} : {etat}")
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"Stop-Process -Name '{processus}' -Force -ErrorAction SilentlyContinue"])
    time.sleep(1)
