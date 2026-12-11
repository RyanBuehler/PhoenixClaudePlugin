#!/usr/bin/env python3
"""Wait on an open pull request and exit when it needs the agent.

An agent that has opened a PR starts this with Bash `run_in_background` and carries on; the harness
re-invokes it when the script exits. The script polls GitHub and exits on the first poll that finds
something to act on, printing one line per finding:

  merged <sha>                                   it landed: run challenge workflow §7
  closed without merging                         stop watching and report it
  conflicts with <base>                          merge the base in, push, start the watch again
  CI failed: <workflow> (<conclusion>) run <id>  fix it per /phoe:pr-fixup, push, watch again
  CI passed on <sha>                             report it and watch again
  review activity: <n> new ...                   handle it per /phoe:pr-fixup, watch again

While the PR is still open, the last line is the command that resumes the watch without reporting
the same green run or review activity twice. The script never merges, approves or comments.

  pr_watch.py <pr> [--repo <owner/name>] [--since <iso>] [--green-seen <sha>] [--interval <s>]

CI is read from `gh run list`, not `gh pr checks`, which fails when the token lacks status-check
scope. Exit status: 0 with findings, STILL_OPEN after --max-hours, GH_FAILING when gh keeps failing.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

DEFAULT_INTERVAL_SECONDS = 60
DEFAULT_MAX_HOURS = 168
GH_FAILURE_LIMIT = 10

GH_FAILING = 3
STILL_OPEN = 4

FAILED_CONCLUSIONS = {"failure", "timed_out", "cancelled", "startup_failure", "action_required"}
PASSED_CONCLUSIONS = {"success", "skipped", "neutral"}
PULL_FIELDS = "state,mergeable,mergeCommit,headRefOid,headRefName,baseRefName,comments,reviews"
RUN_FIELDS = "databaseId,headSha,status,conclusion,workflowName"


class GhError(Exception):
	pass


def CreateFetch(repo):
	"""Return a function that runs one `gh` command and parses its JSON output."""
	def Fetch(args):
		command = ["gh", *args] + (["--repo", repo] if repo else [])
		result = subprocess.run(command, capture_output=True, text=True, check=False)
		if result.returncode != 0:
			raise GhError(result.stderr.strip() or f"gh exited {result.returncode}")
		try:
			return json.loads(result.stdout or "null")
		except ValueError as error:
			raise GhError(f"gh printed no JSON: {error}") from error
	return Fetch


def FormatTime(moment):
	return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def GetNow():
	return datetime.now(timezone.utc)


def CountReviewActivity(pull, since):
	# GitHub writes every timestamp as YYYY-MM-DDTHH:MM:SSZ, so the strings compare in time order.
	stamps = [comment.get("createdAt") or "" for comment in pull.get("comments") or []]
	stamps += [review.get("submittedAt") or "" for review in pull.get("reviews") or []]
	return sum(1 for stamp in stamps if stamp > since)


def FindCIFindings(runs, head, green_seen):
	current = [run for run in runs or [] if run.get("headSha") == head]
	failed = [run for run in current
		if run.get("status") == "completed" and run.get("conclusion") in FAILED_CONCLUSIONS]
	if failed:
		return [f"CI failed: {run.get('workflowName')} ({run.get('conclusion')}) run {run.get('databaseId')}"
			for run in failed]
	passed = current and all(
		run.get("status") == "completed" and run.get("conclusion") in PASSED_CONCLUSIONS for run in current)
	if passed and head != green_seen:
		return [f"CI passed on {head}"]
	return []


def Poll(fetch, pr, since, green_seen):
	"""Return (findings, pull) for one look at the PR."""
	pull = fetch(["pr", "view", pr, "--json", PULL_FIELDS])
	state = pull.get("state")
	if state == "MERGED":
		return [f"merged {(pull.get('mergeCommit') or {}).get('oid', '')}"], pull
	if state == "CLOSED":
		return ["closed without merging"], pull
	findings = []
	if pull.get("mergeable") == "CONFLICTING":
		findings.append(f"conflicts with {pull.get('baseRefName')}")
	runs = fetch(["run", "list", "--branch", pull.get("headRefName", ""), "--limit", "50", "--json", RUN_FIELDS])
	findings += FindCIFindings(runs, pull.get("headRefOid"), green_seen)
	activity = CountReviewActivity(pull, since)
	if activity:
		findings.append(f"review activity: {activity} new comment(s) or review(s) since {since}")
	return findings, pull


def FormatResume(args, polled_at, pull, findings, script):
	green_seen = args.green_seen
	if any(finding.startswith("CI passed") for finding in findings):
		green_seen = pull.get("headRefOid")
	parts = [f"python3 {script} {args.pr} --since {polled_at}"]
	if green_seen:
		parts.append(f"--green-seen {green_seen}")
	if args.repo:
		parts.append(f"--repo {args.repo}")
	return "Watch again: " + " ".join(parts)


def Watch(fetch, args, script, sleep=time.sleep, now=GetNow):
	deadline = now().timestamp() + args.max_hours * 3600
	since = args.since or FormatTime(now())
	failures = 0
	while True:
		polled_at = FormatTime(now())
		try:
			findings, pull = Poll(fetch, args.pr, since, args.green_seen)
			failures = 0
		except GhError as error:
			failures += 1
			if failures >= GH_FAILURE_LIMIT:
				print(f"pr_watch: gh failed {failures} polls in a row: {error}")
				return GH_FAILING
			findings = []
		if findings:
			for finding in findings:
				print(f"PR #{args.pr}: {finding}")
			if pull.get("state") == "OPEN":
				print(FormatResume(args, polled_at, pull, findings, script))
			return 0
		if now().timestamp() >= deadline:
			print(f"pr_watch: PR #{args.pr} is still open after {args.max_hours} hours")
			return STILL_OPEN
		sleep(args.interval)


def Main(argv):
	parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
	parser.add_argument("pr", help="the pull request number")
	parser.add_argument("--repo", help="owner/name, when the working directory is not a clone")
	parser.add_argument("--since", help="report review activity after this UTC time (default: now)")
	parser.add_argument("--green-seen", help="a head SHA whose passing CI was already reported")
	parser.add_argument("--interval", type=float, default=DEFAULT_INTERVAL_SECONDS,
		help="seconds between polls")
	parser.add_argument("--max-hours", type=float, default=DEFAULT_MAX_HOURS,
		help="give up after this many hours with the PR still open")
	args = parser.parse_args(argv)
	script = os.path.abspath(__file__).replace("\\", "/")
	return Watch(CreateFetch(args.repo), args, script)


if __name__ == "__main__":
	sys.exit(Main(sys.argv[1:]))
