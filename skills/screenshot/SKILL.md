---
name: screenshot
description: Capture a picture from the Phoenix engine, from a running Editor over Dispatch or with a one-shot launch.
---

Capture a picture from the engine using whichever method is available.

Capture through the engine's own `aurora.screenshot` path, not an external screenshot app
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

If the session has the Editor registered as an MCP server, call its `screenshot.capture` tool, or
`dispatch.run` with the source below. Otherwise, from the repository root, with `9101` as the port:

```bash
PYTHONPATH=Tools/Temporary python3 -c '
from dispatch_client import DispatchClient
editor = DispatchClient.for_port(9101)
editor.initialize()
source = "import shell\nresult = shell.screenshot(panel_name=\"\")\n"
print(editor.call_and_wait("dispatch.run", {"source": source})["result"])'
```

It prints an object holding the PNG's `path` once the file is written, so there is nothing to poll.
`panel_name` crops to one panel. `window` is `cortex`, the window the Editor opens in (the default),
`tool`, or `simulation`, the Simulation Window of a hosted Application; the last two are refused
while they are not open. A refusal raises with its code and reason.

### Nothing running, or a standalone program: a one-shot launch

Nothing outside the process can send a command to a running standalone Simulation, published
application or Vigil viewer. Capture one, or an Editor without Dispatch, with
`--aurora.screenshot_and_shutdown`, which captures once and exits. Build the Editor with
`/phoe:build` and take the binary's path from the build result's `output_path`. The tree under
`Applications/Forge/.forge/` is named per configuration and host, so do not hardcode it:

```bash
"$EDITOR_BIN" --aurora.screenshot_and_shutdown
```

The capture lands in `Screenshots/` as `capture-YYYYMMDD-HHMMSS-NNN.png`, and its full path in
`Screenshots/.last-capture`; read that file rather than guessing a timestamp (poll every 500 ms, for
at most 30 s).

To keep an Editor running for further captures, launch an `editor-dispatch` build with
`--dispatch-port=<port>` instead and capture over Dispatch as above.

A capture needs a display server (X11 or Wayland), since `--headless` draws nothing. On a headless
host, prefix the launch with `xvfb-run`.

## 2. Report

Read the captured PNG and analyze it. Tell the user its path and describe what was captured.
