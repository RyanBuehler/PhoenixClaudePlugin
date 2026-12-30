---
name: verify
description: The local check before a PR opens — naming, format, an incremental build and the trials the PR adds or changes, through Forge. CI runs the edited modules' other trials, and Nightly every trial.
---

Check what this machine can check quickly, then let CI do the rest. Run this before a PR opens; one
run may cover several commits, such as a stack's layers.

| Local | Left to CI |
|---|---|
| `Tools/Audit/naming.py`, format | every other audit |
| an incremental build of the configuration that compiles the change (§2a) | the other configurations |
| the trial files the PR adds or changes | the edited modules' other trials, and lint; only `Nightly` runs every module's (§2c) |
| the Python tool suite, only when `Tools/` changed | the tool suite otherwise |

**Do not run `forge verify` or a whole `forge test <configuration>` here**: a local run only repeats
what CI does. Run one when Ryan asks for it. A contract whose Verification Commands name
`forge verify` or a whole suite is met by this skill plus the PR's CI; run its narrower commands as
written.

## 1. Locate the Builder

```bash
forge_bin() {
  [ -x Applications/Forge/.bootstrap-out/forge ] && { echo Applications/Forge/.bootstrap-out/forge; return 0; }
  return 1
}
FORGE=$(forge_bin) || { python3 Applications/Forge/Scripts/bootstrap.py && FORGE=$(forge_bin); }
```

Re-run `python3 Applications/Forge/Scripts/bootstrap.py` after any edit that makes the bootstrap
stale — `/phoe:build` §1 lists them; they reach well past `Applications/Forge/`.

## 2. Verify

**Naming and format come first**, because they need no build:

```bash
python3 Tools/Audit/naming.py
python3 Tools/format.py --files=branch
```

Naming findings are fixed by renaming. An `ASK` goes to Ryan as a proposal
([core rules](../../references/core-rules.md)); never edit `Docs/ApprovedTerms.txt`,
`Docs/NamingExceptions.txt` or `Tools/naming_ledger.txt` to silence it. Touching a line that declares
a name in the ledger fails until that name is fixed. A `SIGNOFF` is not fixed here: a local run lists
it under "Pending Ryan's signoff" and passes; it waits for the end-of-run name question
([challenge workflow](../../references/challenge-workflow.md) §9), and only Ryan's answer adds its
`Docs/NamingSignoffs.txt` line. CI runs the gate with `--require-signoffs`, so an unanswered one
blocks the merge.

**Naming review.** Once the gate passes, judge what its rules cannot: a mechanism name (`Pump`,
`Glue`), a synonym of a concept the tree already names, a name that only reads at its declaration.

1. Collect the branch's new declarations:
   `python3 Tools/naming_inventory.py --new-since --output <worktree>/.forge-wait/new-names.jsonl`.
   Skip the review when the file is empty or holds only trial names (paths under `Trials/`).
2. Dispatch one read-only `Explore` subagent with `model: "sonnet"`, always Sonnet. Hand it the
   file's path, `Docs/StyleGuide.md` §Naming, `Docs/Lexicon.md` and `Docs/ApprovedTerms.txt`, plus
   the read-only clause from [dispatch briefs](../../references/dispatch-briefs.md) §1. Ask it to
   find each name's nearest in-tree siblings by suffix role (`git grep` for other `*Registry`,
   `*Request`, `On*` declarations), and to label each name `obvious` (it reads like its siblings and
   says what the thing is) or `doubtful`. For each doubtful name, it gives the shape of the problem,
   the siblings it compared against, a better name from approved words, and the Lexicon entry or
   ApprovedTerms line that would settle it.
3. Interactive runs ask Ryan about each doubtful name with AskUserQuestion (core rules §Conduct says
   what counts as an answer). Describe the name by its
   shape and role, put the suggested name first, and offer the Lexicon or ApprovedTerms entry as an
   option. Under `/phoe:execute`, with nobody to ask, post the doubtful names as one comment on the
   challenge (`"$CRUCIBLE" challenge comment --label=<LABEL> --body-file=<path>`) and continue.

**Build incrementally.** Configure first: it takes seconds, and a source added or deleted since the
last configure is otherwise missing from the graph.

```bash
"$FORGE" configure editor
"$FORGE" build editor --summary
```

A build that may take over three minutes (a fresh worktree, a widely used header) runs through
`forge_wait.py` as [dispatch briefs](../../references/dispatch-briefs.md) §5 says: the main session
adds `--timeout 7200` before `--` and runs it in the background; a subagent repeats the
`wait --log ...` call it prints. Never poll the log.

**Run the trials the PR adds or changes.** List them as flags:

