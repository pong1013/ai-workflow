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
        self.draft.write_bytes((ROOT / "tests/fixtures/legacy-project-contract.md").read_bytes())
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
        old = ("- A pull request may contain closing references for the parent and tickets; "
               "they take effect only after merge. `$ai-workflow` never merges or directly closes them.")
        self.verify_tracker_rule_upgrade(old)

    def test_migration_updates_generated_draft_and_merge_rule(self):
        self.verify_tracker_rule_upgrade(
            "- Draft pull requests use fully qualified non-closing `Refs owner/repository#number` lines. A final approved PR may use `Closes owner/repository#number` only when its own verified tip covers the issue’s complete required single-repository scope. Shared multi-PR issues retain non-closing references and the controller reports that automatic closure is unavailable. `$ai-workflow` never merges or directly closes issues.")

    def test_migration_updates_repair_grant(self):
        self.verify_tracker_rule_upgrade(
            "- Legacy draft pull requests and commits use qualified non-closing references. Final PRs targeting the default branch use `Closes owner/repository#number` for each fully covered issue owned by and scoped solely to that repository. Use `Refs owner/repository#number` otherwise. Verify actual closing associations before and after ready. Only an explicitly approved automatic Final PR Gate can authorize a verified merge under applicable project rules. Never directly close issues.")

    def verify_tracker_rule_upgrade(self, old):
        self.customize_setup()
        tracker = self.root / "docs/agents/issue-tracker.md"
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
        self.assertIn("automatic Final PR Gate", tracker.read_text())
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


