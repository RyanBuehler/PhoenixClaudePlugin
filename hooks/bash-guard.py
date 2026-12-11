#!/usr/bin/env python3
"""PreToolUse hook: deny Bash forms the operating guide prohibits.

Covers five rules that are mechanical to check: `git` run after a `cd`,
manufactured machine load, recursive grep/find sweeps of a worktree root,
the `git grep` forms that read as a false miss, and merging a pull request,
which only the user does.
"""

import glob
import json
import os
import re
import shlex
import sys

SEPARATOR = re.compile(r'(&&|\|\||\||;|\n)')
REDIRECT_RE = re.compile(r'^[0-9]*[<>]+&?[0-9-]*$|^&>+$')
ENV_ASSIGNMENT = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*=')
LEADING_ASSIGNMENT = re.compile(
	r"""\s*(?:export[ \t]+)?([A-Za-z_][A-Za-z0-9_]*)=(["']?)/[A-Za-z0-9_./+@-]*\2[ \t]*(?:;|&&|\n)""")
VARIABLE_PATH = re.compile(r'^\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))(?:/.*)?$')
VARIABLES_CD_SETS = {"PWD", "OLDPWD"}
GIT_OPTIONS_TAKING_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"}
HEREDOC_START = re.compile(r"""<<<|<<(-?)[ \t]*(?:'([^'\n]+)'|"([^"\n]+)"|\\?([^\s;&|<>()'"]+))""")
CONTINUING_OPERATORS = ("&&", "||", "|")
SHELLS = {"bash", "sh", "zsh", "dash"}
SHELL_COMMAND_FLAG = re.compile(r'^-[A-Za-z]*c$')
SHELL_OPTION_TAKING_VALUE = re.compile(r'^[-+][A-Za-z]*[oO]$')
LOOP_WORDS = {"for", "while", "until", "select"}
WORDS_BEFORE_COMMAND = {"do", "then", "else", "elif", "if", "!", "{"}
REORDERED_MARKER = ["<loop or function opener>"]

FORK_BOMB = re.compile(r':\s*\(\)\s*\{')
SPINNER = re.compile(r'\bwhile\s+(?::|true|\[\s*1\s*\])\s*;\s*do\s*(?::|true)?\s*;?\s*done\b')
LOAD_COMMANDS = {"stress", "stress-ng"}
FILL_SOURCES = ("/dev/zero", "/dev/urandom", "/dev/random")
PARALLEL_COMMANDS = {"make", "ninja", "forge", "ctest", "cmake"}
PARALLEL_FLAG = re.compile(r'^-j(\d+)$')
PARALLEL_LONG = re.compile(r'^--parallel=(\d+)$')

SWEPT_NAMES = (".forge", ".bootstrap-out", "worktrees")
RECURSIVE_CLUSTER = re.compile(r'^-[A-Za-z]*[rR][A-Za-z]*$')
CONTEXT_FLAG = re.compile(r'^-([ABC]\d*|\d+)$')

MSG_CD_GIT = (
	"Do not combine `cd` and `git` in one command: changing into an untrusted directory\n"
	"before git exposes you to bare-repository attacks. Nothing in this command ran. Drop the `cd`, or\n"
	"write `git -C /absolute/path <args>`. A variable works only when the command opens by setting it\n"
	"to a literal absolute path: `W=/absolute/path; cd $W; git -C $W <args>`."
)
MSG_LOAD = (
	"Manufacturing machine load needs explicit, per-instance permission from the user.\n"
	"Blocked: {what}. The host is shared with the user and with other sessions."
)
MSG_SWEEP = (
	"`{tool}` from this directory also sweeps .forge*/, .bootstrap-out/ and .claude/worktrees/,\n"
	"so deleted symbols still appear. Use `git grep` (tracked files in this worktree only),\n"
	"or exclude all three."
)
MSG_GIT_GREP_CONTEXT = (
	"`git grep` parses a context flag after the pattern as a revision. Put `{flag}` before the pattern."
)
MSG_GIT_GREP_INCLUDE = (
	"`git grep` has no --include. Give a pathspec instead, e.g. `git grep PATTERN -- '*.cppm'`."
)
MSG_GIT_GREP_CHAIN = (
	"`git grep A && git grep B` never runs B after a miss, which reads as a false absence.\n"
	"Chain with `;`."
)
MSG_MERGE = (
	"Only Ryan merges pull requests. Nothing in this command ran. Report the PR as ready and keep\n"
	"watching it with scripts/pr_watch.py until it lands."
)
MERGE_ENDPOINT = re.compile(r'(^|/)pulls/[^/]+/merge$')


