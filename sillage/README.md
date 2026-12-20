# Sillage

Agent vocal local pour Windows, en français : tu parles, il agit.
Application de bureau 100 % Rust + Tauri 2 (WebView2) à parité complète avec la référence Python (`reference-python-2026-12-19`).

## Architecture

- `noyau/` : bibliothèque métier pure Rust (zéro dépendance Tauri) et binaire CLI `sillage-cli` :
  - `audio/` : capture `cpal` par nom de micro, rééchantillonnage 16 kHz, VAD Silero à hystérésis (`sherpa-onnx`), `Segmenter` avec pré-roulage 10 chunks.
  - `ecoute/` : Parakeet TDT 0.6B v3 int8 contrôlé par le témoin français `zipformer-fr` (anti-hallucination et aperçu temps réel).
  - `cerveau/` : `llama-server` (Qwen3-1.7B Q4_K_M), prompts et schémas gelés, ancrage strict, réflexion, boucle de navigation UIA.
  - `windows/` : actions Win32/UIA natives, luminosité WMI/COM, thème Registre, radios WinRT, sourdine `IAudioEndpointVolume`, `winget`, catalogue des applications, protection absolue du Bloc-notes à onglets.
  - `semantique.rs` : MiniLM multilingue (`candle` CPU) + caches binaires (`apps-embeddings.bin`, `pages-embeddings.bin`).
  - `orchestrateur.rs`, `session.rs`, `historique.rs` (SQLite local), `etat.rs`, `evenements.rs`.
- `src-tauri/` + `src/` : interface bureau Fluent Windows 11 Mica (Svelte 5 + TypeScript), fenêtre principale 8 pages, fenêtre capsule (carte opaque à la hauteur de son contenu, sans vol de focus), tray, raccourci global, sons de retour.
- `ressources/` : prompts et schémas gelés (`cerveau/`), catalogue d'apps et pages Paramètres (`donnees/`).
- `fixtures/` : jeux de référence exportés depuis Python pour les tests de parité.

## Renommer l'application

Trois emplacements centralisés :
1. `noyau/src/marque.rs` (`NOM`, `IDENTIFIANT`)
2. `src-tauri/tauri.conf.json` (`productName`, `identifier`)
3. `src/app.html` (`<title>`)

## Commandes principales

```bash
cd sillage

# Tests unitaires et d'intégration Rust (en release : un seul arbre de build sur le disque)
cargo test -p noyau --release

# Vérifications de parité contre les golden Python
cargo run -p noyau --release --bin sillage-cli -- parite fonctions
cargo run -p noyau --release --bin sillage-cli -- parite ancrage
cargo run -p noyau --release --bin sillage-cli -- parite requetes
cargo run -p noyau --release --bin sillage-cli -- parite vues
cargo run -p noyau --release --bin sillage-cli -- parite semantique
cargo run -p noyau --release --bin sillage-cli -- parite stt

# Décisions du cerveau sur les cas collectés, puis juge par rejeu des tests Python
# (un seul llama-server par suite, préchauffé une fois)
cargo run -p noyau --release --bin sillage-cli -- parite cerveau --cas fixtures/cas_test_cerveau.json --sortie sorties/test_cerveau_rust.json
cargo run -p noyau --release --bin sillage-cli -- parite banc --cas fixtures/cas_banc.json --sortie sorties/banc_rust.json
cargo run -p noyau --release --bin sillage-cli -- parite vues-llm --cas fixtures/cas_vues.json --sortie sorties/vues_rust.json
python -X utf8 ../scripts/parite/rejeu.py collecte test_cerveau
python -X utf8 ../scripts/parite/rejeu.py juge test_cerveau sorties/test_cerveau_rust.json

# Utilisation en ligne de commande
cargo run -p noyau --release --bin sillage-cli -- texte "Ouvre les paramètres et va dans la section système"
cargo run -p noyau --release --bin sillage-cli -- ecran
cargo run -p noyau --release --bin sillage-cli -- ecoute

# Parcours réels sur la machine (mêmes scripts que la référence Python, autre exécutable)
AGENT_CLI=sillage python scripts/test_frappe_reelle.py
AGENT_CLI=sillage python scripts/test_navigation_reelle.py
AGENT_CLI=sillage python scripts/test_reel.py

# Interface de bureau
npm run check
npm run build
npm run tauri dev
npm run tauri build
python scripts/verifier_focus.py     # application compilée : démarrage, capsule, commandes, fermeture, captures clair et sombre
python scripts/apercu_capsule.py      # la capsule seule dans chaque état, sans compiler l'application (npm run build suffit)
```

