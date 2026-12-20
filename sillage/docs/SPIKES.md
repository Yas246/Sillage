# Spikes de faisabilité (Lot 1) et mesure llama-bench (Lot 0.5)

## Mesure llama-bench (Tâche 0.5)

Commande exécutée le 2026-12-19 (serveur arrêté, GTX 1650 4 Go Turing sm_75, build `0377426ce (10338)`) :

```bash
llama-bench.exe -m models/Qwen3-1.7B-Q4_K_M.gguf -ngl 99 -fa 0,1 -ub 256,512,1024 -p 2048 -n 64
```

| ngl | n_ubatch | fa | pp2048 (t/s) | tg64 (t/s) |
|---:|---:|---:|---:|---:|
| 99 | 256 | 0 | 320,24 ± 5,78 | 51,68 ± 24,83 |
| 99 | 256 | 1 | 338,85 ± 1,82 | 70,36 ± 2,69 |
| 99 | 512 | 0 (défaut) | 295,55 ± 1,69 | 63,02 ± 9,96 |
| 99 | 512 | 1 | 330,84 ± 2,62 | 66,66 ± 9,62 |
| 99 | 1024 | 0 | 291,67 ± 2,44 | 53,58 ± 21,26 |
| 99 | 1024 | 1 | **355,00 ± 0,99** | **76,82 ± 1,02** |

- **Gain** : `-fa on -ub 1024` apporte **+20,1 %** en lecture de prompt (`pp2048` : 295,55 -> 355,00 t/s) et **+21,9 %** en génération (`tg64` : 63,02 -> 76,82 t/s), avec une stabilité nettement meilleure (± 1 t/s contre ± 10 à 25 t/s).
- **Choix retenu** : activé dans `sillage/config.json` via `llama_args_extra: ["-fa", "on", "-ub", "1024"]` (référence Python non modifiée, écart consigné dans `ECARTS.md`).

---

## S1 : sherpa-onnx depuis Rust

- **Commande** : `cargo run --release --manifest-path sillage/spikes/s1-sherpa/Cargo.toml`
- **Sortie** :
  - `sherpa-onnx=2.0.4 | onnxruntime=1.28.2` (même DLL et même ONNX Runtime que la référence Python)
  - Comparaison 10 wav (`fixtures/stt_banc.json`) : **10/10 strictement identiques** (Parakeet ET témoin zipformer), moyenne **533 ms** (vs 707 ms Python, soit -25 %)
  - VAD Silero sur `1 s silence + wav + 1 s silence` : transitions `[(0, 0), (53, 1), (85, 0)]`, 1 segment exact de 0,80 s
- **Verdict** : **OK**
- **Choix retenu** : API C directe (`sherpa-onnx-c-api.dll` + `sherpa-onnx-c-api.lib` + `onnxruntime.dll` version 2.0.4, un seul ONNX Runtime dans le processus). Pour le `Segmenter` à hystérésis (`th_on=0.5`, `th_off=0.35`, pré-roulage 10 chunks), la probabilité brute `p` de `silero_vad.onnx` pourra être lue soit via l'API C de cette même `onnxruntime.dll` déjà chargée en mémoire (`GetModuleHandleW`), soit via `SherpaOnnxVoiceActivityDetector` en vérifiant la parité au Lot 4.

---

## S2 : UI Automation

- **Commande** : `cargo run --release --manifest-path sillage/spikes/s2-uia/Cargo.toml`
- **Sortie** :
  - Sur `ms-settings:display` (`element_from_handle(fg)`, BFS 400 visites max) : **49 visites en 63 ms**, curseur `Slider` trouvé (`rect=(715, 629, 856, 654)`, `RangeValue = 40.0`)
  - Sur `ms-settings:network-airplanemode` (LECTURE SEULE) : **32 visites en 62 ms**, interrupteur trouvé par `AutomationId = SystemSettings_Radio_IsAirplaneModeEnabled_SettingsApp_ToggleSwitch`, nom `"Mode Avion"`, `ToggleState = Off`. Page refermée sans bascule.
  - Note importante : partir de `element_from_handle(hwnd)` (et non `get_root_element()` qui parcourt toutes les fenêtres du bureau) garde le BFS sous 100 ms.
- **Verdict** : **OK**
- **Choix retenu** : crate `uiautomation` (0.18) + BFS plafonné depuis `element_from_handle(hwnd)`.

---

