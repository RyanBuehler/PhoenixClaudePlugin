# Challenge workflow

Steps shared by `/phoe:implement`, `/phoe:bugfix` and `/phoe:execute`. `<kind>` is `challenge` or
`bug`. The branch is `<kind>/<branch-label>` in `.claude/worktrees/<kind>-<branch-label>`, where
`<branch-label>` is the Crucible label cut to the 40-character cap (`references/core-rules.md`
§Branches and worktrees; the hook's refusal names the shortened branch). `--label=` arguments and the PR's
`Crucible:` line keep the full label.

## Contents

1. Bootstrap
2. Detect landed items in review
3. Claim and worktree
4. Acceptance criteria
5. Publish
6. Reconcile siblings and docs
7. After landing
8. Feedback log
9. Confirm new names

## 1. Bootstrap

1. Run `/phoe:build crucible` (builds `crucible` and `crucible-server`; a no-op when current). On a
   version mismatch, stop and report it.
2. Resolve the CLI in every Bash block that calls it. Each block is a fresh shell, and the script
   finds the main checkout's binary from inside a worktree too:
   ```bash
   CRUCIBLE=$(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/crucible_path.py) || exit 1
   "$CRUCIBLE" status
   ```
   The server is user-managed: do not start it. If the CLI cannot reach it, report that and stop.
3. Fetch, never pull. Local `main` is never checked out or written, because parallel sessions
   share it; work from `origin/main`.
   ```bash
   git ls-remote --exit-code origin HEAD >/dev/null 2>&1 && git fetch origin main
   ```
   If origin is unreachable (common in sandboxed containers without credentials), warn once
   ("origin unreachable; working from local main"), read `main` wherever these steps say
   `origin/main`, and continue without retrying.

## 2. Detect landed items in review

Crucible does not notice merges. Before picking the next item, check each one in `review`:

```bash
"$CRUCIBLE" --json <kind> list --status=review
git fetch origin main
gh pr view <review-link-or-branch> --json number,state,mergeCommit
```

An item has **landed** when its PR's `state` is `MERGED` and
`git merge-base --is-ancestor <merge-sha> origin/main` succeeds (a stack layer can read `MERGED`
after landing in its parent branch, not main). Then run §7 without asking, starting with marking it
merged: tracking follows reality, and saga progress counts only `merged`. Anything else (open PR, closed
unmerged, branch gone) stays in `review`. With no PR to check, a commit on `origin/main` naming the
label is evidence to show the user, not proof.

## 3. Claim and worktree

1. `"$CRUCIBLE" <kind> show --label=<LABEL>` and `<kind> comments --label=<LABEL>`; confirm it is
   still `todo` (or a `backlog` one `/phoe:implement` Step 2 accepted), since a parallel session may
   have claimed it. Then check the contract against `origin/main`, because a contract that no longer
   matches main is the commonest cause of wasted review rounds:
   - every `affected_files` path exists there (`git cat-file -e origin/main:<path>`), unless the
     contract says the change creates it;
   - every symbol and mechanism it says it uses or extends exists there under that name
     (`git grep -n -w -F <symbol> origin/main`), and every Forge command and option its verification
     names exists in `origin/main:Applications/Forge`;
   - a saga it names as precedent has the status it claims (`saga show`);
   - its criteria agree with each other, with its comments and, in a saga, with the design log
     (`"$CRUCIBLE" saga comments --label=<SAGA_LABEL>`, the `DESIGN:` entries, §6a), and each trial
     it asks for can reach the code it names. A comment or ruling newer than the description wins;
     name the superseded text and follow it.

   Stop before claiming and ask Ryan about each mismatch, naming the path, symbol or saga. A rename
   he confirms goes into the record (`<kind> update`) and, as a drift note (`old -> new`), under the
   verbatim contract in every brief (dispatch briefs §2).
2. Claim it before creating anything, so a parallel session cannot take it:
   `"$CRUCIBLE" <kind> move --label=<LABEL> active`. If you drop it later, move it back to `todo`.
3. From the main repo root:
   ```bash
   git worktree add .claude/worktrees/<kind>-<branch-label> -b <kind>/<branch-label> <base-ref>
   ```
   `<base-ref>` is `origin/main` unless the skill says otherwise. `git worktree add -b` is the only
   way to create a branch: `branch-worktree-check.py` blocks `git checkout -b`, `git switch -c` and
   `git branch <name>`, and requires the folder to be the branch with `/` as `-`. Do not use
   `EnterWorktree(name=...)`, which picks its own name and base.
4. Enter it with `EnterWorktree(path=<absolute path>)`. In a background session the isolation guard
   refuses native `Write`/`Edit` in a worktree the session has not entered; entering by path keeps
   them working and takes no removal ownership. A relative path resolves against the current
   directory, so from inside one worktree it names a nested one. Nothing stops edits to a previous
   worktree: `ExitWorktree(keep)` before entering the next. Never enter another worktree while a
   subagent is working: the guard then refuses every command that subagent runs, even `pwd`.
5. Bootstrap Forge, which a fresh worktree lacks (`Applications/Forge/.bootstrap-out/forge`):
   ```bash
   python3 ${CLAUDE_PLUGIN_ROOT}/scripts/forge_wait.py start --log <worktree>/.forge-wait/bootstrap.log -- python3 <worktree>/Applications/Forge/Scripts/bootstrap.py
   ```
   Wait for `exited 0` as [dispatch briefs](dispatch-briefs.md) §5 says (the main session adds
   `--timeout 7200` and runs it in the background); do not watch the log. Do not edit the tree or start a build until it
   exits: it bakes the on-disk tree into its binary, and a build against an unfinished bootstrap
   fails with `No such file or directory`, which reads like a broken tree.

## 4. Acceptance criteria

Before review, answer for each criterion from `<kind> show`:

- **Met?** Yes, no or partly.
- **Evidence:** file:line, trial name or command output.
- **Unverifiable?** Flag it for the user (e.g. "feels responsive").

Fix what is unmet and verify again. Check that new public interfaces and non-trivial logic have
trials. Then ask whether each criterion is still the right ask, given the code as it is; a criterion
written before the code was read is a hypothesis. Stop and report a **re-cut candidate**, quoting
the wording, when a criterion:

- names state a placeholder type cannot carry (encoding the absence is the larger diff, thrown away
  when the placeholder is filled in);
- names a consumer that does not exist yet, such as a later challenge in the saga (do not claim it
  met against a stand-in);
- can be met by something obviously wrong: freezing, hiding or disabling the thing it is about.

A criterion you cannot meet is a question for Ryan, never a smaller delivery: do not narrow, skip or
reinterpret one and report it met. Before a question offers an option, read the code that option
depends on, so no option rests on something that does not exist.

Do not silently pick the stronger reading of an ambiguous design doc; that is the owner's question.

## 5. Publish

`push-gate.py` checks git identity and credentials; pushing and opening a PR need no confirmation.

```bash
git push -u origin <kind>/<branch-label>
git diff --shortstat <pr-base>...HEAD   # the "Own change" line
PR_URL=$(gh pr create --head <kind>/<branch-label> --base <pr-base> --title "<title>" --body "$(cat <<'EOF'
## Summary
<2-4 bullets: what the branch does; for a bug, the bug, its root cause and the fix>

Own change: <N> files, +<A>/-<D> vs <pr-base>
Crucible: #<id> <label>
Saga: #<saga-id> <saga-label>
EOF
)")
echo "Opened PR #${PR_URL##*/}: ${PR_URL}"
"$CRUCIBLE" <kind> update --label=<LABEL> --replace-review-link="${PR_URL}"
```

- Every PR targets `main` or is a layer of a **GitHub native stack** whose bottom PR targets
  `main`. Never leave an ordinary PR based on another branch: its Merge button lands it on that
  branch, not main. A branch built on another unmerged branch is a native stack layer: open it with
  `--base <parent-branch>` and link it at once (`gh stack link <parent-pr> <child-pr>`,
  bottom to top, PR numbers not branches), then confirm the stack with `gh stack view`. A stack is
  linear: one parent per layer, no forks; a second branch on the same parent stacks on the first.
  If the stack cannot be linked (no `gh stack` extension, a fork, a link refusal), do not open the
  child PR: push the branch and open it against `main` once the parent lands. A PR against main
  that carries an unmerged branch would show the whole stack to the reviewer. Lifecycle follows
  [parallel integration](parallel-integration.md). Before opening, confirm the shortstat counts
  only this branch's work.
- Add a line reading `Trials: full` to the body when the change reaches past the modules it edits;
  CI otherwise runs only those modules' trials ([verify](../skills/verify/SKILL.md) §2c).
- The trailers are mandatory. Drop `Saga:` for an orphan or a bug. A PR carrying several items lists
  them all (`Crucible: #<id-1> <label-1>, #<id-2> <label-2>`) and records the link on each.
- Trust output, not exit codes. `gh pr create` can fail with HTTP 503 after creating the PR, so grep
  its output for a URL and check `gh pr list --head <branch>` before retrying; a blind retry
  duplicates the PR. `git ls-remote origin <branch>` says whether a push landed; the
  `origin/<branch>` tracking ref can be stale.
- Before reporting a PR ready, `git fetch origin main` and test its merge
  (`git merge-tree --write-tree origin/main <branch>`, against the parent branch for a stack layer;
  exit 1 is a conflict, any other nonzero exit an error). Report its mergeability with the
  `origin/main` SHA you checked: a PR reported green and mergeable goes stale as main moves.
- Call it **PR #<N>** in narration and reports, never a bare URL.
- Never open a PR as a draft: a draft does not run CI.
- Then remove only the worktree (`ExitWorktree(keep)` first if you are in it). The branches carry the
  open PR. Later fixes for review comments, conflicts or CI use `/phoe:pr-fixup`.

### Watch until it lands

Once the PR is open, the session that opened it watches it until it lands or closes, the way
`/steward` would (a skill agents cannot start). Start one watch per open PR with Bash
`run_in_background` and go on with other work; the harness wakes the session when it exits:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/pr_watch.py <N> --repo <owner/name>
```

It exits on the first finding and, while the PR is open, prints the command that resumes the watch
without repeating what it already reported. Act on each finding, then resume:

- `merged <sha>`: prove landing (§2; a stack layer can merge into its parent branch) and run §7.
- `closed without merging`: stop and report it.
- `CI failed`: read `gh run view <id> --log-failed`. Fix a failure the branch causes per
  `/phoe:pr-fixup`, without a verify (the push re-runs CI). A runner fault or a failure main also
  has is reported, not fixed; `gh run rerun <id> --failed` once if it looks transient.
- `conflicts with <base>`: merge the base in per `/phoe:pr-fixup` and push.
- `review activity`: handle it per `/phoe:pr-fixup`; replies stay drafted for Ryan.
- `CI passed`: report the PR ready, with the mergeability check above.

After two fix rounds on one PR, stop: report what is left and end its watch; a later session's §2
still detects the landing. A watch that ends `STILL_OPEN` (a week) or `GH_FAILING` is reported,
not restarted. Where a background command cannot run, a timer (`ScheduleWakeup`, `Monitor`) may
poll the same script instead. Never merge, approve or enable auto-merge: only Ryan merges, and
`hooks/bash-guard.py` refuses `gh pr merge`.

## 6. Reconcile siblings and docs

Work can leave later challenges and design docs naming things it renamed. Three passes: at
decision time, whenever Ryan rules on a design change (§6a); pre-merge, against the committed diff
once review passes; and the authoritative pass against the merged diff (§7). This step edits
metadata and docs only, never the implementation.

### 6a. At decision time

When Ryan rules on a design change mid-challenge (an AskUserQuestion answer that drops, renames or
replaces a mechanism, or a rewritten acceptance criterion), reconcile before writing more code; do
not wait for the pre-merge pass.

1. Record the ruling on the challenge (comment; rewrite the criteria it changes).
2. Post it to the saga's design log, one line:
   `"$CRUCIBLE" saga comment --label=<SAGA_LABEL> --body="DESIGN: <old> -> <new>. Why: <reason>. From #<id> <label>, Ryan <date>."`
3. Find the linked open work with one list call and a term match; read only the hits. Linked means
   later challenges in this saga, and any open challenge (any saga or orphan) blocked on this one
   or naming its label or ID. Match singular and plural forms of each changed term. Do not scan
   every challenge.
4. Fix stale text in the hits and in the saga description, and comment on each changed challenge
   (§6b steps 3-4). Report what changed, or "none stale".

### 6b. Pre-merge and post-merge passes

1. List the open siblings after this one (`"$CRUCIBLE" --json saga show --label=<SAGA_LABEL>`, todo
   and blocked; none for an orphan), read each (`challenge show --label=<SIBLING>`), and grep the
   `docs/` design and spec files.
2. Look for renamed types, functions or files; moved or split files; changed signatures or
   parameters; shifted module boundaries; replaced concepts.
3. Fix only what is stale: `"$CRUCIBLE" challenge update --label=<SIBLING> --<field>=...`
   (`--help` lists the fields). A doc fix rides this branch pre-merge; post-merge the branch is gone,
   so file a docs-reconcile challenge with `/phoe:plan`.
4. Comment on every open challenge, sibling or orphan, whose ground the work moved:
   `"$CRUCIBLE" challenge comment --label=<OTHER> --body="<what moved to what; behaviors since that must not be dropped>"`.
   The edit fixes the words; only the comment tells its implementer the ground moved.
5. A sibling whose scope is broken, not merely renamed, is not rewritten: flag it for re-plan (and
   block it post-merge).
6. Report which siblings and docs changed (and which fields), or "none stale". The line is required,
   so a skipped pass shows.

## 7. After landing

Whichever session proves landing (§2, or the §5 watch) does this.

1. `"$CRUCIBLE" <kind> move --label=<LABEL> merged`. This archives it;
   `<kind> unarchive --label=<LABEL>` restores it to `todo`. If that completes the saga, post a
   design-shift summary on it: collect the `DESIGN:` log entries (§6a) into one saga comment
   headed `DESIGN SHIFTS:`, grouped by subject, each with the challenge that ruled it, or
   "none" when the log is empty. Show it to the user.
2. Run §6 against the merged diff.
3. If an open PR is based on this branch (`gh pr list --base <kind>/<branch-label>`), retarget it
   (`gh pr edit <N> --base main`) before deleting the branch.
4. Clean up from the main checkout per `references/concluding-work.md`, skipping what is gone
   (`ExitWorktree(keep)` first if you are in the worktree):
   ```bash
   git worktree remove .claude/worktrees/<kind>-<branch-label>
   git branch -D <kind>/<branch-label>
   git push origin --delete <kind>/<branch-label>
   git fetch --prune origin
   ```

## 8. Feedback log

Collect every subagent's `## Workflow Friction` section and add your own: what slowed this run
(missing context, ambiguous spec, undocumented convention, tooling or guard trouble, context
bloat). If every section is `none`, write nothing. Otherwise copy the items verbatim, without
summarizing or filtering, and omit agents that reported `none`:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/append_feedback.py --run "/phoe:<skill> <args>" <<'EOF'
### Orchestrator
- <item>

### Challenge: <label> (adversarial-reviewer)
- <item>
EOF
```

Head your own section with your role (`Orchestrator`, `Implementer`) and each subagent's as
`<Kind>: <label> (<role>)`, where the role is implementer, test-engineer, spec-reviewer,
quality-reviewer, adversarial-reviewer or `fix pass, round <N>`. The script adds the
`## <date> - <run>` heading and appends to `.claude/AGENT_FEEDBACK.md` in the main checkout
(resolved from git, so it works from a worktree), creating the log if needed and never rewriting
earlier entries. Use it rather than `Write`/`Edit`, which the isolation guard can refuse in a
background session; `hooks/bash-guard.py` has no heredoc rule.

## 9. Confirm new names

Keep implementing with your best name, then get Ryan's confirmation before the final verify, so the
verify covers any rename. This covers names the work adds to production code (types, functions,
modules, flags, JSON keys, refusal text). Names used only in trials need no confirmation.

1. Collect each name with what it names and its runner-up (an implementer reports them under
   `## Names Pending Confirmation`), and each word in it that is neither approved nor banned
   ([core rules](core-rules.md)) with why it fits and whether to approve it everywhere or for one
   module. Add every `SIGNOFF` the naming gate reports, its `Scope::Name` with the sense the code
   means; the run never stopped for one, so this is where it is asked.
2. Optionally dispatch one read-only Sonnet subagent (`model: "sonnet"`) with that list,
   `Docs/StyleGuide.md` §Naming a new symbol and `Docs/Lexicon.md`, to recommend the best name for
   each.
3. Ask Ryan with AskUserQuestion, public and wire-visible names first, the best candidate as the
   recommended option (core rules §Conduct says what counts as an answer). The `SIGNOFF` names go
   in the same round: sign off as written, or a rename.
4. Apply each rename on the branch by hand, never with a bulk regex, and commit an approved word's
   `Docs/ApprovedTerms.txt` line on the branch. A signed-off name gets its
   `Scope::Name  # <sense>` line in `Docs/NamingSignoffs.txt`, kept sorted; a rejected one is renamed. A name added by a later review fix is confirmed the
   same way before the push; rebuild and re-run the trials it touches.
   Run `python3 Tools/Audit/naming.py` after every rename and before the commit; a name it flags
   is renamed, or proposed to Ryan if it is an unapproved word, never exempted.
5. If Ryan does not answer this session, open the PR (not as a draft) with
   `**Names pending Ryan's confirmation; do not merge yet.**` as its body's first line, comment
   each name (`SIGNOFF` names included, unrecorded) on its challenge as pending Ryan's
   confirmation, and lead the run's report with them. An unrecorded `SIGNOFF` fails CI
   (`--require-signoffs`) until his answer is applied; when the watch reports that failure, leave
   it unfixed and end the watch.
