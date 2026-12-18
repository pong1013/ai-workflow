"""Exercise the read-only ticket workspace planner against disposable Git worktrees."""

import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
PLANNER = ROOT / "skills/ai-workflow/scripts/ticket_workspace.py"


class TicketWorkspaceAcceptance(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.integration = self.folder / "integration"
        self.integration.mkdir()
        self.git(self.integration, "init", "-q", "-b", "main")
        self.git(self.integration, "config", "user.name", "Fixture")
        self.git(self.integration, "config", "user.email", "fixture@example.invalid")
        (self.integration / "base.txt").write_text("base\n")
        self.git(self.integration, "add", "base.txt")
        self.git(self.integration, "commit", "-qm", "base")
        self.base = self.git(self.integration, "rev-parse", "HEAD")
        self.integration_branch = "feature/integration"
        self.git(self.integration, "switch", "-qc", self.integration_branch)
        self.ticket_root = self.folder / "ticket"
        self.ticket_branch = "feature/ticket-30"

    def git(self, root, *args):
        return subprocess.check_output(
            ["git", "-C", str(root), *args], text=True, stderr=subprocess.PIPE
        ).strip()

    def snapshot(self, phase, **overrides):
        snapshot = {
            "repositoryRoot": str(self.integration),
            "integrationBranch": self.integration_branch,
            "ticketRoot": str(self.ticket_root),
            "ticketBranch": self.ticket_branch,
            "protectedBranches": ["main", "release"],
            "integrationHead": self.base,
            "ticketBase": self.base,
            "ticketHead": self.base,
            "phase": phase,
            "approvedOperations": [
                "create-ticket-worktree", "integrate-ticket-fast-forward"
            ],
            "verifiedCommit": None,
        }
        snapshot.update(overrides)
        return snapshot

    def state(self):
        return {
            "refs": self.git(self.integration, "show-ref"),
            "worktrees": self.git(self.integration, "worktree", "list", "--porcelain"),
            "status": self.git(self.integration, "status", "--porcelain"),
            "ticketStatus": self.git(self.ticket_root, "status", "--porcelain")
                if self.ticket_root.is_dir() and (self.ticket_root / ".git").exists()
                else None,
        }

    def plan(self, snapshot, *, accepted=True):
        path = self.folder / "snapshot.json"
        content = json.dumps(snapshot, indent=2).encode()
        path.write_bytes(content)
        before = self.state()
        result = subprocess.run([sys.executable, str(PLANNER), str(path)],
                                capture_output=True, text=True)
        self.assertEqual(path.read_bytes(), content)
        self.assertEqual(self.state(), before)
        self.assertNotIn("Traceback", result.stderr)
        if not accepted:
            self.assertEqual(result.returncode, 1, result.stderr + result.stdout)
            return None
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def create(self):
        self.git(self.integration, "worktree", "add", "-q", "-b",
                 self.ticket_branch, str(self.ticket_root), self.base)

    def commit_ticket(self):
        (self.ticket_root / "ticket.txt").write_text("ticket\n")
        self.git(self.ticket_root, "add", "ticket.txt")
        self.git(self.ticket_root, "commit", "-qm", "accepted ticket")
        return self.git(self.ticket_root, "rev-parse", "HEAD")

    def test_preparation_is_read_only_and_reports_exact_worktree_command(self):
        result = self.plan(self.snapshot("prepare"))
        command = result["argv"]
        self.assertEqual(command, [
            "git", "-C", str(self.integration), "worktree", "add", "-b",
            self.ticket_branch, str(self.ticket_root), self.base,
        ])
        self.assertFalse(self.ticket_root.exists())
        subprocess.run(command, check=True, capture_output=True)
        self.assertEqual(self.git(self.ticket_root, "branch", "--show-current"),
                         self.ticket_branch)
        self.assertEqual(self.git(self.ticket_root, "rev-parse", "HEAD"), self.base)
        self.assertEqual(self.git(self.integration, "branch", "--show-current"),
                         self.integration_branch)
        self.plan(self.snapshot("ready"))

    def test_missing_authority_protected_branches_and_overlapping_paths_rejected(self):
        for override in (
            {"approvedOperations": []},
            {"approvedOperations": ["integrate-ticket-fast-forward"]},
            {"ticketBranch": "main"},
            {"ticketBranch": "MAIN"},
            {"ticketBranch": self.integration_branch},
            {"integrationBranch": "main"},
            {"ticketRoot": str(self.integration)},
            {"ticketRoot": str(self.integration / "nested")},
            {"ticketRoot": str(self.folder)},
            {"ticketBase": "0" * 40},
        ):
            with self.subTest(override=override):
                self.plan(self.snapshot("prepare", **override), accepted=False)

    def test_unrelated_work_or_existing_branch_cannot_be_overwritten(self):
        (self.integration / "untracked.txt").write_text("user work\n")
        self.plan(self.snapshot("prepare"), accepted=False)
        self.assertEqual((self.integration / "untracked.txt").read_text(), "user work\n")
        (self.integration / "untracked.txt").unlink()
        self.git(self.integration, "branch", self.ticket_branch)
        self.plan(self.snapshot("prepare"), accepted=False)
        self.assertEqual(self.git(self.integration, "rev-parse", self.ticket_branch), self.base)

    def test_ready_requires_exact_linked_worktree_and_approved_checkout_identity(self):
        subprocess.run(["git", "clone", "-q", "--no-hardlinks",
                        str(self.integration), str(self.ticket_root)],
                       check=True, capture_output=True)
        self.git(self.ticket_root, "switch", "-qc", self.ticket_branch)
        self.assertEqual(self.git(self.ticket_root, "rev-parse", "HEAD"), self.base)
        self.plan(self.snapshot("ready"), accepted=False)

    def test_ready_rejects_wrong_branch_and_dirty_worktree(self):
        self.create()
        self.plan(self.snapshot("ready"))
        self.git(self.ticket_root, "switch", "--detach", self.base)
        self.plan(self.snapshot("ready"), accepted=False)
        self.git(self.ticket_root, "switch", self.ticket_branch)
        (self.ticket_root / "base.txt").write_text("unexpected change\n")
        self.plan(self.snapshot("ready"), accepted=False)

    def test_worker_ready_rejects_hidden_index_flag_changes(self):
        self.create()
        for flag in ("assume-unchanged", "skip-worktree"):
            with self.subTest(flag=flag):
                self.git(self.ticket_root, "update-index", "--" + flag, "base.txt")
                path = self.ticket_root / "base.txt"
                path.write_text("private user change\n")
                self.assertEqual(self.git(self.ticket_root, "status", "--porcelain"), "")
                self.plan(self.snapshot("ready"), accepted=False)
                self.assertEqual(path.read_text(), "private user change\n")
                path.write_text("base\n")
                self.git(self.ticket_root, "update-index", "--no-" + flag, "base.txt")

    def test_worker_ready_requires_current_integrated_dependency_tip(self):
        self.create()
        (self.integration / "dependency.txt").write_text("accepted dependency\n")
        self.git(self.integration, "add", "dependency.txt")
        self.git(self.integration, "commit", "-qm", "accepted dependency")
        tip = self.git(self.integration, "rev-parse", "HEAD")
        self.plan(self.snapshot("ready", integrationHead=tip), accepted=False)
        self.git(self.ticket_root, "merge", "--ff-only", tip)
        self.plan(self.snapshot("ready", integrationHead=tip, ticketBase=tip,
                               ticketHead=tip))

    def test_only_accepted_single_commit_can_fast_forward_the_integration_branch(self):
        self.create()
        head = self.commit_ticket()
        evidence = self.snapshot("integrate", ticketHead=head, verifiedCommit=head)
        result = self.plan(evidence)
        command = result["argv"]
        self.assertEqual(command, [
            "git", "-C", str(self.integration), "merge", "--ff-only", "--no-overwrite-ignore", head,
        ])
        for overrides in (
            {"verifiedCommit": self.base},
            {"verifiedCommit": None},
            {"approvedOperations": ["create-ticket-worktree"]},
            {"ticketHead": self.base},
        ):
            with self.subTest(overrides=overrides):
                self.plan({**evidence, **overrides}, accepted=False)
        subprocess.run(command, check=True, capture_output=True)
        self.assertEqual(self.git(self.integration, "rev-parse", "HEAD"), head)
        self.assertEqual(self.git(self.integration, "rev-parse", "main"), self.base)
        self.assertEqual((self.integration / "ticket.txt").read_text(), "ticket\n")

    def test_divergence_and_stale_verification_require_synchronization_and_reverification(self):
        self.create()
        ticket_head = self.commit_ticket()
        (self.integration / "sibling.txt").write_text("independent ticket\n")
        self.git(self.integration, "add", "sibling.txt")
        self.git(self.integration, "commit", "-qm", "another accepted ticket")
        integration_head = self.git(self.integration, "rev-parse", "HEAD")
        stale = self.snapshot("integrate", ticketHead=ticket_head, verifiedCommit=ticket_head)
        self.plan(stale, accepted=False)
        self.plan({**stale, "integrationHead": integration_head}, accepted=False)
        self.git(self.ticket_root, "rebase", integration_head)
        rebased_head = self.git(self.ticket_root, "rev-parse", "HEAD")
        self.plan(self.snapshot("integrate", integrationHead=integration_head,
                               ticketBase=integration_head, ticketHead=rebased_head,
                               verifiedCommit=ticket_head), accepted=False)
        self.plan(self.snapshot("integrate", integrationHead=integration_head,
                               ticketBase=integration_head, ticketHead=rebased_head,
                               verifiedCommit=rebased_head))

    def test_fast_forward_command_cannot_overwrite_ignored_user_files(self):
        self.create()
        self.git(self.integration, "config", "core.excludesFile", str(self.folder / "ignore"))
        (self.folder / "ignore").write_text("ticket.txt\n")
        (self.ticket_root / "ticket.txt").write_text("ticket\n")
        self.git(self.ticket_root, "add", "-f", "ticket.txt")
        self.git(self.ticket_root, "commit", "-qm", "accepted ticket")
        head = self.git(self.ticket_root, "rev-parse", "HEAD")
        ignored = self.integration / "ticket.txt"
        ignored.write_text("local work\n")
        result = self.plan(self.snapshot("integrate", ticketHead=head, verifiedCommit=head))
        completed = subprocess.run(result["argv"], capture_output=True)
        self.assertNotEqual(completed.returncode, 0)
        self.assertEqual(ignored.read_text(), "local work\n")
        self.assertEqual(self.git(self.integration, "rev-parse", "HEAD"), self.base)

    def test_multiple_ticket_commits_cannot_be_integrated_as_one_reviewed_round(self):
        self.create()
        self.commit_ticket()
        self.git(self.ticket_root, "commit", "--allow-empty", "-qm", "second commit")
        head = self.git(self.ticket_root, "rev-parse", "HEAD")
        self.plan(self.snapshot("integrate", ticketHead=head, verifiedCommit=head),
                  accepted=False)


class TicketWorkspaceAuthorityAcceptance(unittest.TestCase):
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

    def test_workspace_and_integration_operations_require_their_composite_authorities(self):
        model = json.loads((ROOT / "skills/ai-workflow/references/state-machine.json").read_text())
        self.check_model(model, accepted=True)
        operations = {
            item["operation"]: item for item in model["externalOperations"]
        }
        for operation, state, authority in (
            ("create-ticket-worktree", "ticket-work", "ticket-workspace-authority"),
            ("synchronize-ticket-worktree", "ticket-work", "ticket-workspace-authority"),
            ("integrate-ticket-fast-forward", "ticket-commit", "ticket-integration-authority"),
        ):
            with self.subTest(operation=operation):
                self.assertEqual(operations[operation]["state"], state)
                self.assertEqual(operations[operation]["authorizedBy"], authority)
                changed = copy.deepcopy(model)
                next(item for item in changed["externalOperations"]
                     if item["operation"] == operation)["authorizedBy"] = "workspace"
                self.check_model(changed, accepted=False)

        for authority, components in (
            ("ticket-workspace-authority", {"workspace", "approved-work-scope"}),
            ("ticket-integration-authority", {"workspace", "ticket-commit-authority"}),
        ):
            with self.subTest(authority=authority):
                changed = copy.deepcopy(model)
                composite = next(item for item in changed["authorities"]
                                 if item["id"] == authority)
                self.assertEqual(set(composite["requires"]), components)
                composite["requires"].remove("workspace")
                self.check_model(changed, accepted=False)

    def test_downstream_dispatch_or_reconciliation_requires_integrated_ticket(self):
        model = json.loads((ROOT / "skills/ai-workflow/references/state-machine.json").read_text())
        for event in ("ticket-committed-all-done", "ticket-committed-more-ready"):
            with self.subTest(event=event):
                changed = copy.deepcopy(model)
                transition = next(item for item in changed["transitions"]
                                  if item["event"] == event)
                self.assertEqual(transition["gate"], "ticket-integrated")
                transition["gate"] = None
                self.check_model(changed, accepted=False)


if __name__ == "__main__":
    unittest.main()
