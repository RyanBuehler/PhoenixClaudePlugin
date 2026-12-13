---
name: scaffold-module
description: Create a new Phoenix module or plugin with forge module create or forge plugin create.
disable-model-invocation: true
---

Create a new module or plugin with Forge. `Applications/Forge/README.md` in the Phoenix repository
documents the command.

## 1. Create it

`forge` is `Applications/Forge/.bootstrap-out/forge`; build it with `/phoe:build` if it is missing.
Run one of these from the worktree root:

```bash
forge module create <Name> --category=<Category> [--requires=<Module>,...]   # engine module
forge module create <Name> --app=<App> [--requires=<Module>,...]             # application's module
forge plugin create <Name> [--app=<App>] [--requires=<Module>,...]           # plugin
```

- `<Category>` is a directory of `Engine/Modules` (Assets, Audio, Core, Cortex, ...). Ask the user when
  the category or the name is not clear, because both are lasting.
- Forge writes the whole module or nothing, and a refusal says why. Fix what it names and run it again;
  never write the files by hand.

## 2. Report

Tell the user what Forge created: the directory, the manifest, the sources and the first trial.
