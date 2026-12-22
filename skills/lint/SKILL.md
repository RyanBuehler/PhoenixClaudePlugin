---
name: lint
description: Run clang-tidy on changed files through Forge.
---

Run clang-tidy on branch-changed C++ files through Forge's `lint` command. It reads the compile
database that `forge configure` and `forge build` emit for the configuration, not the build graph.
If that database is missing or stale, run `"$FORGE" build <configuration>` first.

## 1. Locate the Builder

```bash
forge_bin() {
  [ -x Applications/Forge/.bootstrap-out/forge ] && { echo Applications/Forge/.bootstrap-out/forge; return 0; }
  return 1
}
FORGE=$(forge_bin) || { python3 Applications/Forge/Scripts/bootstrap.py && FORGE=$(forge_bin); }
```

## 2. Lint

```bash
"$FORGE" lint <configuration> [--base=<ref>] [--no-fail-on-uncompiled]
```

This lints the **branch** surface — every C++ file differing from its merge-base with `origin/main`,
staged or not. That is the default (`--files=branch`); `--all` lints the whole repo and `--staged`
narrows to the index. `--base=<ref>` diffs the branch selection against that commit instead of the
merge-base, for example the tip of the PR a stacked branch sits on.

`<configuration>` selects that configuration's own compile database,
`forge-<configuration>.compile_commands.json` in a shared tree, and a configuration that has not
been configured is refused. Without a configuration, lint resolves the sole database; once more
than one tree is configured it needs `--build-dir`.

**An empty run is not a pass.** A `--files=branch` selection holding no C++ reports `SKIPPED`, and
`--staged` over an empty index now *fails* outright ("the index is empty, so no file was
analyzed"). Neither means clean — nothing was examined. Read the file count in the output and
check it against how many files you touched; if it is zero and you changed C++, find out why
before reporting a clean run.

**A changed file the configuration does not compile fails the run** when another configured
configuration compiles it, and the failure names that configuration: run
`"$FORGE" configure <configuration>` if needed, then `"$FORGE" lint <configuration>` for it
(`--path-include` scopes the run to its files). If the file is this configuration's own source,
the database is stale; regenerate it with `"$FORGE" build <configuration>`. A file no configured
configuration compiles, such as another platform's source or a fixture, is named and does
not fail. A whole-tree lint neither reports these files nor fails on them.

`--no-fail-on-uncompiled` prints the same report without failing, for linting one configuration
of several over the same change. `forge verify` and CI pass it, because one configuration cannot
compile a cross-configuration change.

CI lint is a read-only gate on a pull request's changed files: every lane that builds lints them
against its own configuration's compile database, and a finding fails the job.

## 3. Report

Tell the user about any warnings or errors found, or confirm a clean run.