def deny(reason):
	print(json.dumps({
		"hookSpecificOutput": {
			"hookEventName": "PreToolUse",
			"permissionDecision": "deny",
			"permissionDecisionReason": reason,
		}
	}))
	sys.exit(0)


def split_everywhere(command):
	"""Return (separator-before, text) pairs, splitting at every separator."""
	parts = SEPARATOR.split(command)
	return [(parts[index - 1] if index else "", parts[index]) for index in range(0, len(parts), 2)]


def heredoc_at(redirect):
	"""Return (strip-tabs, delimiter) for a HEREDOC_START match, or None for `<<<`."""
	delimiter = redirect.group(2) or redirect.group(3) or redirect.group(4)
	return (redirect.group(1) == "-", delimiter) if delimiter else None


def substitution_end(command, index):
	"""Return the index of the `)` closing a `$(` whose body starts at `index`, or -1."""
	contexts = ["("]
	heredocs = []
	while index < len(command):
		char = command[index]
		if char == "\\":
			index += 2
			continue
		redirect = HEREDOC_START.match(command, index) if contexts[-1] == "(" else None
		if redirect:
			if heredoc_at(redirect):
				heredocs.append(heredoc_at(redirect))
			index = redirect.end()
			continue
		if char == "\n" and heredocs and contexts[-1] == "(":
			bodies = read_heredoc_bodies(command, index + 1, heredocs)
			heredocs = []
			if bodies:
				index = bodies[0]
				continue
		if contexts[-1] == '"':
			if char == '"':
				contexts.pop()
			elif command.startswith("$(", index):
				contexts.append("(")
				index += 1
		elif char == "'":
			index = command.find("'", index + 1)
			if index < 0:
				return -1
		elif char in '"(':
			contexts.append(char)
		elif char == ")":
			contexts.pop()
			if not contexts:
				return index
		index += 1
	return -1


def read_heredoc_bodies(command, index, delimiters):
	"""Return (index past the bodies starting at `index`, their text), or None.

	A delimiter with no terminator line is not a heredoc this can trust (`$((1<<n))`).
	"""
	body = []
	for strip_tabs, delimiter in delimiters:
		while True:
			if index >= len(command):
				return None
			line_end = command.find("\n", index)
			line_end = len(command) if line_end < 0 else line_end
			line = command[index:line_end]
			index = line_end + 1
			if (line.lstrip("\t") if strip_tabs else line) == delimiter:
				break
			body.append(line)
	return index, "\n".join(body)


