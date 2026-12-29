---
name: screenshot
description: Capture a picture from the Phoenix engine, from a running Editor over Dispatch or with a one-shot launch.
---

Capture a picture from the engine using whichever method is available.

Capture through the engine's own `shell.screenshot`, not an external screenshot app
(`gnome-screenshot`, `scrot`, `import`, `grim`, `spectacle`, `flameshot`) — external apps capture
window chrome and race the swapchain.

## 1. Capture

### A running Editor: Dispatch

A running Editor, and a Simulation hosted inside it, take commands over Dispatch. That needs both:

- a build whose configuration lists the `Dispatch` and `EditorDispatch` plugins, such as `editor-dispatch`,
  `editor-symbiote`, `editor-dojo`, `editor-profiling` or `editor-complete`. The plain `editor` and
  `editor-release` configurations carry neither, so use the one-shot launch below for them;
- a launch with `--dispatch-port=<port>`. Without that flag nothing listens. To find an Editor
  already serving, read the port from its command line: `pgrep -af -e '--dispatch-port='`.

If the session has the Editor registered as an MCP server, call `dispatch.run` with
`import shell` and `result = shell.screenshot(capture=True)`: the answer carries the file's path and the
picture itself. Otherwise, from the repository root, with `9101` as the port:

```bash
PYTHONPATH=Tools/Temporary python3 -c '
from dispatch_client import DispatchClient
editor = DispatchClient.for_port(9101)
editor.initialize()
source = "import shell\nresult = shell.screenshot()\n"
print(editor.call_and_wait("dispatch.run", {"source": source})["result"])'
```

It prints an object holding the PNG's `path` once the file is written, so there is nothing to poll. Every
argument is optional: `window` is `cortex`, the window the Editor opens in, `tool`, or `simulation`, the
Simulation Window of a hosted Application; `panel_name` crops the Cortex window to one panel;
`output_directory` replaces `Screenshots/`; `frames` and `countdown` take several pictures or a later
first one; `capture` also returns the picture to an agent. A refusal raises with its code and reason, and
leaves no file.

Pictures go to `Screenshots/` in the directory the Editor started from, which Git ignores. Nothing
deletes them: they go with the worktree.

### Nothing running, or a standalone program: a one-shot launch

Nothing outside the process can send a command to a running standalone Simulation, published
application or Vigil viewer. Capture one, or an Editor without Dispatch, with
`--aurora.screenshot_and_shutdown`, which captures once and exits. Build the Editor with
`/phoe:build` and take the binary's path from the build result's `output_path`. The tree under
`Applications/Forge/.forge/` is named per configuration and host, so do not hardcode it:

```bash
"$EDITOR_BIN" --aurora.screenshot_and_shutdown
```

The capture lands in `Screenshots/` as `capture-YYYYMMDD-HHMMSS-NNN.png` before the program exits; take the
newest file there.

To keep an Editor running for further captures, launch an `editor-dispatch` build with
`--dispatch-port=<port>` instead and capture over Dispatch as above.

A capture needs a display server (X11 or Wayland), since `--headless` draws nothing. On a headless
host, prefix the launch with `xvfb-run`.

## 2. Report

Read the captured PNG and analyze it. Tell the user its path and describe what was captured.