class AgentsSetup(unittest.TestCase):
    """Exercise new repository setup through the reviewed AGENTS draft CLI."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "project"
        subprocess.run(["git", "init", "-q", self.root], check=True)
        subprocess.run(["git", "-C", self.root, "remote", "add", "origin",
                        "git@github.com:pong1013/example.git"], check=True)
        (self.root / "Makefile").write_text("verify:\n\t@true\nunit:\n\t@true\n")
        self.draft = self.root.parent / "reviewed-agents.md"
        self.policy = ("# Engineering agreement\n\n"
                       "Before handing off, execute make verify.\n"
                       "For focused tests run `make unit`.\n"
                       "Never modify generated schema files.\n")
        self.draft.write_text(self.policy)
        self.args = ["--github-repository", "pong1013/example", "--remote-name", "origin",
                     "--agents-file", self.draft]

    def cli(self, script, *args, success=True):
        result = subprocess.run([sys.executable, SCRIPTS / script, self.root, *args],
                                text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        if not success:
            self.assertNotIn("Traceback", result.stderr)
        return result.stdout if success else result.stdout + result.stderr

    def snapshot(self):
        return {p.relative_to(self.root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
                for p in self.root.rglob("*")
                if ".git" not in p.relative_to(self.root).parts and p.is_file()}

    def preview(self):
        before = self.snapshot()
        diff = self.cli("configure_repository.py", *self.args)
        self.assertEqual(before, self.snapshot())
        self.assertIn("AGENTS.md", diff)
        self.assertNotIn(".agents/project-contract.md", diff)
        return next(line.split(": ", 1)[1] for line in diff.splitlines()
                    if line.startswith("Setup plan token: "))

    def apply(self, token, confirmed=True, success=True):
        args = ["--apply", "--plan-token", token]
        if confirmed:
            args.append("--confirmed")
        return self.cli("configure_repository.py", *self.args, *args, success=success)

    def test_new_project_setup_requires_only_reviewed_agents_policy(self):
        token = self.preview()
        self.apply(token)
        self.assertFalse((self.root / ".agents/project-contract.md").exists())
        self.assertIn(self.policy, (self.root / "AGENTS.md").read_text())
        self.cli("validate_setup.py", "--require-project-policy", "--require-github",
                 "--remote-name", "origin")
        self.cli("validate_setup_receipt.py", "--plan-token", token)
        policy = json.loads(self.cli("discover_project_policy.py"))
        self.assertEqual(policy["completeVerification"], "make verify")
        self.assertIn("make unit", policy["focusedVerification"])
        self.assertIn("Never modify generated schema files.", policy["restrictions"])
        self.assertFalse(policy["legacyContract"])


    def test_custom_documents_and_repeated_setup_are_preserved(self):
        custom = "# Local team handbook\n\nOnly maintain generated API types via the approved generator.\n"
        (self.root / "AGENTS.md").write_text(custom)
        self.draft.write_text(custom + "\n" + self.policy)
        preserve = {
            "CLAUDE.md": "# Claude team notes\nNever overwrite these instructions.\n",
            "docs/agents/issue-tracker.md": (
                "# Issue tracker: GitHub\n\n"
                "- **Repository:** `pong1013/example`\n"
                "- **Configured from remote:** `origin`\n"
                "Use team-specific issue labels only following explicit human approval.\n"
            ),
            "docs/agents/domain.md": "# Domain Docs\n\nThe billing domain uses team vocabulary.\n",
            "docs/adr/0001.md": "# ADR 0001\n\nPreserve the existing decision.\n",
            "CONTEXT.md": "# Domain context\n\nA ledger is an append-only record.\n",
        }
        for name, content in preserve.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        self.apply(self.preview())
        self.assertIn(custom, (self.root / "AGENTS.md").read_text())
        for name, content in preserve.items():
            self.assertEqual((self.root / name).read_text(), content, name)
        self.assertFalse((self.root / ".agents/project-contract.md").exists())
        self.cli("validate_setup.py", "--require-project-policy", "--require-github",
                 "--remote-name", "origin")
        before = self.snapshot()
        self.assertEqual(self.cli("configure_repository.py", *self.args).strip(),
                         "No changes.")
        self.assertEqual(before, self.snapshot())

    def test_new_tracker_does_not_duplicate_global_controller_rules(self):
        self.apply(self.preview())
        tracker = (self.root / "docs/agents/issue-tracker.md").read_text()
        self.assertIn("`pong1013/example`", tracker)
        self.assertIn("`origin`", tracker)
        self.assertNotIn("The controller schedules frontier tickets", tracker)
        self.assertNotIn("Draft pull requests use fully qualified", tracker)

    def test_home_permission_handoff_does_not_require_contract_or_grant_permissions(self):
        self.args.extend(["--home-project", "child", "../child", "example/child"])
        self.apply(self.preview())
        self.assertFalse((self.root / ".agents/project-contract.md").exists())
        before = self.snapshot()
        route = json.loads(self.cli("setup_permissions_handoff.py", "--expect-home"))
        self.assertEqual(route["mode"], "home")
        self.assertEqual(route["permissionSetup"]["skill"], "setup-home-repo-permissions")
        self.assertEqual(route["permissionSetup"]["permissionDecisionStage"],
                         "separate-preview-and-approval")
        self.assertFalse((self.root.parent / "child").exists())
        self.assertFalse((self.root / ".agents/permissions.toml").exists())
        self.assertEqual(before, self.snapshot())

    def test_missing_approval_and_drift_do_not_write_setup(self):
        token = self.preview()
        before = self.snapshot()
        self.apply(token, confirmed=False, success=False)
        self.assertEqual(before, self.snapshot())
        self.draft.write_text(self.policy + "\nDo not edit the archived queue.\n")
        self.apply(token, success=False)
        self.assertEqual(before, self.snapshot())
        token = self.preview()
        (self.root / "AGENTS.md").write_text("# Unexpected user edit\n")
        before = self.snapshot()
        self.apply(token, success=False)
        self.assertEqual(before, self.snapshot())

    def test_changed_build_evidence_requires_new_preview(self):
        token = self.preview()
        (self.root / "Makefile").write_text("verify:\n\t@echo changed\nunit:\n\t@true\n")
        before = self.snapshot()
        self.apply(token, success=False)
        self.assertEqual(before, self.snapshot())
        self.assertNotEqual(self.preview(), token)

    def test_incomplete_or_conflicting_policy_stops_before_setup_writes(self):
        before = self.snapshot()
        for draft in (
            "# Engineering notes\nFor focused tests run `make unit`.\n",
            self.policy + "Run `make unit` for complete verification.\n",
            self.policy.replace("execute make verify", "execute make unknown"),
        ):
            with self.subTest(draft=draft):
                self.draft.write_text(draft)
                self.cli("configure_repository.py", *self.args, success=False)
                self.assertEqual(before, self.snapshot())

    def test_concurrent_existing_agents_edit_at_backup_is_preserved(self):
        original = "# Team instructions\nPreserve the custom convention.\n"
        agents = self.root / "AGENTS.md"
        agents.write_text(original)
        self.draft.write_text(original + "\n" + self.policy)
        token = self.preview()
        script = SCRIPTS / "configure_repository.py"
        wrapper = """
