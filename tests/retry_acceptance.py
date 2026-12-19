"""Exercise the shared retry checkpoint reader through its shipped CLI."""

import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
RETRY_STATE = ROOT / "skills/ai-workflow/scripts/retry_state.py"


def fingerprint(value):
    return "sha256:" + hashlib.sha256(value.encode()).hexdigest()


def attempt(sequence, round_number, evidence, *, scope="ticket", ticket=42,
            outcome="fail", retry_of=None):
    result = {
        "sequence": sequence,
        "roundNumber": round_number,
        "scope": scope,
        "ticket": ticket,
        "outcome": outcome,
        "evidenceFingerprint": fingerprint(evidence),
    }
    if retry_of is not None:
        result["retryOf"] = retry_of
    return result


class RetryAcceptance(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.checkpoint = Path(directory.name) / "run.json"

    def check(self, rounds, *, scope="ticket", ticket=42, expected=None, invalidate=None, **evidence):
        data = {"roundLedger": rounds, **evidence}
        original = json.dumps(data, indent=2).encode()
        self.checkpoint.write_bytes(original)
        command = [sys.executable, str(RETRY_STATE), str(self.checkpoint),
                   "--scope", scope]
        if ticket is not None:
            command.extend(["--ticket", str(ticket)])
        if invalidate is not None:
            command.extend(["--invalidate-accepted", invalidate])
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(self.checkpoint.read_bytes(), original)
        self.assertNotIn("Traceback", result.stderr)
        if expected is None:
            self.assertNotEqual(result.returncode, 0, result.stdout)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["attempts"], expected[0])
        if expected[1] is not None:
            self.assertEqual(report["remainingRetries"], expected[1])
        self.assertEqual(report["nextAction"], expected[2])

    def test_first_attempt_and_three_automatic_retries(self):
        rounds = []
        self.check(rounds, expected=(0, 3, "initial"))
        for number in range(1, 5):
            rounds.append(attempt(number, number, str(number),
                                  retry_of=number - 1 if number > 1 else None))
            self.check(rounds, expected=(number, min(3, 4 - number),
                                         "retry" if number < 4 else "exception"))


    def test_no_progress_stops_even_when_budget_remains(self):
        first = attempt(1, 1, "same blocker")
        second = attempt(2, 2, "same blocker", retry_of=1)
        self.check([first, second], expected=(2, None, "exception"))
        different = attempt(2, 2, "new evidence", retry_of=1)
        repeat = attempt(3, 3, "same blocker", retry_of=2)
        self.check([first, different, repeat], expected=(3, None, "exception"))
        self.check([first, second, repeat])

    def test_fast_workflow_resumes_with_same_attempt_and_budget(self):
        rounds = [
            attempt(1, 1, "check failed", scope="fast", ticket=None),
            attempt(2, 2, "interrupted while verifying", scope="fast",
                    ticket=None, outcome="interrupted", retry_of=1),
        ]
        # The deterministic reader re-derives the budget from history. The
        # opaque authority and baseline records are untouched evidence only.
        self.check(rounds, scope="fast", ticket=None, expected=(2, 2, "retry"),
                   approvals={"execution": "previous-task-reference"},
                   workspaceBaseline={"baseCommit": "a" * 40}, remainingRetries=3)
        self.check(rounds, scope="fast", ticket=None, expected=(2, 2, "retry"))
        rounds.append(attempt(3, 3, "verified", scope="fast", ticket=None,
                              outcome="pass", retry_of=2))
        self.check(rounds, scope="fast", ticket=None, expected=(3, None, "accepted"))
        rounds.append(attempt(4, 4, "again", scope="fast", ticket=None, retry_of=3))
        self.check(rounds, scope="fast", ticket=None)

    def test_full_workflow_preserves_independent_ticket_and_feature_counts(self):
        rounds = [
            attempt(1, 1, "first"),
            attempt(2, 1, "first", ticket=43),
            attempt(3, 2, "second", retry_of=1),
            attempt(4, 2, "verified", ticket=43, retry_of=2, outcome="pass"),
            attempt(5, 1, "first", scope="feature", ticket=None),
        ]
        self.check(rounds, expected=(2, 2, "retry"))
        self.check(rounds, ticket=43, expected=(2, None, "accepted"))
        self.check(rounds, scope="feature", ticket=None, expected=(1, 3, "retry"))
        self.check(rounds, ticket=44, expected=(0, 3, "initial"))
        self.check(rounds, ticket="#42", expected=(2, 2, "retry"))

    def test_resume_fails_closed_for_incomplete_or_inconsistent_history(self):
        first = attempt(1, 1, "old evidence")
        second = attempt(2, 2, "new evidence", retry_of=1)
        for mutation in (
            {"sequence": 3},
            {"roundNumber": 1},
            {"roundNumber": 3},
            {"retryOf": 2},
            {"scope": "unknown"},
            {"evidenceFingerprint": "not-a-hash"},
            {"outcome": "unknown"},
            {"sequence": True},
        ):
            with self.subTest(mutation=mutation):
                self.check([first, {**second, **mutation}])
        for name in ("sequence", "roundNumber", "outcome", "evidenceFingerprint"):
            with self.subTest(missing=name):
                legacy = copy.deepcopy(first)
                del legacy[name]
                self.check([legacy])

        rounds = [attempt(n, n, str(n), retry_of=n - 1 if n > 1 else None)
                  for n in range(1, 6)]
        self.check(rounds)
        self.check([first], activeRound={"sequence": 2, "scope": "ticket"})

    def test_parallel_active_rounds_consume_distinct_scopes_until_join(self):
        closed = [attempt(1, 1, "failed")]
        active = [
            {"sequence": 2, "roundNumber": 2, "scope": "ticket", "ticket": 42, "retryOf": 1},
            {"sequence": 3, "roundNumber": 1, "scope": "ticket", "ticket": 43},
        ]
        self.check(closed, ticket=44, expected=(0, 3, "initial"), activeRounds=active)
        self.check(closed, ticket=42, activeRounds=active)
        self.check(closed, ticket=43, activeRounds=active)
        self.check(closed, scope="feature", ticket=None, activeRounds=active)
        self.check(closed, scope="fast", ticket=None, activeRounds=active)
        for invalid in (
            [active[0], {**active[1], "ticket": "#42", "roundNumber": 2}],
            [active[0], {**active[1], "sequence": 4}],
            [{**active[0], "roundNumber": 1}, active[1]],
            [{**active[0], "scope": "feature", "ticket": None}, active[1]],
        ):
            self.check(closed, ticket=44, activeRounds=invalid)

    def test_parallel_active_rounds_reject_unapproved_or_exhausted_retries(self):
        passed = attempt(1, 1, "verified", outcome="pass")
        active = {"sequence": 2, "roundNumber": 2, "scope": "ticket",
                  "ticket": 42, "retryOf": 1}
        self.check([passed], ticket=44, activeRounds=[active])
        failed = attempt(1, 1, "failed")
        self.check([failed], ticket=44,
                   activeRounds=[{**active, "retryOf": 3}])
        rounds = [attempt(n, n, str(n), retry_of=n - 1 if n > 1 else None)
                  for n in range(1, 5)]
        exhausted = {**active, "sequence": 5, "roundNumber": 5, "retryOf": 4}
        self.check(rounds, ticket=44, activeRounds=[exhausted])
        self.check(rounds, ticket=44, activeRounds=[{
            **exhausted, "manualApprovalReference": "exception-approval"
        }], expected=(0, 3, "initial"))

    def test_exception_continuation_requires_a_separate_reference(self):
        rounds = [
            attempt(1, 1, "same blocker"),
            attempt(2, 2, "same blocker", retry_of=1),
        ]
        next_round = attempt(3, 3, "new evidence", retry_of=2)
        self.check(rounds + [next_round])
        self.check(rounds + [{**next_round, "manualApprovalReference": ""}])
        resumed = {**next_round, "manualApprovalReference": "exception-message-7"}
        self.check(rounds + [resumed], expected=(3, None, "exception"))
        self.check(rounds + [resumed, attempt(4, 4, "newer evidence", retry_of=3)])
        self.check([rounds[0], {
            **next_round, "sequence": 2, "roundNumber": 2, "retryOf": 1,
            "manualApprovalReference": "unexpected-early-reference",
        }])

    def test_accepted_round_reopens_only_with_material_invalidation(self):
        passed = attempt(1, 1, "verified", outcome="pass")
        self.check([passed], expected=(1, None, "accepted"))
        invalidation = {
            "reason": "feature review found an implementation defect",
            "evidenceFingerprint": fingerprint("new review finding"),
        }
        self.check([passed], expected=(1, 3, "retry"),
                   invalidate=invalidation["evidenceFingerprint"])
        closed = attempt(2, 2, "repaired", retry_of=1, outcome="pass")
        self.check([passed, closed])
        reopened = {**closed, "invalidatedAcceptance": invalidation}
        self.check([passed, reopened], expected=(2, 2, "accepted"))
        self.check([passed, reopened], expected=(2, None, "exception"),
                   invalidate=invalidation["evidenceFingerprint"])
        self.check([passed, {**reopened, "invalidatedAcceptance": {}}])

    def test_full_model_rejects_weakened_retry_policy(self):
        validator = ROOT / "scripts/validate_state_machine.py"
        model = json.loads(
            (ROOT / "skills/ai-workflow/references/state-machine.json").read_text()
        )
        for field, replacement in (
            ("maximumAutomaticRetries", 4),
            ("counter", "reset-on-resume"),
            ("noProgress", "retry"),
            ("resume", "trust-checkpoint"),
            ("helper", "different.py"),
        ):
            with self.subTest(field=field):
                altered = copy.deepcopy(model)
                altered["retryPolicy"][field] = replacement
                self.checkpoint.write_text(json.dumps(altered))
                result = subprocess.run(
                    [sys.executable, str(validator), str(self.checkpoint)],
                    capture_output=True, text=True,
                )
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn("retry policy", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