```bash
{ git diff --name-only --diff-filter=d "$(git merge-base origin/main HEAD)"; git ls-files --others --exclude-standard; } \
  | sed -nE 's#^.*/Trials/(.*/)?([^/]*Trials[^/]*)\.cpp$#--name=_\2#p' | sort -u
```

Pass every line it prints:

```bash
"$FORGE" test editor --name=_<TrialFile> --name=_<TrialFile> --output-on-failure --log-policy=forbid \
  --require-executed-cases --accepted-skips=Applications/Forge/AcceptedTrialSkips.tsv
```

- Each trial `.cpp` is one binary, `<Module>_<file stem>`, and `--name` is a substring of that name.
  A name no binary matches fails the run: that file belongs to another configuration (§2a) or
  platform.
- Add `--nightly` when the PR adds or changes a `NIGHTLY_TRIAL` case; the run leaves it out otherwise.
- An empty list means the PR changes no trials: run none, and say so in the report.
- `forge test` does not build, and a run after a failed build proves nothing.

**When the PR changes `Tools/`**, also run `python3 Tools/run_tool_tests.py`. A PR that changes only
Python needs no Forge build.

### 2a. Scope — build the configuration that compiles the change

Use `editor` for the engine and the Editor. Use another configuration **instead** when `editor` does
not compile the change, and both only when the PR changes code on each side:

| Changed | Configuration |
|---|---|
| `Applications/<App>/` other than the Editor | that app's: `forge`, `forge-gui`, `vigil`, `crucible`, `simulation`, `minimal`, `dojo` |
| `Applications/Vigil/Modules/VigilGUI/` | `vigil-gui`; only `Nightly` builds it, so this is its one check before merge |
| `Engine/Plugins/Dispatch/`, and the Editor plugins `EditorDispatch`, `EditorGhost`, `EditorDarkroom`, `Symbiote`, `Dojo` | `editor-dojo`, never `editor-dispatch` too |
| the Editor plugin `EditorVigil` | `editor-complete` |
| the Editor plugin `InputEditor` | `editor` |
| a file in `Applications/Forge/Configurations/` | the configuration it defines |

- **A binding added or renamed outside those agent plugins** also builds `editor-dojo` and runs
  `--name=DispatchBindingTrials`: a PR's CI runs that trial only when an agent plugin's files change,
  so a break would otherwise first show in `Nightly`.
- **A new module manifest or an application `requires_module` entry** changes Forge's module-metadata
  fixtures. Run `"$FORGE" regenerate-fixtures` and review the diff, which should show only your
  change; CI's `Test: Forge` checks them.
- When reporting to a user, a reviewer or a PR body, name the configurations you built and the trials
  you ran, and say CI covers the rest.

### 2b. Failures that are not yours

- **Do not wrap forge commands in an external lock.** Forge bounds machine load itself
  (`Docs/Forge_DD.md` §7.7). `bootstrap.py` is the one exception: serialize a cold bootstrap with
  other agents.
- **A phantom trial segfault after a struct or enum layout change** can be an incremental module
  build that left some files on the old layout. Confirm it with `"$FORGE" clean editor` and a rebuild
  before debugging it as logic. Clean is destructive: if it refuses or asks about files Forge did not
  produce, stop and ask the user, and never add `--force` yourself (see `/phoe:build`).

On failure, fix it and re-run the step that failed, then the steps after it.

### 2c. `Trials: full` — when the change reaches past its modules

`Test: Editor` compiles and runs only the trials of the modules the PR edits, and so does the Editor
that `Test: Vigil` builds for a Darkroom PR. A PR that breaks another module's trials, even one that
stops them compiling, merges green, and the break first shows in `Nightly`. Before opening the PR, look for trials outside the edited modules that use what it changed:

```bash
git grep -lw '<changed name>' -- '*/Trials/*'
```

- **Put a line reading `Trials: full` in the PR body** when the PR removes, renames or changes the
  signature or behavior of a public declaration, and this lists a module the PR does not edit. Do the
  same when many modules depend on the behavior and no single name covers it.
- Leave it out otherwise: it costs a full Editor build on a shared runner.
- The line takes effect at the next push. For a commit already pushed, run
  `gh workflow run Test-Editor.yml --ref <branch>`.
- The line does nothing on a PR that starts neither workflow, such as one that changes only
  `Applications/Forge/`. There `Build: Editor` compiles every trial of `editor` and runs none; to run
  some, use `gh workflow run Test-Editor.yml --ref <branch> -f trial-modules=<Name>,<Name>`.
- CI already runs every trial when a changed file belongs to no module, such as one under
  `Engine/Content/`.

## 3. Report

Say whether each step passed, with the inline output of any that failed, and name the configurations
built and the trials run. If all passed, the work is cleared for a PR. Say whether its body
carries `Trials: full` (§2c).
