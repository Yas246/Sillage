# ZeDriver

[English](README.md) · **Français**

**Dis-le, ton ordi le fait.** ZeDriver ouvre tes apps, clique et écrit à ta place. Il te demande avant d'envoyer, de payer, de publier ou de supprimer. Gratuit, et sans compte.

Site et téléchargement : https://zedriver.zecreator.com

| Dossier | Ce que c'est |
|---|---|
| `blood/` | L'app ZeDriver pour Mac et Windows, écrite en [Blood](https://blood-lang.org) 0.0.24 |
| `website/` | Le site (Astro) |

Construire l'app Mac (puce Apple, Xcode et CMake) : `cd blood && ./bundle.sh`. L'app Windows est construite par `.github/workflows/windows.yml`. Les règles du projet sont dans [AGENTS.md](AGENTS.md).

## Vie privée

Ta voix, tes messages et ton écran restent sur ton ordinateur, sauf si tu choisis un autre assistant. ZeDriver compte ses utilisateurs, sans savoir qui ils sont, et tu peux refuser. Le détail est dans la [politique de confidentialité](PRIVACY.md) (en anglais).

## Signature du code

Sur Mac, l'app est signée et approuvée par Apple. Sur Windows, elle ne l'est pas encore : la demande à SignPath Foundation est envoyée. Le détail est dans le [README anglais](README.md#code-signing-policy).

## Licence

MIT, voir [LICENSE](LICENSE).
