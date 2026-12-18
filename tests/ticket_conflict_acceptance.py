"""Conflict routing through the public read-only planner on disposable Git worktrees."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
PLANNER = ROOT / "skills/ai-workflow/scripts/ticket_conflict.py"


class TicketConflictAcceptance(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.integration = self.folder / "integration"
        self.integration.mkdir()
        self.git(self.integration, "init", "-q", "-b", "main")
        self.git(self.integration, "config", "user.name", "Fixture")
        self.git(self.integration, "config", "user.email", "fixture@example.invalid")
        (self.integration / "config.txt").write_text("timeout=10\n")
        self.git(self.integration, "add", "config.txt")
        self.git(self.integration, "commit", "-qm", "initial policy")
        self.base = self.git(self.integration, "rev-parse", "HEAD")
        self.integration_branch = "feature/integration"
        self.ticket_root = self.folder / "ticket"
        self.ticket_branch = "feature/ticket-31"
        self.git(self.integration, "switch", "-qc", self.integration_branch)
        self.git(self.integration, "worktree", "add", "-q", "-b",
                 self.ticket_branch, str(self.ticket_root), self.base)

    def git(self, root, *args):
        return subprocess.check_output(
            ["git", "-C", str(root), *args], text=True, stderr=subprocess.PIPE
        ).strip()

    def snapshot(self, **overrides):
        snapshot = {
            "repositoryRoot": str(self.integration),
            "integrationBranch": self.integration_branch,
            "integrationHead": self.git(self.integration, "rev-parse", "HEAD"),
            "ticketRoot": str(self.ticket_root),
            "ticketBranch": self.ticket_branch,
            "ticketBase": self.base,
            "ticketHead": self.git(self.ticket_root, "rev-parse", "HEAD"),
            "protectedBranches": ["main"],
            "ownedPaths": ["config.txt"],
            "resolution": None,
        }
        snapshot.update(overrides)
        return snapshot

    def state(self):
        return {
            "refs": self.git(self.integration, "show-ref"),
            "worktrees": self.git(self.integration, "worktree", "list", "--porcelain"),
            "integrationStatus": self.git(self.integration, "status", "--porcelain"),
            "ticketStatus": self.git(self.ticket_root, "status", "--porcelain"),
            "files": {
                str(path): path.read_bytes()
                for root in (self.integration, self.ticket_root)
                for path in root.iterdir()
                if path.name != ".git" and path.is_file()
            },
        }

    def plan(self, snapshot=None, *, exception=False):
        path = self.folder / "snapshot.json"
        payload = json.dumps(snapshot if snapshot is not None else self.snapshot())
        path.write_text(payload)
        before = self.state()
        completed = subprocess.run([sys.executable, str(PLANNER), str(path)],
                                   capture_output=True, text=True)
        self.assertEqual(path.read_text(), payload)
        self.assertEqual(self.state(), before, "planner must not mutate either checkout or refs")
        self.assertNotIn("Traceback", completed.stderr)
        if exception and completed.returncode == 1:
            return
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        if exception:
            self.assertEqual(result["nextAction"], "exception")
        return result

    def edit_and_integrate(self, path, content):
        (self.integration / path).write_text(content)
        self.git(self.integration, "add", path)
        self.git(self.integration, "commit", "-qm", "sibling ticket advanced integration")

    def make_conflict(self):
        (self.ticket_root / "config.txt").write_text("timeout=30\n")
        self.edit_and_integrate("config.txt", "timeout=60\n")

    def test_current_ticket_can_continue_without_merge(self):
        (self.ticket_root / "config.txt").write_text("timeout=30\n")
        result = self.plan()
        self.assertEqual(result["classification"], "current")
        self.assertEqual(result["nextAction"], "continue")

    def test_disjoint_dirty_ticket_only_requires_synchronization(self):
        (self.ticket_root / "config.txt").write_text("timeout=30\n")
        self.edit_and_integrate("sibling.txt", "independent change\n")
        result = self.plan()
        self.assertEqual(result["classification"], "stale-compatible")
        self.assertEqual(result["nextAction"], "synchronize")

    def test_same_path_compatible_changes_require_replacement(self):
        lines = ["line-" + str(number) for number in range(20)]
        original = "\n".join(lines) + "\n"
        (self.integration / "config.txt").write_text(original)
        self.git(self.integration, "add", "config.txt")
        self.git(self.integration, "commit", "-qm", "shared config")
        base = self.git(self.integration, "rev-parse", "HEAD")
        self.git(self.ticket_root, "merge", "--ff-only", base)
        self.base = base
        owned = lines.copy()
        owned[1] = "ticket-edit"
        (self.ticket_root / "config.txt").write_text("\n".join(owned) + "\n")
        incoming = lines.copy()
        incoming[18] = "sibling-edit"
        self.edit_and_integrate("config.txt", "\n".join(incoming) + "\n")
        result = self.plan()
        self.assertEqual(result["classification"], "stale-compatible")
        self.assertEqual(result["nextAction"], "replacement")
        self.assertEqual(result["overlappingPaths"], ["config.txt"])

    def test_committed_stale_ticket_needs_new_verified_candidate(self):
        (self.ticket_root / "config.txt").write_text("timeout=30\n")
        self.git(self.ticket_root, "add", "config.txt")
        self.git(self.ticket_root, "commit", "-qm", "previous verification")
        self.edit_and_integrate("sibling.txt", "independent change\n")
        result = self.plan()
        self.assertEqual(result["classification"], "stale-compatible")
        self.assertEqual(result["nextAction"], "replacement")

    def test_already_integrated_candidate_requires_recovery_not_replacement(self):
        (self.ticket_root / "config.txt").write_text("timeout=30\n")
        self.git(self.ticket_root, "add", "config.txt")
        self.git(self.ticket_root, "commit", "-qm", "previously accepted ticket")
        candidate = self.git(self.ticket_root, "rev-parse", "HEAD")
        self.git(self.integration, "merge", "--ff-only", candidate)
        self.edit_and_integrate("sibling.txt", "later accepted work\n")
        self.plan(exception=True)

    def test_overlapping_conflict_requires_analysis_before_replacement(self):
        self.make_conflict()
        result = self.plan()
        self.assertEqual(result["classification"], "conflict")
        self.assertEqual(result["nextAction"], "analyze")
        for intent in ("compatible", "approved"):
            with self.subTest(intent=intent):
                resolution = {
                    "intent": intent,
                    "evidence": ["spec #21: timeout 60", "ticket #30: timeout contract"],
                    "affectedPaths": ["config.txt"],
                }
                result = self.plan(self.snapshot(resolution=resolution))
                self.assertEqual(result["classification"], "conflict")
                self.assertEqual(result["nextAction"], "replacement")
                self.assertEqual((self.ticket_root / "config.txt").read_text(), "timeout=30\n")

    def test_unresolved_or_unowned_resolution_requires_exception(self):
        self.make_conflict()
        for resolution in (
            {"intent": "undecided", "evidence": ["new decision needed"],
             "affectedPaths": ["config.txt"]},
            {"intent": "approved", "evidence": [], "affectedPaths": ["config.txt"]},
            {"intent": "approved", "evidence": ["   "], "affectedPaths": ["config.txt"]},
            {"intent": "approved", "evidence": ["spec #21"], "affectedPaths": []},
            {"intent": "approved", "evidence": ["spec #21"],
             "affectedPaths": ["unrelated.txt"]},
        ):
            with self.subTest(resolution=resolution):
                self.plan(self.snapshot(resolution=resolution), exception=True)

    def test_untracked_collision_requires_analysis(self):
        (self.ticket_root / "new.txt").write_text("ticket file\n")
        self.edit_and_integrate("new.txt", "sibling file\n")
        result = self.plan(self.snapshot(ownedPaths=["new.txt"]))
        self.assertEqual(result["classification"], "conflict")
        self.assertEqual(result["nextAction"], "analyze")

    def test_unowned_or_staged_work_is_preserved_and_blocks(self):
        path = self.ticket_root / "personal.txt"
        path.write_text("unrelated user change\n")
        self.plan(exception=True)
        self.assertEqual(path.read_text(), "unrelated user change\n")
        path.unlink()
        (self.ticket_root / "config.txt").write_text("timeout=30\n")
        self.git(self.ticket_root, "add", "config.txt")
        self.plan(exception=True)

    def test_stale_identity_or_hidden_index_change_blocks(self):
        self.plan(self.snapshot(integrationHead="0" * 40), exception=True)
        self.git(self.ticket_root, "update-index", "--assume-unchanged", "config.txt")
        (self.ticket_root / "config.txt").write_text("private user change\n")
        self.assertEqual(self.git(self.ticket_root, "status", "--porcelain"), "")
        self.plan(exception=True)


class ConflictAuthorityAcceptance(unittest.TestCase):
    def check_model(self, model, *, accepted):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.json"
            path.write_text(json.dumps(model))
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/validate_state_machine.py"), str(path)],
                capture_output=True, text=True,
            )
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode, 0 if accepted else 1, result.stderr)

    def test_conflict_resolution_policy_cannot_grant_worker_git_or_new_authority(self):
        model = json.loads((ROOT / "skills/ai-workflow/references/state-machine.json").read_text())
        policy = model["conflictPolicy"]
        self.assertEqual(policy["mergerAgent"], "read-only-advice")
        self.assertEqual(policy["resolutionAuthority"], "approved-ticket-intent-and-owned-paths")
        self.assertEqual(policy["retry"], "existing-scope-and-budget")
        self.assertEqual(policy["integration"], "controller-only-fast-forward")
        self.check_model(model, accepted=True)
        for field, value in (
            ("mergerAgent", "write-and-commit"),
            ("resolutionAuthority", "merger-decides"),
            ("retry", "reset-budget"),
            ("integration", "merge-agent"),
        ):
            with self.subTest(field=field):
                original = policy[field]
                policy[field] = value
                self.check_model(model, accepted=False)
                policy[field] = original

    def test_candidate_invalidation_requires_evidence_and_returns_to_ticket_work(self):
        model = json.loads((ROOT / "skills/ai-workflow/references/state-machine.json").read_text())
        transition = next(item for item in model["transitions"]
                          if item["event"] == "integration-candidate-invalidated")
        self.assertEqual(transition["from"], "ticket-commit")
        self.assertEqual(transition["to"], "ticket-work")
        self.assertEqual(transition["gate"], "integration-candidate-invalidated")
        transition["gate"] = None
        self.check_model(model, accepted=False)


if __name__ == "__main__":
    unittest.main()
