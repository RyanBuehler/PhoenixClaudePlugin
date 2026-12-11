#!/usr/bin/env python3
"""Unit tests for scripts/pr_watch.py.

GitHub is replaced by a scripted fetch that returns one canned answer per poll, and time by a fake
clock, so each case runs in milliseconds and needs no network.
"""

import argparse
import importlib.util
import io
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "pr_watch.py"
spec = importlib.util.spec_from_file_location("pr_watch", SCRIPT)
watch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watch)

HEAD = "a" * 40
OLD_HEAD = "b" * 40
START = datetime(2026, 12, 11, 20, 0, 0, tzinfo=timezone.utc)


def CreatePull(**fields):
	pull = {"state": "OPEN", "mergeable": "MERGEABLE", "headRefOid": HEAD, "headRefName": "challenge/x",
		"baseRefName": "main", "comments": [], "reviews": []}
	pull.update(fields)
	return pull


def CreateRun(sha=HEAD, status="completed", conclusion="success", name="Linux", number=1):
	return {"headSha": sha, "status": status, "conclusion": conclusion, "workflowName": name,
		"databaseId": number}


class ScriptedGitHub:
	"""Answers each poll with the next (pull, runs) pair; a pair may be an exception to raise."""

	def __init__(self, polls):
		self.polls = list(polls)
		self.pull = None

	def __call__(self, args):
		if args[0] == "pr":
			answer = self.polls.pop(0) if len(self.polls) > 1 else self.polls[0]
			if isinstance(answer, Exception):
				raise answer
			self.pull, self.runs = answer
			return self.pull
		return self.runs


class FakeClock:
	def __init__(self):
		self.moment = START

	def Now(self):
		return self.moment

	def Sleep(self, seconds):
		self.moment += timedelta(seconds=seconds)


def Arguments(**overrides):
	values = {"pr": "5047", "repo": None, "since": None, "green_seen": None, "interval": 60.0,
		"max_hours": 168.0}
	values.update(overrides)
	return argparse.Namespace(**values)


def RunWatch(polls, **overrides):
	clock = FakeClock()
	out = io.StringIO()
	with redirect_stdout(out):
		code = watch.Watch(ScriptedGitHub(polls), Arguments(**overrides), "pr_watch.py", clock.Sleep, clock.Now)
	return code, out.getvalue()


class PrWatchTests(unittest.TestCase):

	def test_a_merged_pull_request_reports_its_merge_commit_and_no_resume_line(self):
		code, out = RunWatch([(CreatePull(state="MERGED", mergeCommit={"oid": "c0ffee"}), [])])
		self.assertEqual(code, 0)
		self.assertIn("PR #5047: merged c0ffee", out)
		self.assertNotIn("Watch again", out)

	def test_a_closed_pull_request_is_reported(self):
		code, out = RunWatch([(CreatePull(state="CLOSED"), [])])
		self.assertEqual(code, 0)
		self.assertIn("closed without merging", out)

	def test_quiet_polls_keep_waiting_until_something_happens(self):
		pending = (CreatePull(), [CreateRun(status="in_progress", conclusion="")])
		failed = (CreatePull(), [CreateRun(conclusion="failure", number=9)])
		code, out = RunWatch([pending, pending, failed])
		self.assertEqual(code, 0)
		self.assertIn("CI failed: Linux (failure) run 9", out)
		self.assertIn("Watch again: python3 pr_watch.py 5047 --since 2026-12-11T20:02:00Z", out)

	def test_a_failure_on_an_older_head_is_not_reported(self):
		runs = [CreateRun(sha=OLD_HEAD, conclusion="failure"), CreateRun(status="queued", conclusion="")]
		code, out = RunWatch([(CreatePull(), runs)], max_hours=0)
		self.assertEqual(code, watch.STILL_OPEN)
		self.assertNotIn("CI failed", out)

	def test_a_conflict_is_reported(self):
		code, out = RunWatch([(CreatePull(mergeable="CONFLICTING"), [])])
		self.assertEqual(code, 0)
		self.assertIn("conflicts with main", out)

	def test_passing_ci_is_reported_once_and_the_resume_line_remembers_it(self):
		code, out = RunWatch([(CreatePull(), [CreateRun(), CreateRun(name="Windows", conclusion="skipped")])])
		self.assertEqual(code, 0)
		self.assertIn(f"CI passed on {HEAD}", out)
		self.assertIn(f"--green-seen {HEAD}", out)
		code, out = RunWatch([(CreatePull(), [CreateRun()])], green_seen=HEAD, max_hours=0)
		self.assertEqual(code, watch.STILL_OPEN)
		self.assertNotIn("CI passed", out)

	def test_only_review_activity_after_since_is_reported(self):
		pull = CreatePull(comments=[{"createdAt": "2026-12-11T19:00:00Z"}],
			reviews=[{"submittedAt": "2026-12-11T21:00:00Z"}, {"submittedAt": None}])
		code, out = RunWatch([(pull, [])], since="2026-12-11T20:00:00Z")
		self.assertEqual(code, 0)
		self.assertIn("review activity: 1 new comment(s) or review(s)", out)

	def test_gh_failing_every_poll_gives_up(self):
		code, out = RunWatch([watch.GhError("HTTP 502")])
		self.assertEqual(code, watch.GH_FAILING)
		self.assertIn("HTTP 502", out)

	def test_one_gh_failure_is_retried(self):
		code, out = RunWatch([watch.GhError("HTTP 502"), (CreatePull(state="CLOSED"), [])])
		self.assertEqual(code, 0)
		self.assertIn("closed without merging", out)

	def test_the_resume_line_carries_the_repository(self):
		code, out = RunWatch([(CreatePull(mergeable="CONFLICTING"), [])], repo="RyanBuehler/Phoenix")
		self.assertIn("--repo RyanBuehler/Phoenix", out)


if __name__ == "__main__":
	unittest.main()