## Compiler et installer

- **DLL de reconnaissance** : `sherpa-onnx-c-api.dll` et `onnxruntime.dll` sont cherchées dans `SILLAGE_SHERPA_LIB`, puis `sillage/dlls/`, sinon dans le site-packages Python de `sherpa_onnx` ; `noyau/build.rs` et `src-tauri/build.rs` les copient à côté de l'exécutable.
- **CRT statique** (`.cargo/config.toml`) : les exécutables ne dépendent d'aucune DLL du runtime Visual C++.
- **Installeur** : `npm run tauri build` produit `target/release/bundle/nsis/Sillage_0.1.0_x64-setup.exe`, avec les deux DLL, les prompts gelés et le catalogue en ressources.
- **Modèles** : jamais embarqués. Ils sont lus depuis le dossier qui contient `models/` et `sillage/config.json` (variable `SILLAGE_RACINE`, sinon le dossier du lanceur). Au premier lancement, la page Accueil signale tout modèle manquant.

## Sur un clone neuf

Certains fichiers propres à la machine de développement ne sont pas publiés : le catalogue des applications installées (`ressources/donnees/apps-installees.json` et `apps-embeddings.bin`), quelques fixtures de parité (voir `fixtures/LISEZ-MOI.md`) et les modèles (`models/`). Sillage régénère le catalogue au lancement s'il manque ; l'installeur (`npm run tauri build`) l'embarque, il faut donc lancer Sillage (ou `sillage-cli`) une fois avant de le construire.

## Lancement rapide

Double-cliquer sur `lance_sillage.cmd` à la racine du dépôt (la référence Python `lance_vocal.cmd` reste disponible à côté).

Un second lancement parle à l'instance déjà ouverte : `lance_sillage.cmd --texte "Ouvre les paramètres"` exécute une commande, `--page modeles` ouvre une page, `--quitter` ferme l'application.

## Utiliser au quotidien

1. `Ctrl+Alt+Space` (maintenir) : la capsule apparaît en bas de l'écran sans prendre le focus, le micro s'ouvre.
2. Dictez, relâchez : la transcription retenue, l'intention et le plan s'affichent, chaque étape est vérifiée avant d'être annoncée.
3. Les actions sensibles (désinstaller, fermer une fenêtre non nommée, arrêter) demandent une confirmation : « Non » au bout du délai, toujours.

La capsule est une carte opaque, en bas et au centre de l'écran, à la hauteur exacte de ce qu'elle a à dire : une ligne pour « Écoute… », plus pour le plan ou la confirmation. Elle se masque d'elle-même un instant après chaque commande ; son épingle (en haut à droite, quand la souris passe dessus) la garde affichée.

## Démarrage

Au lancement, l'application charge la reconnaissance (le micro s'ouvre dès l'appui) et démarre le cerveau dans un fil à part. Sur une GTX 1650 : fenêtre en moins d'une seconde, serveur lancé en 5 s, prompt lu en 48 s (10 876 tokens, même coût que la référence Python). L'accueil affiche « Chauffe… » pendant ce temps puis « Prêt » : une dictée faite avant est entendue et transcrite, seule sa décision attend la fin du préchauffage ; les suivantes partent en une à deux secondes. Le serveur reste chaud tant que l'application est ouverte et s'arrête avec elle.

La vérification de l'application (`scripts/verifier_focus.py`) envoie des touches et bouge la souris : elle attend que la machine soit restée 15 s sans entrée avant de commencer.