## S3 : Luminosité WMI

- **Commande** : `cargo run --release --manifest-path sillage/spikes/s3-wmi/Cargo.toml`
- **Sortie** :
  - `Luminosité lue (crate wmi) : 100%` (namespace `ROOT\WMI`, classe `WmiMonitorBrightness`)
  - `COM ExecMethod(WmiSetBrightness, 1, 100) : OK (relu=100%)` (zéro processus externe)
  - Détail WMI : `GetMethod` sur la définition de classe (`svc.GetObject("WmiMonitorBrightnessMethods")`), `Timeout` (`VT_UI4` avec repli `VT_I4`), `Brightness` (`VT_UI1`).
- **Verdict** : **OK**
- **Choix retenu** : `wmi` (`WMIConnection::with_namespace_path("ROOT\\WMI")`) en lecture + `IWbemServices::ExecMethod` COM natif en écriture, sans PowerShell.

---

## S4 : Radios WinRT (LECTURE SEULE)

- **Commande** : `cargo run --release --manifest-path sillage/spikes/s4-radios/Cargo.toml` et `powershell -File tools/radio.ps1`
- **Sortie** :
  - Rust WinRT : `AccessStatus = RadioAccessStatus(1)` (`Allowed`), `Wi-Fi = RadioState(1)` (`On`), `Bluetooth = RadioState(1)` (`On`)
  - `tools/radio.ps1` : `WiFi|Wi-Fi|On`, `Bluetooth|Bluetooth|On` (strictement identique)
- **Verdict** : **OK**
- **Choix retenu** : WinRT natif `windows::Devices::Radios::Radio` (zéro script PowerShell).

---

## S5 : MiniLM multilingue en Rust (candle)

- **Commande** : `cargo run --release --manifest-path sillage/spikes/s5-minilm/Cargo.toml`
- **Sortie** :
  - Snapshot local Hugging Face (`paraphrase-multilingual-MiniLM-L12-v2`) chargé en **1 379 ms**
  - Encodage des **388 apps** du catalogue en 10 961 ms (fait une fois puis mis en cache binaire)
  - Comparaison cosinus aux 388 vecteurs Python (`docs/apps-embeddings.npz`) : **cosinus min = 1,000000**, **moyenne = 1,000000** (seuil exigé ≥ 0,999)
  - Temps d'encodage d'une requête (`"spotify"`) : **19,1 ms** CPU (< 50 ms exigé)
- **Verdict** : **OK**
- **Choix retenu** : `candle-core` + `candle-nn` + `candle-transformers` (BERT) + `tokenizers` en CPU sur le cache Hugging Face local (avec cache binaire des vecteurs d'apps et de pages).

---

## S6 : llama-server piloté par Rust

- **Commande** : `cargo run --release --manifest-path sillage/spikes/s6-llama/Cargo.toml`
- **Sortie** :
  - Réutilisation vérifiée : `llama-server déjà actif sur le port 8317 (réutilisé)`
  - 1er POST (`fixtures/requetes.json[0]`) : `2,77 s`, `prompt_tokens = 10879`, `finish_reason = stop`, JSON valide `{"action":"system","args":{"op":"down","setting":"brightness","steps":1,"value":null},"plan":null,"ready":true,"say":"Je baisse la luminosité.","wait":null}`
  - 2e POST (cache de préfixe KV chaud) : `2,24 s`, même JSON valide
- **Verdict** : **OK**
- **Choix retenu** : `std::process::Command` (`CREATE_NO_WINDOW`, logs vers `logs/llama-server-sillage.log`) + `ureq`, réutilisation automatique si `/health` = 200.

---

## S7 : Frappe et premier plan

- **Commande** : `cargo run --release --manifest-path sillage/spikes/s7-frappe/Cargo.toml`
- **Sortie** :
  - Fenêtre Win32 propre avec contrôle `EDIT` + `SendInput` UTF-16 en un envoi : `Texte relu : "Ceci est un essai é à ç" -> OK`
  - Bascule sur une 2e fenêtre puis retour `_mettre_avant` (`AttachThreadInput` + `SetForegroundWindow` + `BringWindowToTop` + `SwitchToThisWindow`) : `Retour premier plan F1 : true`
- **Verdict** : **OK**
- **Choix retenu** : `windows` 0.58 natif (`SendInput` UTF-16 en un seul paquet, `_mettre_avant` porté à l'identique de `src/actions.py`).
