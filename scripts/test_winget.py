"""Le parseur de `winget list` et le déroulé de désinstallation, HORS LIGNE
(aucun winget appelé : `_winget` est remplacé par des sorties figées, dont les
cas réels qui ont posé problème : colonne « Disponible », noms tronqués,
en-têtes localisés). Sans modèle, sans fenêtre.

Usage : python scripts/test_winget.py [--reel]
  --reel : ajoute la résolution RÉELLE de VLC (lecture seule, rien ne part).
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import actions  # noqa: E402

EN_TÊTE = ("Nom                  ID                  Version  Disponible  Source\n"
           "---------------------------------------------------------------------\n")
CAS_LISTE = {
    # les colonnes attendues, un seul paquet
    "vlc simple": "Nom            ID             Version  Source\n-----\n"
                  "VLC media player VideoLAN.VLC 3.0.24  winget\n",
    # la colonne « Disponible » en plus (le cas qui cassait la première regex :
    # la ligne ne se terminait pas par la version)
    "vlc avec disponible": EN_TÊTE + "VLC media player VideoLAN.VLC 3.0.20 3.0.21 winget\n",
    # nom tronqué par winget (« … ») : le nom reste utilisable pour le compte
    "nom tronqué": EN_TÊTE + "7-Zip 26.00 (x6… 7Zip.7Zip 26.00 winget\n",
    # deux paquets au même nom : ambigu
    "ambigu": EN_TÊTE + "Terminal Windows Microsoft.WindowsTerminal 1.19 1.21 winget\n"
                        "Terminal Preview Microsoft.WindowsTerminal.Preview 1.20 winget\n",
    # en-tête français, aucun paquet trouvé
    "aucun": "Nom            ID             Version  Disponible  Source\n"
             "-------------------------------------------------------------------\n"
             "Aucune application installée trouvée qui remplit les critères.\n",
    # version sans numéro (« Unknown ») : la ligne est sautée sans casser le reste
    "version inconnue": EN_TÊTE + "App bizarre Corp.Example Unknown winget\n"
                                  "VLC media player VideoLAN.VLC 3.0.24  winget\n",
}


def main():
    bons = 0
    cas = []

    def ajoute(nom, attendu, nom_recherché):
        nonlocal bons
        original = actions._winget
        actions._winget = lambda a, timeout=180: (0, CAS_LISTE[nom])
        try:
            obtenu = actions.id_winget(nom_recherché)
        finally:
            actions._winget = original
        ok = obtenu == attendu
        bons += ok
        print(f"{'OK     ' if ok else 'ÉCHEC  '} | {nom:22} -> {obtenu!r} (attendu {attendu!r})")
        cas.append(ok)

    ajoute("vlc simple", "VideoLAN.VLC", "VLC")
    ajoute("vlc avec disponible", "VideoLAN.VLC", "VLC")
    ajoute("nom tronqué", "7Zip.7Zip", "7-Zip")
    ajoute("ambigu", "ambigu", "terminal")
    ajoute("aucun", "", "inconnue")
    ajoute("version inconnue", "VideoLAN.VLC", "VLC")

    # présence PAR ID (la vérification d'une désinstallation) : la ligne à
    # « Disponible » doit être vue aussi
    original = actions._winget
    actions._winget = lambda a, timeout=180: (0, CAS_LISTE["vlc avec disponible"])
    try:
        présent = actions.id_present("VideoLAN.VLC")
        absent = actions.id_present("Corp.Absent")
    finally:
        actions._winget = original
    ok = présent and not absent
    bons += ok
    cas.append(ok)
    print(f"{'OK     ' if ok else 'ÉCHEC  '} | id_present            -> présent={présent}, absent={absent}")

    # ambiguïté = QUESTION sans secours ; échec winget = arrêt SANS secours ;
    # refus de confirmation = arrêt sans rien tenter d'autre
    original_conf = actions.DEMANDER_CONFIRMATION
    original_winget = actions._winget
    état = {"échec": False, "confirme": True}

    def faux(args, timeout=600):
        if "uninstall" in args:
            return (1601, "0x8a15002b : cancelled by the user") if état["échec"] else (0, "")
        if "--id" in args:
            return 0, CAS_LISTE["vlc simple"]
        if "terminal" in args:
            return 0, CAS_LISTE["ambigu"]
        return 0, CAS_LISTE["vlc simple"]

    actions._winget = faux
    actions.DEMANDER_CONFIRMATION = lambda _: état["confirme"]
    try:
        ok_a, msg_a, secours_a = actions.desinstaller("terminal")
        état["échec"] = True
        ok_e, msg_e, secours_e = actions.desinstaller("vlc")
        état["confirme"] = False
        ok_r, msg_r, secours_r = actions.desinstaller("vlc")
    finally:
        actions.DEMANDER_CONFIRMATION = original_conf
        actions._winget = original_winget
    ok = (not ok_a and not secours_a and "précise" in msg_a
          and not ok_e and not secours_e
          and not ok_r and not secours_r and "confirmation" in msg_r)
    bons += ok
    cas.append(ok)
    print(f"{'OK     ' if ok else 'ÉCHEC  '} | déroulé sans secours  -> ambigu: secours={secours_a}, "
          f"échec: secours={secours_e}, refus: secours={secours_r}")

    if "--reel" in sys.argv:
        réel = actions.id_winget("VLC")
        print(f"réel (lecture seule)  : id_winget('VLC') -> {réel!r}")
        cas.append(réel == "VideoLAN.VLC")
        bons += bool(réel == "VideoLAN.VLC")

    print(f"\n{bons}/{len(cas)} contrôles winget bons")
    return 0 if bons == len(cas) else 1


if __name__ == "__main__":
    sys.exit(main())
