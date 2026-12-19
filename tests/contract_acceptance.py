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

    def use_legacy_tracker(self):
        self.customize_setup()
        tracker = self.root / "docs/agents/issue-tracker.md"
        current = tracker.read_text()
        legacy = current.replace(
            "- The ready frontier contains open child tickets whose blockers are all complete "
            "in the current run. The controller schedules frontier tickets in approved order, "
            "subject to established isolated workspaces, disjoint write ownership and live "
            "capacity for both worker roles.",
            "- The ready frontier contains open child tickets whose blockers are all complete "
            "in the current run. This release works one frontier ticket at a time in approved order.",
        ).replace(
            "- When native sub-issues or dependencies are unavailable, use an explicitly approved "
            "`Part of owner/repository#<parent>` or `Blocked by: owner/repository#<number>` "
            "body fallback and report the limitation. Verify relationships using the related "
            "repository and numeric database ID.",
            "- When native sub-issues or dependencies are unavailable, use an explicit "
            "`Part of #<parent>` or `Blocked by: #<number>` body fallback and report the limitation.",
        )
        self.assertNotEqual(legacy, current)
        legacy = "Repository tracker notes maintained by the team.\n\n" + legacy
        legacy += "\n- Team restriction: conduct security-sensitive tickets serially.\n"
        tracker.write_text(legacy)
        return tracker, legacy

    def test_migration_replaces_only_obsolete_generated_tracker_conventions(self):
        tracker, legacy = self.use_legacy_tracker()
        before = self.snapshot()
        args = ("--require-contract", "--require-github", "--remote-name", "origin")
        self.cli("validate_setup.py", *args, success=False)
        self.assertEqual(before, self.snapshot())
        self.args.append("--migrate")
        preview = self.cli("configure_repository.py", *self.args)
        self.assertIn("docs/agents/issue-tracker.md", preview)
        self.assertIn("This release works one frontier ticket at a time", preview)
        self.assertIn("Part of owner/repository#<parent>", preview)
        self.assertEqual(before, self.snapshot())
        token = next(line.split(": ", 1)[1] for line in preview.splitlines()
                     if line.startswith("Setup plan token: "))
        self.apply(token, success=False)
        self.assertEqual(before, self.snapshot())
        self.apply(token, *self.approvals)
        after = self.snapshot()
        for path in before.keys() - {"docs/agents/issue-tracker.md", ".agents/setup/receipt.json"}:
            self.assertEqual(before[path], after[path], path)
        migrated = tracker.read_text()
        self.assertNotEqual(legacy, migrated)
        self.assertIn("disjoint write ownership and live capacity", migrated)
        self.assertIn("`Part of owner/repository#<parent>`", migrated)
        self.assertNotIn("This release works one frontier ticket at a time", migrated)
        self.assertTrue(migrated.startswith("Repository tracker notes maintained by the team.\n"))
        self.assertIn("Keep these local conventions.", migrated)
        self.assertIn("Team restriction: conduct security-sensitive tickets serially.", migrated)
        self.cli("validate_setup.py", *args)
        self.cli("validate_setup_receipt.py", "--plan-token", token)
        snapshot = self.snapshot()
        self.assertEqual("No changes.", self.cli("configure_repository.py", *self.args).strip())
        self.assertEqual(snapshot, self.snapshot())

    def test_migration_updates_premature_issue_closing_rule(self):
        self.customize_setup()
        tracker = self.root / "docs/agents/issue-tracker.md"
        old = ("- A pull request may contain closing references for the parent and tickets; "
               "they take effect only after merge. `$ai-workflow` never merges or directly closes them.")
        current = tracker.read_text()
        if old not in current:
            lines = current.splitlines()
            positions = [index for index, line in enumerate(lines) if
                         line.startswith("- ") and "closing references" in line
                         and "pull request" in line.lower()]
            self.assertEqual(len(positions), 1, current)
            lines[positions[0]] = old
            tracker.write_text("\n".join(lines) + "\n")
        before = self.snapshot()
        args = ("--require-contract", "--require-github", "--remote-name", "origin")
        self.cli("validate_setup.py", *args, success=False)
        self.assertEqual(before, self.snapshot())
        self.args.append("--migrate")
        preview = self.cli("configure_repository.py", *self.args)
        self.assertIn("docs/agents/issue-tracker.md", preview)
        self.assertIn("-" + old, preview)
        self.assertEqual(before, self.snapshot())
        token = next(line.split(": ", 1)[1] for line in preview.splitlines()
                     if line.startswith("Setup plan token: "))
        self.apply(token, success=False)
        self.assertEqual(before, self.snapshot())
        self.apply(token, *self.approvals)
        self.assertNotIn(old, tracker.read_text())
        self.assertIn("Keep these local conventions.", tracker.read_text())
        self.cli("validate_setup.py", *args)
        self.cli("validate_setup_receipt.py", "--plan-token", token)
        after = self.snapshot()
        for path in before.keys() - {"docs/agents/issue-tracker.md", ".agents/setup/receipt.json"}:
            self.assertEqual(before[path], after[path], path)
        self.assertEqual("No changes.", self.cli("configure_repository.py", *self.args).strip())
        self.assertEqual(after, self.snapshot())

    def test_migration_refuses_ambiguous_legacy_generated_tracker_rules(self):
        tracker, legacy = self.use_legacy_tracker()
        old_rule = next(line for line in legacy.splitlines()
                        if "This release works one frontier ticket at a time" in line)
        tracker.write_text(legacy + "\n" + old_rule + "\n")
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
