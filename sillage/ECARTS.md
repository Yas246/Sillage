# Écarts volontaires avec la référence Python

Chaque écart est mesuré. Un comportement non listé ici est un port à l'identique.

| Date | Module | Écart | Pourquoi | Mesure |
|---|---|---|---|---|
| 2026-12-19 | `cerveau/serveur.rs` / `config.json` | Ajout de `llama_args_extra: ["-fa", "on", "-ub", "1024"]` au lancement de `llama-server` | Accélère la lecture du prompt (Flash Attention + ubatch 1024 sur GTX 1650) | `llama-bench` : pp2048 295,6 -> 355,0 t/s (+20,1 %), tg64 63,0 -> 76,8 t/s (+21,9 %) |
| 2026-12-20 | `noyau/src/orchestrateur.rs` (`boucle_micro`) | Le micro ne s'ouvre qu'à l'appui sur le raccourci et se libère au relâchement ; un relâchement sans parole émet `Repos` | La référence (CLI) écoute en continu ; l'application de bureau se commande par raccourci et ne doit pas garder le micro ouvert entre deux dictées | `sillage/scripts/verifier_focus.py` : capsule masquée après relâchement sans parole |
| 2026-12-20 | `noyau/src/windows/catalogue.rs` | Après une régénération du catalogue (> 24 h), les vecteurs MiniLM des noms nouveaux sont calculés et le cache est réécrit | Même comportement que `appsearch.py`, qui recalcule les vecteurs absents ; sans cela toute recherche sémantique d'application disparaissait | `cargo test -p noyau --release` : 709/714 entrées communes (99,3 %) |
| 2026-12-20 | `noyau/src/windows/systeme/luminosite.rs` | `WmiSetBrightness` posé avec le niveau d'emprunt « impersonation » sur chaque proxy WMI, dans un thread dédié | `pythoncom` fixe ce niveau au chargement ; sans lui l'écriture échouait dès qu'une lecture UIA avait précédé (mesuré : « lue : Some(80) ») | `scripts/test_reel.py luminosite` et `reglages` |
| 2026-12-20 | `src-tauri` | Le serveur cérébral est lancé et préchauffé au démarrage de l'application, partagé par toutes les commandes, arrêté à la fermeture ; un second lancement peut envoyer `--texte`, `--page`, `--quitter` | La référence est un programme à une commande : elle arrêtait le serveur après chaque commande, ce qui aurait coupé une session d'écoute active | `verifier_focus.py` : serveur prêt au lancement, arrêté à la fermeture |
