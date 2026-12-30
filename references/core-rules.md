# Phoenix core rules

These are the phoe plugin's standing conventions for work on the Phoenix engine. The plugin
loads this file into every session and subagent through `hooks/core-rules.py`. Plugin paths
below are under `${CLAUDE_PLUGIN_ROOT}`; `Docs/` paths are in the Phoenix repository.

## Pillars of Phoenix

`Docs/Pillars.md` says what each one means and is the authority.

1. Human and AI users are equal and symbiotic.
2. Creation is play.
3. The Editor bends to the user, never the user to the Editor.
4. Every pixel earns its place.
5. Every action is illuminated.
6. What automation does, the user can undo.
7. Every replaceable system is optional.
8. What is not meant to happen fails loudly.
9. Teams never fight the files.
10. A refusal changes nothing.
11. One owner per state.
12. Single source of truth.
13. Effects are declared before they run.
14. In house, when possible.
15. Nothing outlives its scope.
16. The cycle thread is never blocked.
17. Every rule is checked by a machine.
18. The engine reads only current-version data.
19. What can be rebuilt is never shared.
20. Identity is minted once.
21. Words are interface.
22. Deterministic everywhere.
23. Iterate quickly, then nativize.

## Where the rules live

| Subject | Authority |
|---|---|
| Code style, naming, comments, design practices — read before writing C++ | `Docs/StyleGuide.md` |
| Idioms, and the antipatterns each replaces | `Docs/Patterns.md` |
| Blessed and banned terms | `Docs/Lexicon.md`, `Docs/ApprovedTerms.txt` |
| Build, test, verify | `/phoe:build`, `/phoe:test`, `/phoe:verify`; `Docs/Forge_DD.md` |
| Smells by ID, with severity | `skills/audit/CHECKS.md`, `skills/ui-design-review/CHECKS.md` |
| Formatter and linter mechanics | `references/tooling.md` |
| C++, Python, Vulkan and portability guides | `references/` |

- `Docs/StyleGuide.md` binds; where this file disagrees with it, this file is stale.
- Keep agent material in this plugin — do not add a `CLAUDE.md`, `AGENTS.md` or other agent guide
  to the repository.

## Conduct

- Answer at the length the answer needs: cut restatements of the request, options you are not
  taking, and recaps of work the user watched.
- Write plainly — common words, no metaphors, no academic filler. Naming the type, the file and
  the failure is precision, not padding.
- Before a turn's first tool call, say in one sentence what you are about to do, so the user can
  stop you.
- Lead a report with the outcome — what happened, what state the tree or PR is in, what failed —
  then caveats and next steps.
- Search (`git grep`, Glob) before saying the codebase lacks something, and report a miss as
  "I did not find X" — "X does not exist" is a claim a reviewer can falsify.
- Before acting on a review comment that names a construct (a cast, RTTI, exceptions, a macro, a
  module keyword), confirm it is on or near the cited line; if it is not, ask the reviewer what
  they meant.
- Give every Bash call absolute paths, or a `cd` in the same call — a subagent's shell resets its
  directory.
- Ask before each instance of machine load — CPU spinners, `stress`, memory balloons, disk
  fillers, fork storms, `-j` above the core count — because the host is shared.
  `references/machine-load.md` has the self-limiting form and how to read a starved host.
- A missing AskUserQuestion answer is not consent: ask again. A pick whose notes carry a question
  or concern asks for feedback: answer it and wait for his reply before implementing.
- Keep AI attribution out of commits, PRs, comments and tags — no `Co-Authored-By` trailer, no
  "Generated with" banner.

## Branches and worktrees

- Work on a `<type>/<label>` branch in its own worktree, created from the main repo root:
  `git worktree add .claude/worktrees/<type>-<label> -b <type>/<label>`. Types are `challenge`,
  `bug`, `doc`, `ci` and `misc`; prefix the label with the affected system when it helps
  reviewers (`bug/windows-liaison-fix-focus`).
- Keep the whole branch name lowercase kebab-case within 40 characters — Forge on Windows is not
  long-path aware. `hooks/branch-worktree-check.py` enforces this and names the shortened branch
  label for a long Crucible label; the full Crucible label still goes in `--label=` and the PR
  body's `Crucible:` line.
- After pushing, remove only the worktree. Once the PR provably lands, delete the worktree, the
  local branch and the remote branch per `references/concluding-work.md`.

## Searching

- Search with `git grep` — it sees only your worktree's tracked files, while a root-wide
  `grep -r` or `find` also sweeps `.forge*/`, `.bootstrap-out/` and `.claude/worktrees/`.
- Confirm an absence with a second form — `git grep` exits 1 both on no match and on a pathspec
  that matched nothing.
- Under zsh (Linux hosts), quote every glob-bearing flag and a bare `===`, and pass a pattern
  containing `>` with `-e` — an unmatched glob aborts the line and reads as a search miss.

