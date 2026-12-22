---
name: verify
description: Full CI-mirror verification sequence — configure, build, format check, lint, policy audits, and test through Forge. The mandatory check before a PR opens.
---

Run the full CI-mirror verification sequence. One run reports every failing phase.

Run this before a PR opens. One run may cover several commits, such as a stack's layers.

`forge verify <configuration>` *is* the CI mirror. The phases run **audits → tool-tests → format-check →
configure → build → runic-format-check → lint → test**. The first three read no build output, so a
drifted environment or a format error shows in seconds. A failing phase stops only the phases that
read what it broke: a configure or build failure stops runic-format-check, lint and test; every other
failure lets the rest run. A configuration with no Editor skips runic-format-check, which is listed as not
run but fails nothing. That single command is the gate; the sub-skills
(`/phoe:build`, `/phoe:format`, `/phoe:lint`, `/phoe:test`) exist for debugging one phase in
isolation, not for re-assembling the sequence by hand.

**Read the phase lines, not the exit code, and never `$?` alone.** Each phase prints its own tally,
and the run closes with `verify failed in these phases: …` and `these phases did not run: …`. Those
lines are the authoritative statement of what failed and what was not checked; verify exits non-zero
if any phase failed or a build failure stopped one. A run whose output carries no `test` tally
has tested nothing, however it exited.

**It verifies one configuration, not the project** — see §2a for which configurations a change
needs.

## 1. Locate the Builder

Every phase runs through the bootstrapped `forge` binary. Locate it, bootstrapping if absent:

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

Run `python3 Tools/Audit/naming.py` first: it needs no build, takes seconds, and its findings (an
unapproved word, a banned word, a naming-rule break) are fixed by renaming, so catching them before
the forge run saves a full cycle. An `ASK` goes to Ryan as a proposal ([core rules](../../references/core-rules.md));
never edit `Docs/ApprovedTerms.txt`, `Docs/NamingExceptions.txt` or `Tools/naming_ledger.txt` to
silence it. Touching a line that declares a name in the ledger fails until that name is fixed. A
`SIGNOFF` is not fixed here: a local run lists it under "Pending Ryan's signoff" and passes, so
verify goes on; it waits for the end-of-run name question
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

```bash
"$FORGE" verify editor
```

**A branch that has never compiled builds first.** Run a plain `"$FORGE" build editor` before its
first verify: it stops at the first real errors, without minutes of audits ahead of them.

**A verify that may take over three minutes** — a cold tree, a fresh worktree — runs
through `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/forge_wait.py start --log <worktree>/.forge-wait/verify.log -- "$FORGE" verify editor`
as [dispatch briefs](../../references/dispatch-briefs.md) §5 says: the main session adds
`--timeout 7200` before `--` and runs it in the background; a subagent repeats the `wait --log ...`
call it prints while it says `still running` (exit 124). Never poll the log: each look is a
full-context request.

`editor` is the debug, tests-enabled configuration CI runs against. Do **not** pass `--json` here: read
the failing phase's output inline. A failing node's diagnostic prints **whole** in every mode, with
the format/lint/audit diffs, and `--summary` cuts a green run to one tally line per phase.

**New files no longer need staging.** `forge` scopes both format-check and lint to the branch
surface (`--files=branch`), and that selection deliberately folds in untracked, non-ignored files
on top of the diff — see the comment in `Tools/git_utils.py:get_branch_files`. A brand-new
`.cpp`/`.cppm` is therefore in scope before you `git add` it. Staging is still harmless, and
remains the only way to use the opt-in `--staged` scope.

**An empty selection is not a pass.** If the gate reports zero files while you changed C++, that is
a failed run, not a clean one — find out why before believing it.

**An inventory mismatch needs configure.** Adding or deleting a source changes the graph inputs;
configure the intended configuration before building. A failed build is never test evidence: test also
checks successful-build state and the runner refuses stale or foreign binaries.

**Format before building** with `/phoe:format` or `python3 Tools/format.py --files=branch`.
Verify's internal `format-check` only inspects; rewriting sources after a build can invalidate
the binary-staleness check and requires rebuilding.

### 2a. Scope — one verify covers one configuration

`forge verify editor` proves nothing about any other configuration. Most importantly it **does not run
Forge's own trials**, so a change under `Applications/Forge/` can be green here and broken in CI.

- **The local set is `editor`, plus what the change owns.** Always `editor` — it is the coverage
  hub for engine trials. Add the app configuration whose own directory you changed (`vigil`,
  `crucible`, `forge-gui`; `vigil-gui` for `Applications/Vigil/Modules/VigilGUI/`), the plugin
  configuration below for an Editor plugin, and `forge` when the builder, a recipe
  (`Applications/Forge/Recipes/*.recipe.json`) or a module manifest changed. A PR runs a `Test:`
  workflow only when it touches that workflow's paths, and `vigil-gui` builds only in `Nightly`, so
  a change to it has its local verify as its only check before merge.
  **Do not mirror CI's workflows** — repeating them locally costs a cold build per configuration.
  `minimal` stays CI's: it is a cold build in its own tree, and it fails only for a missing
  dependency declaration, which `Nightly` catches.
