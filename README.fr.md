# ZeDriver

[English](README.md) · **Français**

**Dis-le, ton ordi le fait.** ZeDriver ouvre tes apps, clique et écrit à ta place. Il te demande avant d'envoyer, de payer, de publier ou de supprimer. Gratuit, et sans compte.

Site et téléchargement : https://zedriver.zecreator.com

| Dossier | Ce que c'est |
|---|---|
| `blood/` | L'app ZeDriver pour Mac et Windows, écrite en [Blood](https://blood-lang.org) 0.0.24 |
| `website/` | Le site (Astro) |
| `sillage/`, `src/`, `scripts/`, `tests/` | Sillage, l'agent Windows en Rust, décrit plus bas |

Construire l'app Mac (puce Apple, Xcode et CMake) : `cd blood && ./bundle.sh`. L'app Windows est construite par `.github/workflows/windows.yml`. Les règles du projet sont dans [AGENTS.md](AGENTS.md).

---

# Sillage

**Parle à ton PC. Il agit.**

Sillage est un agent vocal pour Windows, en français, qui tourne **entièrement sur ta machine** : pas de cloud, pas d'abonnement, une carte graphique de 4 Go suffit. Tu dis « baisse la luminosité », « ouvre les paramètres et va dans la section système » ou « désinstalle VLC » : il comprend, il agit, et il vérifie avant de te dire que c'est fait.

L'idée est celle de Skydive d'OpenAI (contrôler son ordinateur à la voix), refaite en local. Sillage n'est pas affilié à OpenAI.

![Fenêtre principale de Sillage](docs/captures/accueil.png)

| La capsule montre le plan et coche chaque étape vérifiée | Les actions sensibles attendent ta confirmation |
|---|---|
| ![Capsule : plan en cours d'exécution](docs/captures/capsule-plan.png) | ![Capsule : confirmation demandée](docs/captures/capsule-confirmation.png) |

## Ce que tu peux lui dire

- « Baisse la luminosité au minimum », « Active le mode sombre », « Coupe le son »
- « Ouvre les paramètres et va dans la section système »
- « Désinstalle VLC » (confirmation demandée)
- « Ouvre le bloc-notes et note-moi ceci : … »
- « Je veux écouter Non-Stop de Drake », « Chanson suivante »
- « Agrandis Edge », « Mets-moi sur le bureau », « Ouvre OBS »

Les fautes de la transcription et les reformulations sont comprises par le sens : il n'y a pas de liste de mots-clés.

## Ce qui tourne

| Brique | Choix |
|---|---|
| Application | Rust + Tauri 2 (WebView2), interface Fluent Windows 11, thème clair, sombre ou système |
| Écoute | Silero VAD, puis Parakeet TDT 0.6B v3 int8 (sherpa-onnx, sur CPU, ~0,25 s par phrase), contrôlé par un second modèle français (zipformer) : si les deux ne sont pas d'accord, rien n'est retenu |
| Cerveau | Qwen3-1.7B Q4 sur GPU via llama-server ; réponse JSON contrainte par un schéma, ~1 à 2 s par décision |
| Lecture de l'écran | UI Automation de Windows, parcours plafonné |
| Réglages directs | luminosité (WMI), mode sombre (registre), son (API audio), wi-fi et bluetooth (API radio), mode avion, sans passer par l'écran |
| Applications | catalogue des applications installées et recherche sémantique (MiniLM), 40 pages des Paramètres ouvertes directement |
| Autres actions | fenêtres, frappe clavier vérifiée, Spotify, désinstallation par winget, navigation dans les Paramètres |
| Historique | SQLite, sur la machine |

## Fiable par conception

- **Le modèle comprend, le code vérifie.** Chaque action proposée est confrontée à ce que tu as réellement dit. Après coup, le code relit l'état de Windows : rien n'est annoncé sans être vérifié, et ce qui n'a pas été fait est dit.
- **Les actions destructrices se confirment.** Désinstaller, fermer, arrêter : la capsule demande, et sans réponse c'est « Non ».
- **Mesuré, pas supposé.** Un banc de 147 commandes dictées sert de juge : 84/101 sur le jeu de réglage, 28/46 sur un jeu jamais utilisé pour régler (±2 d'une série à l'autre).

## Installer

Prérequis : Windows 11, une carte NVIDIA d'au moins 4 Go (testé sur une GTX 1650), Rust 1.85 ou plus récent, Node.js, et un build CUDA de `llama-server` ([llama.cpp](https://github.com/ggml-org/llama.cpp)).

Modèles à placer dans `models/` : `Qwen3-1.7B-Q4_K_M.gguf`, Parakeet TDT 0.6B v3 int8 et zipformer français au format sherpa-onnx, `silero_vad.onnx`. Les chemins se règlent dans `sillage/config.json`.

```bash
cd sillage
npm install
npm run tauri build
```

Puis lancer `lance_sillage.cmd`, maintenir **Ctrl+Alt+Espace**, parler, relâcher. Les détails (tests de parité, ligne de commande `sillage-cli`) sont dans [sillage/README.md](sillage/README.md).

## Organisation du dépôt

- `sillage/` : l'application (noyau Rust, interface Tauri, ressources).
- `src/`, `scripts/`, `tests/` : le prototype Python d'origine, gardé comme référence. Les tests de parité vérifient que Sillage fait au moins aussi bien que lui.

## Limites

- Windows et français uniquement.
- Démarrage à froid d'environ une minute, le temps de charger le cerveau ; ensuite une à deux secondes par commande.
- Les applications sans arbre d'accessibilité (jeux, certaines interfaces dessinées) ne se pilotent qu'au clavier.
- Les bascules réelles du wi-fi et du bluetooth n'ont pas encore été testées en conditions réelles.
