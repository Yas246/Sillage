"""Sondage : le Windows « Background Activity Moderator » (BAM) note, dans le
registre, l'heure du DERNIER lancement de chaque exécutable. On y cherche les
désinstalleurs (uninstall.exe, Au_.exe de NSIS…) pour savoir avec certitude si
un désinstalleur a été lancé, et quand.

Usage : python scripts/sonde_bam.py [mot]     (mot : filtre sur le chemin, ex. vlc)
"""
import datetime
import sys
import winreg

CHEMIN = r"SYSTEM\CurrentControlSet\Services\bam\State\UserSettings"


def parcourir(racine, chemin, mot, sorties):
    try:
        k = winreg.OpenKey(racine, chemin, 0, winreg.KEY_READ)
    except OSError:
        return
    try:
        i = 0
        while True:
            try:
                nom, val, _ = winreg.EnumValue(k, i)
                i += 1
            except OSError:
                break
            bas = nom.lower()
            if (not mot or mot in bas) and ("uninstall" in bas or "au_.exe" in bas or "un_.exe" in bas or mot):
                try:
                    ft = int.from_bytes(val[:8], "little")
                    t = datetime.datetime(1601, 1, 1) + datetime.timedelta(microseconds=ft // 10)
                    sorties.append((t, nom[-90:]))
                except Exception:
                    pass
        sous, j = [], 0
        while True:
            try:
                sous.append(winreg.EnumKey(k, j))
                j += 1
            except OSError:
                break
        for s in sous:
            parcourir(racine, chemin + "\\" + s, mot, sorties)
    finally:
        k.Close()


def main():
    mot = (sys.argv[1] if len(sys.argv) > 1 else "").lower()
    sorties = []
    parcourir(winreg.HKEY_LOCAL_MACHINE, CHEMIN, mot, sorties)
    for t, nom in sorted(sorties)[-25:]:
        print((t + datetime.timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S"), "|", nom)
    print(f"({len(sorties)} entrées)")


if __name__ == "__main__":
    main()
