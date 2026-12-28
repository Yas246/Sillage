# flash.engine

Dictation, sessions, files and downloads. No interface. One engine thread owns all
dictation state; five helper tasks do the slow work (model, typing and clipboard,
disk, web search, downloads).

## Start and stop

```blood
provide { std.sys.Host } {
    // Call Paths.system() FIRST: it renames the old data folder, and anything that
    // creates "ZeDriver" before it (the logger does) would skip the rename.
    let paths = flash.engine.Paths.system()
    provide {
        std.tasks.PoolTasks,
        flash.core.logging.File(paths.log(), fallback_log, .Off),
        flash.mac.Mac,
        flash.speech.Speech,
        flash.engine.Pipe,
        flash.engine.LiveDesk,
    } {
        let setup = flash.engine.Setup.live(paths)
        let c = flash.engine.Controller.new(move paths, move setup)?   // fails Refused{why}
        scope {
            let engine = fork { c.run() }
            c.warm_start()
            ui_loop(c)                       // on the main thread
            c.quit()
            std.tasks.Task.join_ok(move engine)
        }
        c.close()
    }
}
```

`Controller` is linear: do not use `?` between `new` and `close`.
`quit()` cancels a recording, interrupts transcription and pauses a download.

## Commands

All take `c: Controller`, return at once and are safe from the interface thread.

- Dictation: `start`, `stop` (no-op if not recording), `toggle_recording`,
  `cancel_recording` (recording only), `escape` (recording or transcription), `toggle_pause`.
- Settings: `settings`, `save_settings`, `set_model`, `catalog`, `model_ready`, `diarize_installed`.
- Downloads: `download(repo, id)`, `pause_download`, `cancel_download(id)`, `search_repos`, `repo_files`.
- Sessions and files: `session_toggle`, `session_running`, `sessions`, `session_path`,
  `read_session`, `transcribe_file(path)`.
- History and collection: `history`, `history_delete`, `history_clear`, `reinsert(text)`,
  `collect_stats`, `collect_export`, `collect_clear`, `log_tail`.
- Onboarding and mic: `set_lesson`, `pressing`, `microphones`, `start_probe`, `stop_probe`.
- For the conversation and the pilot: `listen`, `ask(on)`, `set_piloted(on)`, `heard`, `leave`,
  `just_obeyed`, `state`, `rehearse(on)`, `rehearsing`, `play(kind)`, `report(text)`.

## Events

Watch `c.wake_fd()` for reading. When it is readable: `c.drain_wake()` first, then
`while c.next_event() is .Some(event) { ... }`. Without a file descriptor, use
`c.wait_event(ms)`.

`AppEvent`: `Engine(EngineEvent)`, `Session(SessionEvent)`, `Escape(bool)`, `Probe`,
`ProbeFailed`, `ListenFailed`, `Progress`, `Downloaded`, `DownloadStopped`, `File`,
`Repos`, `Files`, `Exported`, `Settings`.

In a conversation the microphone stays open from one sentence to the next. When a
sentence ends, the engine sends `Reading` and keeps recording while it reads. The answer
is `Asked { text, began }` (`began`: `std.perf.now_ns` when that sentence started; a yes
counts only if it began after the question). Nothing else is concluded until the app has
called `set_piloted` and then `heard()`: otherwise an order said right after a request
would run before the guard is up. The open microphone hears the app's own sounds: play them
with `c.play(kind)` only. What lies wholly inside a sound (plus 0.35 s for the room) is
dropped without an event; anything beyond it is kept whole. `leave()` closes the microphone and drops every
sentence not read yet.

The app owns the global shortcuts:

- `Escape(true)`: register Escape and send `c.escape()`. `Escape(false)`: release it.
- Press: if `c.pressing()`, only teach. If `c.just_obeyed()`, ignore. Else `toggle_recording`
  (push to talk: `start` on press, `stop` on release).

## Tests

`blood test engine` uses a fake microphone, a fake model and a fake desktop (`FakeDesk`):
nothing reaches the clipboard, apps or speakers. The end-to-end test needs
`FLASHSTT_TEST_MODEL=<ggml-large-v3-turbo-q5_0.bin>`; `FLASHSTT_E2E_LOG=<file>` keeps its
timings (lines marked `RESULTAT`).