- **`editor` lists no plugins** (`"plugins": []`), so an agent plugin's trials need the
  configuration that carries it. `InputEditor` is the exception: the Editor manifest requires it,
  so every Editor configuration builds it. Map each `Applications/Editor/Plugins/<Name>` directory to:

  | Directory        | Configuration     |
  |------------------|-------------------|
  | `EditorDispatch` | `editor-dispatch` |
  | `EditorGhost`    | `editor-dispatch` |
  | `EditorVigil`    | `editor-dispatch` |
  | `Symbiote`       | `editor-symbiote` |
  | `Dojo`           | `editor-dojo`     |
  | `InputEditor`    | `editor`          |

  `EditorGhost` and `EditorVigil` have no configuration of their own; `editor-dispatch` carries both. A
  change that **adds or renames a binding**, or touches `EditorDispatch`, also verifies
  `editor-dispatch`: `verify editor` does not build `DispatchBindingTrials`, so it stays green and
  CI reds. CI's `Test: Agent Plugins` workflow builds `editor-dojo`, which carries every plugin
  above.
- A change touching the builder, a recipe or a module manifest needs `"$FORGE" verify forge`
  explicitly, in addition to `editor`: Forge's own trials read them.
- **Adding a module manifest, or an application `requires_module` entry, invalidates Forge's
  module-metadata fixtures** (`Applications/Forge/Trials/CodeGen/Fixtures/expected_modulemetadata_forge_*.cpp`).
  Only `verify forge` builds those trials, so the editor configuration reports green while CI reds.
  Regenerate them with `"$FORGE" regenerate-fixtures`, which renders the same scan the fixture trial
  does, then review the diff — it should show only your change. Build-free pre-check: grep both
  fixtures for the new module name.
- **A change that edits a build configuration must verify that configuration.** Report a
  configuration as verified only when you ran it.
- When reporting verification to a user, a reviewer, or a PR body, name the configurations you
  ran. "Verify passed" without a configuration is not a claim anyone can check.
- **`editor-debug` compiles no trials** (`tests_enabled: false`), nor does `editor-release`, so a
  green debug build says nothing about trial code. When a challenge says "the editor configuration
  in debug", it still means `editor` for anything a trial must prove.

### 2b. Flags, and the failures that are not yours

`forge verify` takes the configuration, `--build-dir`, `--jobs=N`/`-j N` (the cap reaches build, lint and
test), and the verbosity family (`--quiet`, `--summary`). An unknown flag is rejected instantly, so
with output redirected it reads as an empty log rather than a failure.

**Do not wrap forge commands in an external lock.** Forge bounds machine load itself: a run takes a
machine-wide build slot, and every compile and trial inside it holds one slot of the core slot pool,
shared fairly between concurrent runs (`Docs/Forge_DD.md` §7.7). An outside `flock` serializes every
build behind one queue again, and a small rebuild waits out a full verify. `bootstrap.py` is the one
exception: it takes neither slot, so serialize a cold bootstrap with other agents.

Two aborts that are the environment, not the change:

- **The toolchain audit** fails when the host's clang suite falls outside the window in
  `Tools/toolchain.lock.json`. It is a real gate — a `.pcm` is readable only by the clang that wrote
  it — but a drifted host is not a defect in your diff. The Vulkan entry is now a floor rather than
  an exact pin and this host satisfies it, so a brief claiming verify cannot complete here is stale.
- **A lint phase that fails naming one file with `timeout after 300s`** is usually load, not debt.
  Under concurrent agents the victim rotates run to run. Exonerate it by linting the same path alone
  — but not at the base revision if your branch changed the headers that TU includes, since the base
  file may not compile at all and tells you nothing.

**On failure**, re-run only the phase that broke to iterate faster (each maps to a sub-skill):

| Failed phase        | Iterate with                              |
|---------------------|-------------------------------------------|
| configure / build   | `"$FORGE" build editor` (`/phoe:build`)   |
| format-check        | `/phoe:format`, then re-check |
| lint                | `"$FORGE" lint --build-dir=<configured-editor-tree>` (`/phoe:lint`) |
| forbidden-token audit | fix the flagged path/token; see `Docs/ContinuousIntegration.md` |
| toolchain audit     | usually the host outran a pinned SDK version (see §2b); genuinely yours if you edited `Tools/toolchain.lock.json` or a manifest `dependencies` block |
| trial-friend / IO-seam / heap-seam audit | `python3 Tools/audit.py --check=<name>` for its full output (`--list` names the checks) |
| test                | `"$FORGE" test editor --output-on-failure` (`/phoe:test`) |

Re-run `"$FORGE" verify editor` once the phase passes, so the full sequence confirms nothing else
regressed.

**Struct/enum layout changes need a clean build to trust.** When a change alters the in-memory
layout of a struct/enum in a widely-included header, an incremental module build can leave some TUs
on the old layout and produce a *phantom* trial segfault (an ABI/size skew, not a logic bug). For an
authoritative clean run, `"$FORGE" clean editor` first. Treat such a segfault as a build artifact
first, a logic bug second. Clean is destructive: if it refuses or asks about files Forge did not
produce, stop and ask the user, and never add `--force` yourself (see `/phoe:build`).

## 3. Python-only changes

If the diff is 100% Python (touches no C++, build, or test code), the meaningful gates
(format-check, lint) have no C++ surface to act on. For a Python-only change, run the touched tool's
own suite instead — e.g. `python3 -m unittest discover -s Tools/Tests`. Treat "no C++ in scope" as a
clean pass: if `forge verify editor` reports no files for a phase — or errors out because a phase
has an empty C++ set — that is the no-C++ signal, not a real failure.

## 4. Report

Tell the user whether all phases passed or which phase failed (with its inline output), and name
each configuration you ran. If all passed, the work is cleared for a PR.