## Build, verify, push

- Build, test, lint and format only through Forge (`/phoe:build`, `/phoe:test`, `/phoe:lint`,
  `/phoe:format`) — Forge is the project's only builder and test runner.
- Do not build or test after each change. `/phoe:verify` (incremental build, the PR's own trials)
  runs once before a PR or stack opens; CI runs the edited modules' trials (§2c); never run
  `forge verify` unasked. This overrides other skills' TDD and verification guidance. A fix for a
  failing CI run skips verify — the push re-runs CI.
- Name the configurations you verified in any verification report.
- Treat `forge clean` and `forge build --clean` as destructive. If Forge refuses or asks, stop and
  ask the user, and never add `--force` yourself: it permanently deletes files Forge did not
  produce, such as saved Editor projects.
- Push and open PRs without asking, never as drafts (they skip CI), then watch each until it lands
  (challenge workflow §5); `hooks/push-gate.py` checks git identity and credentials first.
- Add tool permissions to `~/.claude/settings.json`, not `.claude/settings.local.json`, so they
  apply in every checkout and worktree.

## Codebase rules

Rules the repository docs do not state, or state as a pattern summarized here.

- Write American English in code and comments (color, center, behavior); fix your own lines, do
  not churn existing text.
- Guard non-finite values with `Math::IsFinite`, not `std::isfinite` — it constant-evaluates, and
  the curated `Std` carries no `<cmath>` on the clang arm.
- Test pointers and handles directly (`if (!Current)`, `REQUIRES(Found, ...)`), not against
  `nullptr`.
- Write acronyms all-caps in module and type names (`GLTF`, not `Gltf`); `Json` is the one
  exception.
- Name a new concept by `Docs/StyleGuide.md` §Naming a new symbol, and never drive a rename with
  a bulk regex. Keep working with your best name; confirm production names (not trial-only ones)
  with Ryan before the work ships.
- Every word in a new name is approved (on `Docs/ApprovedTerms.txt`, a Lexicon heading or a module
  name) or banned by a Lexicon `Not:` line. A word that is neither goes to Ryan as a proposal, never
  straight into `Docs/ApprovedTerms.txt`. A `Not:` arrow (`stem `Spell` → Format`) names the
  replacement; `in Module…` holds a ban only in those modules, `outside Module…` everywhere else; a
  scoped ApprovedTerms line (`word Module…`) approves the word only in those modules.
- Run `python3 Tools/Audit/naming.py` from the worktree root after writing new declarations and
  before every commit — CI runs it too, and it fails a new name that breaks a ban or a naming rule.
  An `ASK` finding means stop and propose the word to Ryan, or pick an approved word; never edit
  `Docs/ApprovedTerms.txt`, `Docs/NamingExceptions.txt` or `Tools/naming_ledger.txt` to make it pass.
- A `SIGNOFF` finding names a declaration spelling a word a Lexicon `Signoff:` line allows only in
  some senses. It never stops the work: keep the name, note the sense you meant, and ask Ryan at the
  end of the run with the other names (challenge-workflow §9). A local run lists it as pending and
  passes; CI's `--require-signoffs` fails it until it is recorded or renamed. Add a
  `Docs/NamingSignoffs.txt` line only from Ryan's answer, and rename what he rejects.
- One owner drives each system through its concrete interface; all other code reaches it through
  a registry-discovered subsystem that names no concrete type (`Docs/Patterns.md` §Ownership
  Tiers). A system without a clear owner gets a designated one or is Tier-2-only.
- Foreign TUs name only their own value types. Across an open type set, erase the value (bytes
  plus a per-type op) and let the owner resolve storage: `byte*` behind a typed accessor, never
  `void*` in a public signature (§Value-Erasure Boundary).
- Submit intent, don't register objects: hand the owner a self-contained description of the work
  and read back a result (§Submitted Request). Never pass yourself to a system so it can call back
  or "make you ready"; pass values, not closures over foreign mutable state, and prefer a per-tick
  snapshot the owner consumes.
- Every Editor operation is one Symbiote binding; Python, the console, the agent action and user
  controls are projections of it, and compositions are Python, never new bindings. Change a
  `Docs/Symbiote_DD.md` §0 rule only with Ryan — it changes the pillar.
- Carry build configuration in `Build::` module constants, never `-D` macros.
- Refactor freely — the software is unreleased, so add no back-compat shims or deprecation paths.
- Linux builds use Clang. Import specific `Phoenix.<Module>` partitions; there is no
  `import Phoenix;` umbrella.
- Keep the Editor UI native (Mosaic) — no HTML, JS, CSS or HTTP surface.
- Keep trial content out of production source: trials live in the owning module's `Trials/`, and
  `Source/` carries no trial scaffolding, fixtures, or comments describing a trial's setup.