def split_commands(command, nested):
	"""Return (separator-before, text) pairs, splitting only outside quotes.

	Text that runs in its own shell scope goes to `nested`: substitutions inside
	double quotes and a heredoc fed to a shell. Other heredoc bodies are skipped.
	An unbalanced quote is not shell this can read, so that command falls back
	to splitting everywhere.
	"""
	commands = []
	separator = ""
	current = []
	quote = None
	heredocs = []
	heredoc_owners = []
	index = 0
	while index < len(command):
		char = command[index]
		if char == "\\" and quote != "'" and index + 1 < len(command):
			if command[index + 1] != "\n":
				current.append(command[index:index + 2])
			index += 2
			continue
		if quote == '"' and (command.startswith("$(", index) or char == "`"):
			body_start = index + (1 if char == "`" else 2)
			body_end = command.find("`", body_start) if char == "`" else substitution_end(command, body_start)
			if body_end < 0:
				current.append(command[index:])
				quote = None
				break
			nested.append(command[body_start:body_end])
			current.append(command[index:body_end + 1])
			index = body_end + 1
			continue
		if quote:
			if char == quote:
				quote = None
		elif char in "'\"":
			quote = char
		elif char == "#" and (not current or (len(current[-1]) == 1 and current[-1].isspace())):
			end_of_comment = command.find("\n", index)
			if end_of_comment < 0:
				break
			index = end_of_comment
			continue
		else:
			redirect = HEREDOC_START.match(command, index)
			if redirect:
				if heredoc_at(redirect):
					heredocs.append(heredoc_at(redirect))
					heredoc_owners.append(len(commands))
				current.append(redirect.group())
				index = redirect.end()
				continue
			match = SEPARATOR.match(command, index)
			if match:
				text = "".join(current)
				index = match.end()
				at_newline = match.group() == "\n"
				if not (at_newline and not text.strip() and separator in CONTINUING_OPERATORS):
					commands.append((separator, text))
					separator = match.group()
				current = []
				if at_newline and heredocs:
					bodies = read_heredoc_bodies(command, index, heredocs)
					if bodies:
						index, body = bodies
						if any(pipeline_runs_shell(commands, owner) for owner in heredoc_owners):
							nested.append(body)
					heredocs, heredoc_owners = [], []
				continue
		current.append(char)
		index += 1
	if quote:
		return split_everywhere(command)
	commands.append((separator, "".join(current)))
	return commands


def split_pieces(command, nested):
	"""Yield (separator-before, tokens) for each simple command in `command`."""
	pieces = []
	for separator, text in split_commands(command, nested):
		tokens, reordered = simple_command(text)
		if reordered:
			pieces.append(("", REORDERED_MARKER))
		if tokens:
			pieces.append((separator, tokens))
	return pieces


def absolute_path_variables(command):
	"""Return the variables `command` opens by setting to a literal absolute path and never sets again.

	Only the opening run of assignments counts: a later one may be skipped (`false && W=/x`), and an
	empty variable makes `git -C` read the current directory.
	"""
	names = set()
	index = 0
	while match := LEADING_ASSIGNMENT.match(command, index):
		names.add(match.group(1))
		index = match.end()
	# A mention that is not an expansion (`read W`, `for W in`, `W=`) may set the variable again.
	return {name for name in names - VARIABLES_CD_SETS
		if len(re.findall(r'(?<!\$)(?<!\$\{)\b%s\b' % name, command)) == 1}


def is_absolute_path(path, variables):
	if os.path.isabs(path):
		return True
	match = VARIABLE_PATH.match(path)
	return bool(match) and (match.group(1) or match.group(2)) in variables


def git_targets_absolute_path(tokens, variables):
	"""True when a global `-C` before the subcommand names an absolute path."""
	index = 1
	while index < len(tokens) and tokens[index].startswith("-"):
		if tokens[index] == "-C" and index + 1 < len(tokens) and is_absolute_path(tokens[index + 1], variables):
			return True
		index += 2 if tokens[index] in GIT_OPTIONS_TAKING_VALUE else 1
	return False


def strip_compound_openers(tokens):
	"""Return (the command `tokens` runs, whether an opener repeats or defers it)."""
	reordered = False
	while tokens:
		if ENV_ASSIGNMENT.match(tokens[0]) or tokens[0] in WORDS_BEFORE_COMMAND:
			tokens = tokens[1:]
		elif tokens[0] in LOOP_WORDS:
			reordered = True
			tokens = tokens[1:]
		elif tokens[0] == "function":
			reordered = True
			tokens = tokens[2:]
		elif tokens[0].endswith("()"):
			reordered = True
			tokens = tokens[1:]
		elif tokens[1:2] == ["()"] and (len(tokens) == 2 or tokens[2] in ("{", "(")):
			reordered = True
			tokens = tokens[2:]
		elif tokens[0].startswith("("):
			tokens = ([tokens[0][1:]] if len(tokens[0]) > 1 else []) + tokens[1:]
		else:
			break
	return tokens, reordered


