"""Debug d'une étape de navigation : reproduit la vue montrée au cerveau et sa réponse."""
import json
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

CFG = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))

import actions  # noqa: E402
import screen  # noqa: E402
import win32gui  # noqa: E402
from agent import Agent, LlamaServer  # noqa: E402


def main():
    LlamaServer(CFG).demarrer()
    agent = Agent(CFG)
    screen._embedder()(["ListItem Système"])  # MiniLM chargé
    actions._ouvrir_chemin("ms-settings:")
    hs = []
    t0 = time.time()
    while time.time() - t0 < 8 and not hs:
        hs = actions._hwnds_de_process("SystemSettings.exe")
        time.sleep(0.3)
    time.sleep(1.5)
    hwnd = hs[0]
    try:
        but = "aller dans la section Système"
        obs = screen.observer(hwnd)
        t = time.perf_counter()
        vue = obs.texte(max_lignes=agent.max_lignes, but=but)
        print(f"(tri {1000*(time.perf_counter()-t):.0f} ms)\n--- VUE 1 ---\n{vue}\n")
        d = agent.naviguer(but, [], vue)
        print("RÉPONSE 1 :", agent.brut)
        el = obs.element((d or {}).get("n", 0))
        print("clic :", actions.cliquer_element(el, obs))
        time.sleep(1.2)
        obs = screen.observer(hwnd)
        t = time.perf_counter()
        vue = obs.texte(max_lignes=agent.max_lignes, but=but)
        print(f"\n(tri {1000*(time.perf_counter()-t):.0f} ms) actifs : {[e.name for e in obs.elements if e.actif]}")
        print(f"--- VUE 2 ---\n{vue}\n")
        fait = [f"clic sur « {el.name[:40]} »"]
        d = agent.naviguer(but, fait, vue)
        print("RÉPONSE 2 :", agent.brut)
        print("--- VUE 2 SANS TRI (tout) ---")
        print(obs.texte(max_lignes=60))
        d = agent.naviguer(but, fait, obs.texte(max_lignes=60))
        print("RÉPONSE 2bis :", agent.brut)
    finally:
        win32gui.PostMessage(hwnd, 0x0010, 0, 0)
        time.sleep(0.6)


if __name__ == "__main__":
    main()
