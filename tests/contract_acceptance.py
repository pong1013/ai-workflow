"""Exercise Project Contract preview/apply and both validators via their public CLIs."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "setup-matt-pocock-skills" / "scripts"


class ContractSetup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "project"
        subprocess.run(["git", "init", "-q", self.root], check=True)
        subprocess.run(["git", "-C", self.root, "remote", "add", "origin",
                        "git@github.com:pong1013/example.git"], check=True)
        self.draft = self.root.parent / "draft.md"
        self.draft.write_bytes((ROOT / ".agents/project-contract.md").read_bytes())
        self.contract = self.root / ".agents/project-contract.md"
        self.args = ["--github-repository", "pong1013/example", "--remote-name", "origin",
                     "--instruction-file", "AGENTS.md", "--contract-file", self.draft]

    def cli(self, script, *args, success=True):
        result = subprocess.run([sys.executable, SCRIPTS / script, self.root, *args],
                                text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result.stdout

    def preview(self, expected_command="make verify"):
        diff = self.cli("configure_repository.py", *self.args)
        self.assertIn(".agents/project-contract.md", diff)
        self.assertIn("+## Verification", diff)
        self.assertIn(expected_command, diff)
        self.assertFalse(self.contract.exists())
        return next(line.split(": ", 1)[1] for line in diff.splitlines()
                    if line.startswith("Setup plan token: "))

    approvals = ("--confirmed", "--workspace-confirmed", "--contract-confirmed")

    def apply(self, token, *approvals, success=True):
        return self.cli("configure_repository.py", *self.args, "--apply", "--plan-token", token,
                        *approvals, success=success)

    def test_each_missing_approval_blocks_all_setup_writes(self):
        token = self.preview()
        for missing in self.approvals:
            with self.subTest(missing=missing):
                self.apply(token, *(a for a in self.approvals if a != missing), success=False)
                self.assertEqual({p.name for p in self.root.iterdir()}, {".git"})

    def test_draft_change_invalidates_approval(self):
        token = self.preview()
        self.draft.write_text(self.draft.read_text().replace("make verify", "make test"))
        self.apply(token, *self.approvals, success=False)
        self.assertEqual({p.name for p in self.root.iterdir()}, {".git"})
        self.assertNotEqual(self.preview("make test"), token)

    def test_replaced_contract_target_cannot_redirect_approved_writes(self):
        token = self.preview()
        self.contract.parent.mkdir()
        outside = self.root.parent / "private.md"
        outside.write_text("keep me")
        self.contract.symlink_to(outside)
        self.apply(token, *self.approvals, success=False)
        self.assertEqual(outside.read_text(), "keep me")
        self.assertEqual({p.name for p in self.root.iterdir()}, {".git", ".agents"})

    def test_incomplete_or_unsafe_contract_is_rejected_before_preview(self):
        original = self.draft.read_text()
        for draft in (original.replace("Status: complete", "Status: bootstrap"),
                      original.replace("make verify", "unconfigured"),
                      original + "github_token: " + "x" * 24):
            with self.subTest():
                self.draft.write_text(draft)
                output = self.cli("configure_repository.py", *self.args, success=False)
                self.assertNotIn("x" * 24, output)
                self.assertFalse(self.contract.exists())

    def test_approved_contract_is_saved_and_validated(self):
        token = self.preview()
        self.apply(token, *self.approvals)
        self.assertEqual(self.contract.read_bytes(), self.draft.read_bytes())
        self.cli("validate_setup.py", "--require-contract", "--require-github",
                 "--remote-name", "origin")
        receipt = self.root / ".agents/setup/receipt.json"
        before = receipt.read_bytes()
        paths = [entry["path"] for entry in json.loads(before)["mutations"]]
        self.assertIn(".agents/project-contract.md", paths)
        self.assertEqual(self.cli("configure_repository.py", *self.args).strip(), "No changes.")
        self.assertEqual(receipt.read_bytes(), before)

        self.draft.unlink()
        self.cli("validate_setup_receipt.py", "--plan-token", token)
        self.contract.write_text(self.contract.read_text().replace("make verify", "make test"))
        self.cli("validate_setup_receipt.py", "--plan-token", token, success=False)
        self.contract.unlink()
        self.cli("validate_setup.py", "--require-contract", success=False)

    def customize_setup(self):
        self.apply(self.preview(), *self.approvals)
        for name in ("AGENTS.md", "docs/agents/domain.md", "docs/agents/issue-tracker.md"):
            path = self.root / name
            path.write_text(path.read_text() + "\n## Team notes\nKeep these local conventions.\n")
        checkpoint = self.root / ".agents/runs/legacy.json"
        checkpoint.parent.mkdir()
        checkpoint.write_text('{"approved": true}')

    def snapshot(self):
        return {p.relative_to(self.root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
                for p in self.root.rglob("*")
                if ".git" not in p.relative_to(self.root).parts and p.is_file()}

    def test_migration_of_compatible_project_is_read_only(self):
        self.customize_setup()
        before = self.snapshot()
        self.cli("validate_setup.py", "--require-contract", "--require-github",
                 "--remote-name", "origin")
        preview = self.cli("configure_repository.py", *self.args, "--migrate")
        self.assertEqual(preview.strip(), "No changes.")
        self.assertEqual(before, self.snapshot())

    def test_migration_fills_only_missing_contract_with_approval(self):
        self.customize_setup()
        self.contract.unlink()
        before = self.snapshot()
        self.cli("validate_setup.py", "--require-contract", success=False)
        self.args.append("--migrate")
        token = self.preview()
        self.apply(token, "--confirmed", success=False)
        self.assertEqual(before, self.snapshot())
        self.apply(token, *self.approvals)
        after = self.snapshot()
        self.assertEqual(after.keys() - before.keys(), {".agents/project-contract.md"})
        for path in before.keys() - {".agents/setup/receipt.json"}:
            self.assertEqual(before[path], after[path], path)
        self.cli("validate_setup_receipt.py", "--plan-token", token)
        self.cli("validate_setup.py", "--require-contract", "--require-github",
                 "--remote-name", "origin")

    def test_migration_keeps_status_rules_outside_verification(self):
        self.customize_setup()
        incomplete = self.contract.read_text().replace("Status: complete", "Status: bootstrap")
        self.contract.write_text(incomplete + "- Status: frozen\n")
        before = self.snapshot()
        self.cli("configure_repository.py", *self.args, "--migrate", success=False)
        self.assertEqual(before, self.snapshot())

    def test_migration_refuses_conflicting_tracker_without_changes(self):
        self.customize_setup()
        tracker = self.root / "docs/agents/issue-tracker.md"
        tracker.write_text(tracker.read_text().replace("pong1013/example", "someone/else"))
        before = self.snapshot()
        self.cli("configure_repository.py", *self.args, "--migrate", success=False)
        self.assertEqual(before, self.snapshot())


if __name__ == "__main__":
    unittest.main()
