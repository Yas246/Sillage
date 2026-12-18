"""Test réel : lancer le Bloc-notes, puis maximiser/minimiser/fermer PAR NOM
sans qu'il soit au premier plan (notre terminal/console reste au premier plan)."""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import actions

def fenetre_existe(exe: str) -> bool:
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         f"if (Get-Process -Name '{exe}' -ErrorAction SilentlyContinue) {{ 'oui' }} else {{ 'non' }}"],
        capture_output=True, text=True)
    return "oui" in r.stdout

# garde du 19/12 : ce test OUvre le Bloc-notes (et donc la session d'onglets de
# l'utilisateur) : interdit tant qu'un notepad.exe tourne déjà
if actions._hwnds_de_process("Notepad.exe"):
    import sys
    print("ARRÊT : le Bloc-notes de l'utilisateur est ouvert (onglets non enregistrés "
          "possibles). Ce test ne doit pas être lancé tant que cette session existe.")
    sys.exit(1)

# 1) lancer le bloc-notes via le lanceur
print(actions.ouvrir_app("bloc-notes"))
time.sleep(4)
print("notepad lancé :", fenetre_existe("Notepad"))

# 2) maximiser PAR NOM, terminal au premier plan (on re-focus la console ici)
import win32gui
win32gui.SetForegroundWindow(win32gui.GetForegroundWindow())  # no-op garde le focus courant
print("maximise :", actions.gerer_fenetre("maximize", "bloc-notes"))
time.sleep(1)
print("minimise :", actions.gerer_fenetre("minimize", "bloc-notes"))
time.sleep(1)

# 3) restaurer pour fermer proprement
print("restore :", actions.gerer_fenetre("restore", "bloc-notes"))
time.sleep(1)
print("close par nom :", actions.gerer_fenetre("close", "bloc-notes"))
time.sleep(2)
print("notepad encore là :", fenetre_existe("Notepad"))
