# flash.view

The interface, on Blood's `ui` package. A view reads `Ui` and emits `Msg`.
`update` changes the state and returns `Effect`s. Nothing here touches the system.

## Files

| file | content |
|---|---|
| `state.blood` | `Ui`, `Msg`, `Effect`, `update` (all pages) |
| `change.blood` | `Change`: every setting a view can change |
| `theme.blood` | looks, colours, fonts, `theme.fonts()` |
| `kit.blood` | page frame, panels, setting rows, buttons, select, slider, keycaps… |
| `icons.blood`, `stage.blood` | icons, voice drawing and ruled paper |
| `shell.blood` | sidebar, page sheet, confirm dialog, toast. Entry: `flash.view.shell.view(v, s)` |
| `home.blood` | home page, done |
| `history`, `sessions`, `settings`, `welcome_page` `.blood` | **placeholders** ("Page pas encore portée") |
| `models.blood` | model rows (used by home) done, **page is a placeholder** |
| `welcome.blood` | introduction logic, done. Its page is missing |
| `samples.blood` | every scene of `ui/samples.rs` |

## Add a page

1. Write `pub fn view(mut v: ui.View<flash.view.Msg>, s: flash.view.Ui, l: flash.view.kit.Look)`.
   It is already called from `shell.page`.
2. Frame it with `kit.frame` / `kit.framed` (fixed header) and `kit.page` (scrolls).
3. `Look` = theme `l.t` + page width `l.width`. `l.pad()` is the side margin,
   `l.inner()` the content width. Widths are **computed and passed down**.
4. Look at it: build once, then run one scene (no window opens, under a second):

```
blood build flash.snap.main -o snap-view
./snap-view --scene models --look net --theme dark --size 1040x720 --headless-render out.png --frames 3
```

Then add the scene names to `DONE` in `ui_tests.blood`: `blood test view`
lays each one out in 3 looks x 2 themes x 2 sizes and runs `ui.lint_layout`.

Kit widths: `para(…, width)` wraps at `width`, which must be what is really
free. `setting(…, control_w, control)` needs the control's width (36 switch,
200 select or slider, 0 none).

Without `--headless-render` it refuses to start. It runs from the workspace root
(fonts in `app/assets/fonts` and `view/fonts`). `snap/` is its own package.
The references are `refshots/<look>-<theme>-<WxH>-<scene>.png` (2x).

## Msg and Effect

- A view only emits `Msg`. A setting: `Msg.Change(change)` (saved) or
  `Msg.Adjust(change)` (live, while a slider moves).
- App events are `Msg` too (`EngineState`, `Level`, `Done`, `Models`, `History`…).
- `update(mut ui, move msg) -> Vec<Effect>`; the app runs each effect and answers
  with a `Msg`. Need something new? Add a variant in `state.blood`, never a system call.

The app must: register `theme.fonts()` (`local: true` ones live in `view/fonts`),
set `font_features` once the window is open, call `Ui.new` then `Ui.attach`,
set `now_ms` and `system_dark`, fill `Dictation.at` with local time, map key
events to `Msg.CaptureKey`, file hover/drop to `Msg.Dropping`/`Msg.Transcribe`
(only the `home.AUDIO` extensions), and start the drag on `Effect.DragApp`
(`ui` cannot drag a file out of a window).

## `ui` traps met here

- **Colours with alpha blend in linear light**, so veils look far too bright on
  dark. Precompose with `theme.over(bg, fg, a)`, or use `theme.linear_alpha`.
- **The Mac host ignores `line_height` on text that wraps by itself.** Use
  `kit.para` / `kit.wrapped` and give them the *real* available width.
- **It ignores `letter_spacing`.** `theme.hand` shrinks the size instead.
- **A button taller than 2.2 × its font size wraps its label** and pins it to the
  top. Give it vertical padding (see `kit.button_sized`).
- **A variable font loaded from a file opens at its first instance** (Thin for
  Playwrite), and `weight` is ignored. Ship a static instance.
- A border takes no layout space. Do not pad by the border width.
- Text in a box of fixed height is cut with "…". There is no `max_lines`
  (use `kit.clamp`), no flex-wrap, no negative margin, no absolute position
  (use a `stack` plus padding).
- `v.on_click(msg)` applies to the container that was just closed.
- Inside an overlay, children need `overlay: true` in their style too, or they are
  drawn under the panel. An overlay blocks clicks below unless `blocks_input: false`.
- One canvas holds 256 strokes; the rest is silently dropped (the lint says
  `canvas_overflow`). Split big drawings into several canvases.
- The layout lint does not flag a paragraph cut by "…". Look at the PNG.
- `ui.Align` has no `Stretch`. `copy` and `clone` are reserved method names.
  `provide { std.sys.Host, ui.WindowHost }` works only in `main` or a test.
