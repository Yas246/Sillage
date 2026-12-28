# ZeDriver

**English** · [Français](README.fr.md)

**Say it, your computer does it.** ZeDriver opens your apps, clicks and types for you. It asks before it sends, pays, publishes or deletes. Free, no account.

Website and download: https://zedriver.zecreator.com

| Folder | What it is |
|---|---|
| `blood/` | The ZeDriver app for Mac and Windows, written in [Blood](https://blood-lang.org) 0.0.24 |
| `website/` | The website (Astro) |
| `sillage/`, `src/`, `scripts/`, `tests/` | Sillage, the Windows agent in Rust, described below |

Build the Mac app (Apple silicon, Xcode and CMake): `cd blood && ./bundle.sh`. The Windows app is built by `.github/workflows/windows.yml`. Project rules are in [AGENTS.md](AGENTS.md) (French).

---

# Sillage

**Talk to your PC. It acts.**

Sillage is a voice agent for Windows that understands French and runs **entirely on your machine**: no cloud, no subscription, a 4 GB graphics card is enough. Say "baisse la luminosité" (lower the brightness), "ouvre les paramètres et va dans la section système" (open Settings and go to System) or "désinstalle VLC" (uninstall VLC): it understands, acts, and checks the result before telling you it is done.

The idea is the one behind OpenAI's Skydive (controlling your computer by voice), rebuilt to run locally. Sillage is not affiliated with OpenAI.

![Sillage main window](docs/captures/accueil.png)

| The capsule shows the plan and ticks each verified step | Sensitive actions wait for your confirmation |
|---|---|
| ![Capsule: plan being executed](docs/captures/capsule-plan.png) | ![Capsule: confirmation requested](docs/captures/capsule-confirmation.png) |

## What you can say

Commands are spoken in French:

- « Baisse la luminosité au minimum », « Active le mode sombre », « Coupe le son » (brightness to minimum, dark mode on, mute)
- « Ouvre les paramètres et va dans la section système » (open Settings, go to System)
- « Désinstalle VLC » (uninstall VLC, with confirmation)
- « Ouvre le bloc-notes et note-moi ceci : … » (open Notepad and write this down)
- « Je veux écouter Non-Stop de Drake », « Chanson suivante » (play a song on Spotify, next track)
- « Agrandis Edge », « Mets-moi sur le bureau », « Ouvre OBS » (maximize Edge, show the desktop, open OBS)

Transcription mistakes and rephrasings are understood by meaning: there is no keyword list.

## What runs

| Component | Choice |
|---|---|
| Application | Rust + Tauri 2 (WebView2), Fluent Windows 11 interface, light, dark or system theme |
| Listening | Silero VAD, then Parakeet TDT 0.6B v3 int8 (sherpa-onnx, on CPU, ~0.25 s per sentence), cross-checked by a second French model (zipformer): if the two disagree, nothing is kept |
| Brain | Qwen3-1.7B Q4 on GPU through llama-server; JSON answer constrained by a schema, ~1 to 2 s per decision |
| Screen reading | Windows UI Automation, bounded traversal |
| Direct settings | brightness (WMI), dark mode (registry), sound (audio API), Wi-Fi and Bluetooth (radio API), airplane mode, without going through the screen |
| Applications | catalogue of installed applications with semantic search (MiniLM), 40 Settings pages opened directly |
| Other actions | windows, verified keyboard input, Spotify, uninstall through winget, navigation inside Settings |
| History | SQLite, on the machine |

## Reliable by design

- **The model understands, the code verifies.** Every proposed action is checked against what you actually said. Afterwards, the code reads Windows' state back: nothing is announced unless it was verified, and what was not done is said.
- **Destructive actions need confirmation.** Uninstall, close, stop: the capsule asks, and with no answer the default is "No".
- **Measured, not assumed.** A bench of 147 dictated commands is the judge: 84/101 on the tuning set, 28/46 on a set never used for tuning (±2 from one run to the next).

## Install

Requirements: Windows 11, an NVIDIA card with at least 4 GB (tested on a GTX 1650), Rust 1.85 or newer, Node.js, and a CUDA build of `llama-server` ([llama.cpp](https://github.com/ggml-org/llama.cpp)).

Models to put in `models/`: `Qwen3-1.7B-Q4_K_M.gguf`, Parakeet TDT 0.6B v3 int8 and the French zipformer in sherpa-onnx format, `silero_vad.onnx`. Paths are set in `sillage/config.json`.

```bash
cd sillage
npm install
npm run tauri build
```

Then run `lance_sillage.cmd`, hold **Ctrl+Alt+Space**, speak, release. Details (parity tests, the `sillage-cli` command line) are in [sillage/README.md](sillage/README.md) (French).

## Repository layout

- `sillage/`: the application (Rust core, Tauri interface, resources).
- `src/`, `scripts/`, `tests/`: the original Python prototype, kept as a reference. Parity tests check that Sillage does at least as well.

## Limitations

- Windows only, French only.
- Cold start of about one minute while the brain loads; then one to two seconds per command.
- Applications without an accessibility tree (games, some custom-drawn interfaces) can only be driven with the keyboard.
- Real Wi-Fi and Bluetooth toggles have not been tested in real conditions yet.