def simple_command(text):
	"""Return (the tokens `text` runs, whether an opener repeats or defers them)."""
	try:
		tokens = shlex.split(text.strip().lstrip("({").strip())
	except ValueError:
		return [], False
	return strip_compound_openers([token for token in tokens if not REDIRECT_RE.match(token)])


def is_shell(tokens):
	return bool(tokens) and os.path.basename(tokens[0]) in SHELLS


def pipeline_runs_shell(commands, owner):
	"""True when the pipeline starting at `commands[owner]` contains a shell."""
	for position in range(owner, len(commands)):
		if position > owner and commands[position][0] != "|":
			return False
		if is_shell(simple_command(commands[position][1])[0]):
			return True
	return False


def check_cd_git(command, pieces):
	"""Deny a git command that reads the directory a `cd` entered.

	A plain git is safe only before the first `cd` and before any loop or
	function, whose commands run in a different order than they read.
	"""
	if not any(tokens[0] in ("cd", "pushd") for _, tokens in pieces):
		return
	variables = absolute_path_variables(command)
	unsafe = False
	for _, tokens in pieces:
		if tokens == REORDERED_MARKER or tokens[0] in ("cd", "pushd"):
			unsafe = True
		elif tokens[0] == "git" and unsafe and not git_targets_absolute_path(tokens, variables):
			deny(MSG_CD_GIT)


def shell_argument_texts(pieces):
	"""Return the text each `bash -c` or `eval` in `pieces` hands to a shell."""
	texts = []
	for _, tokens in pieces:
		if tokens[0] == "eval":
			texts.append(" ".join(tokens[1:]))
		elif is_shell(tokens):
			index = 1
			while index < len(tokens) - 1 and tokens[index][:1] in ("-", "+"):
				if SHELL_COMMAND_FLAG.match(tokens[index]):
					texts.append(tokens[index + 1])
					break
				index += 2 if SHELL_OPTION_TAKING_VALUE.match(tokens[index]) else 1
	return texts


def check_load(command, pieces):
	if FORK_BOMB.search(command):
		deny(MSG_LOAD.format(what="fork bomb"))
	if SPINNER.search(command):
		deny(MSG_LOAD.format(what="busy-wait spinner"))
	cpus = os.cpu_count() or 1
	for _, tokens in pieces:
		head = tokens[0]
		if head in LOAD_COMMANDS:
			deny(MSG_LOAD.format(what=head))
		if head == "yes" and "/dev/null" in command:
			deny(MSG_LOAD.format(what="`yes` into /dev/null"))
		if head == "dd":
			sources = [t for t in tokens if t.startswith("if=") and t[3:] in FILL_SOURCES]
			sinks = [t for t in tokens if t.startswith("of=") and t[3:] != "/dev/null"]
			if sources and sinks:
				deny(MSG_LOAD.format(what="dd from " + sources[0][3:] + " to " + sinks[0][3:]))
		if head in PARALLEL_COMMANDS:
			jobs = parallel_jobs(tokens)
			if jobs is not None and jobs > cpus:
				deny(MSG_LOAD.format(what="%s parallelism %d exceeds the host's %d CPUs" % (head, jobs, cpus)))


def parallel_jobs(tokens):
	for index, token in enumerate(tokens):
		match = PARALLEL_FLAG.match(token) or PARALLEL_LONG.match(token)
		if match:
			return int(match.group(1))
		if token in ("-j", "--parallel") and index + 1 < len(tokens) and tokens[index + 1].isdigit():
			return int(tokens[index + 1])
	return None


