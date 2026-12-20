"""Aperçus de la capsule hors de l'application : chaque état est rendu par un navigateur
en mode sans fenêtre à partir de l'interface compilée (`npm run build`), puis coupé à la
hauteur exacte de la carte. Sert à juger le design sans reconstruire l'application.

Usage : python sillage/scripts/apercu_capsule.py
Sortie : sillage/sorties/captures/aperçu-capsule-sombre.png et -clair.png
"""
import functools
import http.server
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from pathlib import Path

from PIL import Image

RACINE = Path(__file__).resolve().parent.parent
BUILD = RACINE / "build"
SORTIE = RACINE / "sorties" / "captures"
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
FOND = (90, 95, 102)
LARGEUR = 400        # largeur de la carte, en pixels logiciels
FENETRE = 600        # largeur de la fenêtre du navigateur d'aperçu

ETATS = [
    ("ecoute", "Écoute", {"etat": "ecoute"}),
    ("ecoute-apercu", "Écoute, aperçu en direct", {"etat": "ecoute", "apercu": "ouvre les para…"}),
    ("transcription", "Transcription", {"etat": "transcription", "transcription": "Ouvre les paramètres et va dans la section système", "accord": 0.92}),
    ("reflexion", "Réflexion", {"etat": "reflexion", "transcription": "Ouvre les paramètres et va dans la section système", "accord": 0.92}),
    ("execution", "Exécution, intention et plan", {
        "etat": "execution",
        "transcription": "Ouvre les paramètres et va dans la section système",
        "accord": 0.92,
        "intention": "Ouvrir les Paramètres, Système.",
        "etapes": "Ouvrir Paramètres~ok|Aller dans la section Système~cours|Vérifier que la page Système est affichée~att",
    }),
    ("dire", "Résultat annoncé", {
        "etat": "execution",
        "transcription": "Ouvre les paramètres et va dans la section système",
        "accord": 0.92,
        "intention": "Ouvrir les Paramètres, Système.",
        "etapes": "Ouvrir Paramètres~ok|Aller dans la section Système~ok",
        "dire": "La section Système des Paramètres est ouverte.",
        "mesures": "1.33,2.55,9.66",
    }),
    ("texte", "Commande tapée (sans transcription)", {"etat": "reflexion", "mesures": "0,2.55,0"}),
    ("confirmation", "Confirmation", {"etat": "confirmation", "transcription": "arrête-toi", "confirmation": "arrêter Sillage ?", "delai": 15, "reste": 13}),
    ("erreur", "Erreur", {"etat": "erreur", "transcription": "allume la lumière du jardin", "erreur": "Action inconnue : « lumière du jardin »"}),
]


class Silencieux(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def servir():
    gestionnaire = functools.partial(Silencieux, directory=str(BUILD))
    serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), gestionnaire)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    return serveur


def capturer(url: str, chemin: Path, profil: Path):
    subprocess.run([
        str(CHROME), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
        "--no-default-browser-check", f"--user-data-dir={profil}", "--force-device-scale-factor=2",
        # Chrome n'ouvre pas une fenêtre de moins de 500 px : on cadre large et l'on rogne
        f"--window-size={FENETRE},460", f"--screenshot={chemin}", url,
    ], capture_output=True, timeout=60)
    img = Image.open(chemin).convert("RGB").crop((0, 0, LARGEUR * 2, 920))
    px = img.load()
    bas = img.height
    for y in range(img.height):
        if all(px[x, y] == FOND for x in range(0, img.width, 2)):
            bas = y
            break
    return img.crop((0, 0, img.width, min(bas + 6, img.height)))


def main():
    if not (BUILD / "index.html").is_file():
        print("ERREUR : interface non compilée (npm run build dans sillage/)")
        return 1
    if not CHROME.is_file():
        print(f"ERREUR : {CHROME} introuvable")
        return 1
    SORTIE.mkdir(parents=True, exist_ok=True)
    serveur = servir()
    port = serveur.server_address[1]
    planches = []
    with tempfile.TemporaryDirectory(prefix="sillage-apercu-") as profil:
        brut = Path(profil) / "capture.png"
        for theme in ("sombre", "clair"):
            vignettes = []
            for cle, titre, parametres in ETATS:
                ancre = urllib.parse.urlencode({**parametres, "theme": "dark" if theme == "sombre" else "light"})
                # la racine, pas /index.html : le routeur de SvelteKit ne connaît que les chemins de l'application
                url = f"http://127.0.0.1:{port}/?fenetre=capsule#{ancre}"
                vignettes.append((titre, capturer(url, brut, Path(profil))))
            marge, police = 16, 15
            hauteur = sum(img.height + police + 14 for _, img in vignettes) + marge
            largeur = LARGEUR * 2 + 3 * marge + 300
            planche = Image.new("RGB", (largeur, hauteur), FOND)
            y = marge
            for titre, img in vignettes:
                planche.paste(img, (marge, y + police + 6))
                y += img.height + police + 14
            chemin = SORTIE / f"aperçu-capsule-{theme}.png"
            planche.save(chemin)
            planches.append(chemin)
            print(f"planche : {chemin} ({planche.width}x{planche.height})")
    serveur.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