from pathlib import Path
import runpy
import sys
script = Path(sys.argv[1])
root = Path(sys.argv[2]).resolve()
sys.path.insert(0, str(script.parent))
sys.argv = [str(script), *sys.argv[2:]]
real_read = Path.read_bytes
changed = False
def read_bytes(path):
    global changed
    if path == root / "AGENTS.md" and not changed:
        changed = True
        with path.open("a", encoding="utf-8") as stream:
            stream.write("Concurrent maintainer edit.\\n")
    return real_read(path)
Path.read_bytes = read_bytes
runpy.run_path(str(script), run_name="__main__")
"""
        result = subprocess.run(
            [sys.executable, "-B", "-c", wrapper, str(script), str(self.root), *self.args,
             "--apply", "--confirmed", "--plan-token", token],
            text=True, capture_output=True,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(agents.read_text(), original + "Concurrent maintainer edit.\n")
        self.assertEqual(set(self.snapshot()), {"AGENTS.md", "Makefile"})

    def test_active_conflicting_claude_managed_tracker_is_not_ignored(self):
        self.apply(self.preview())
        original = (self.root / "AGENTS.md").read_text()
        for initial, conflicting in (("pong1013/example", "someone/other"),
                                     ("single-context", "multi-context")):
            with self.subTest(conflicting=conflicting):
                (self.root / "CLAUDE.md").write_text(original.replace(initial, conflicting))
                before = self.snapshot()
                self.cli("validate_setup.py", "--require-contract", "--require-github",
                         "--remote-name", "origin", success=False)
                self.cli("configure_repository.py", *self.args, success=False)
                self.assertEqual(before, self.snapshot())

    def test_effective_existing_crlf_gitignore_preserved_exactly(self):
        ignored = self.root / ".gitignore"
        original = b"# Team patterns\r\n.agents/setup/\r\ncustom-cache/\r\n"
        ignored.write_bytes(original)
        self.apply(self.preview())
        self.assertEqual(ignored.read_bytes(), original)

    def test_mid_apply_receipt_write_failure_restores_project_files(self):
        token = self.preview()
        before = self.snapshot()
        script = SCRIPTS / "configure_repository.py"
        # Fault-inject the real filesystem boundary on the final receipt write.
        # Every preceding write and the rollback use the real filesystem.
        wrapper = """
import os
from pathlib import Path
import runpy
import sys
script = Path(sys.argv[1])
root = Path(sys.argv[2]).resolve()
sys.path.insert(0, str(script.parent))
sys.argv = [str(script), *sys.argv[2:]]
real_replace = os.replace
failed = False
def replace(source, destination, *args, **kwargs):
    global failed
    if Path(destination).resolve() == root / ".agents/setup/receipt.json" and not failed:
        failed = True
        assert (root / "AGENTS.md").exists(), "receipt failure must occur after a write"
        raise OSError("injected receipt replacement failure")
    return real_replace(source, destination, *args, **kwargs)
os.replace = replace
runpy.run_path(str(script), run_name="__main__")
"""
        result = subprocess.run(
            [sys.executable, "-B", "-c", wrapper, str(script), str(self.root), *self.args,
             "--apply", "--confirmed", "--plan-token", token],
            capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("injected receipt replacement failure", result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        after = self.snapshot()
        self.assertEqual({name: content[0] for name, content in before.items()},
                         {name: content[0] for name, content in after.items()
                          if not name.startswith(".agents/setup/")})
        self.assertFalse((self.root / ".agents/setup/receipt.json").exists())


if __name__ == "__main__":
    unittest.main()