def sweep_dirs_exist(cwd):
	return (
		os.path.isdir(os.path.join(cwd, ".bootstrap-out"))
		or os.path.isdir(os.path.join(cwd, ".claude", "worktrees"))
		or bool(glob.glob(os.path.join(cwd, ".forge*")))
	)


def excludes_all(text):
	return all(name in text for name in SWEPT_NAMES)


def is_root_target(path, cwd):
	if path in (".", "./"):
		return True
	return os.path.realpath(path) == os.path.realpath(cwd)


def check_sweep(pieces, cwd):
	if not sweep_dirs_exist(cwd):
		return
	for _, tokens in pieces:
		head = tokens[0]
		rest = tokens[1:]
		if head in ("grep", "egrep", "fgrep"):
			recursive = any(RECURSIVE_CLUSTER.match(t) for t in rest if not t.startswith("--")) \
				or "--recursive" in rest or "--dereference-recursive" in rest
			if not recursive:
				continue
			positional = [t for t in rest if not t.startswith("-")]
			has_pattern_flag = "-e" in rest or "-f" in rest
			paths = positional if has_pattern_flag else positional[1:]
			if paths and not any(is_root_target(p, cwd) for p in paths):
				continue
			if excludes_all(" ".join(t for t in rest if "exclude-dir" in t)):
				continue
			deny(MSG_SWEEP.format(tool="grep -r"))
		if head == "find":
			paths = []
			for token in rest:
				if token.startswith("-") or token in ("(", "!"):
					break
				paths.append(token)
			if paths and not any(is_root_target(p, cwd) for p in paths):
				continue
			if excludes_all(" ".join(rest)):
				continue
			deny(MSG_SWEEP.format(tool="find"))


def check_git_grep(pieces):
	previous_was_grep = False
	for separator, tokens in pieces:
		is_grep = tokens[0] == "git" and len(tokens) > 1 and tokens[1] == "grep"
		if is_grep and previous_was_grep and separator == "&&":
			deny(MSG_GIT_GREP_CHAIN)
		previous_was_grep = is_grep
		if not is_grep:
			continue
		args = tokens[2:]
		for token in args:
			if token == "--include" or token.startswith("--include="):
				deny(MSG_GIT_GREP_INCLUDE)
		seen_pattern = False
		skip_next = False
		for token in args:
			if token == "--":
				break
			if skip_next:
				skip_next = False
				seen_pattern = True
				continue
			if token in ("-e", "-f"):
				skip_next = True
				continue
			if CONTEXT_FLAG.match(token):
				if seen_pattern:
					deny(MSG_GIT_GREP_CONTEXT.format(flag=token))
				continue
			if token.startswith("-"):
				continue
			seen_pattern = True


def check_merge(pieces):
	for _, tokens in pieces:
		if not tokens or os.path.basename(tokens[0]) not in ("gh", "gh.exe"):
			continue
		if tokens[1:3] == ["pr", "merge"]:
			deny(MSG_MERGE)
		if tokens[1:2] == ["api"] and any(MERGE_ENDPOINT.search(token) for token in tokens[2:]):
			deny(MSG_MERGE)


def check_scope(command, cwd):
	"""Apply every rule to one shell scope; return the scopes nested in it."""
	nested = []
	pieces = split_pieces(command, nested)
	check_cd_git(command, pieces)
	check_load(command, pieces)
	check_sweep(pieces, cwd)
	check_git_grep(pieces)
	check_merge(pieces)
	return nested + shell_argument_texts(pieces)


def main():
	data = json.load(sys.stdin)
	command = data.get("tool_input", {}).get("command", "")
	cwd = data.get("cwd") or os.getcwd()
	scopes = [command]
	for scope in scopes:
		scopes.extend(check_scope(scope, cwd))
	print("{}")
	sys.exit(0)


if __name__ == "__main__":
	main()
