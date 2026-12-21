"""Exercise the standalone Home permission setup through its CLI."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SETUP = ROOT / "skills/setup-home-repo-permissions/scripts/setup_permissions.py"


class HomePermissionsAcceptance(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name).resolve()
        self.home = self.repo("home")
        self.api = self.repo("api")
        self.agents = self.home / "AGENTS.md"
        self.agents.write_text(
            "# Home\n\n## Other Repos\n\n"
            "- api — ../api — https://github.com/example/api.git\n"
            "- secret — ../missing-secret — https://github.com/example/secret.git\n",
            encoding="utf-8",
        )
        (self.home / ".gitignore").write_text("# Existing local exclusions\n.env\n")
        self.policy = self.home / ".agents/permissions.toml"
        self.config = self.home / ".codex/config.toml"
        self.mock_bin = self.directory / "bin"
        self.mock_bin.mkdir()
        self.environment = dict(os.environ)
        self.environment["PATH"] = str(self.mock_bin) + os.pathsep + self.environment.get("PATH", "")
        self.codex_version("0.100.0")

    def codex_version(self, version):
        executable = self.mock_bin / "codex"
        executable.write_text(f"#!/bin/sh\nprintf '%s\\n' 'codex-cli {version}'\n")
        executable.chmod(0o755)

    def git(self, repo, *args, check=True):
        return subprocess.run(
            ["git", "-C", str(repo), *args], check=check,
            text=True, capture_output=True,
        )

    def repo(self, name):
        path = self.directory / name
        path.mkdir()
        self.git(path, "init", "-q")
        self.git(path, "remote", "add", "origin", f"https://github.com/example/{name}.git")
        return path

    def cli_result(self, *args):
        return subprocess.run(
            [sys.executable, "-B", str(SETUP), str(self.home), *args],
            text=True, capture_output=True, env=self.environment,
        )

    def cli(self, *args, success=True):
        result = self.cli_result(*args)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        if not success:
            self.assertNotIn("Traceback", result.stderr)
            return result
        return json.loads(result.stdout)

    def files(self):
        return {
            path.relative_to(self.directory): path.read_bytes()
            for path in self.directory.rglob("*")
            if path.is_file() and ".git" not in path.parts
        }

    def apply(self, *args):
        preview = self.cli(*args)
        self.cli(*args, "--apply", "--plan-token", preview["planToken"])
        return preview

    @staticmethod
    def entries(plan):
        return {entry["alias"]: entry for entry in plan["repositories"]}

    def test_default_deny_and_preview_do_not_inspect_or_modify_targets(self):
        before = self.files()
        # Both declared repositories default to Deny, including one that does
        # not exist. The other has a deliberately inaccurate remote.
        self.git(self.api, "remote", "set-url", "origin", "https://github.com/other/api.git")
        plan = self.cli()
        self.assertEqual(plan["status"], "preview")
        self.assertTrue(plan["planToken"])
        for alias in ("api", "secret"):
            entry = self.entries(plan)[alias]
            self.assertEqual(entry["level"], "Deny")
            self.assertEqual(entry["identityStatus"], "not-checked")
        self.assertTrue(plan["limitations"])
        self.assertEqual(self.files(), before)
        self.assertFalse(self.policy.exists())
        self.assertFalse(self.config.exists())

    def test_read_verifies_git_identity_then_writes_only_approved_setup(self):
        before = self.files()
        plan = self.cli("--permission", "api", "Read")
        self.assertEqual(self.entries(plan)["api"]["identityStatus"], "verified")
        self.assertEqual(self.entries(plan)["api"]["level"], "Read")
        self.assertEqual(self.entries(plan)["secret"]["identityStatus"], "not-checked")
        self.assertEqual(self.files(), before)
        applied = self.cli("--permission", "api", "Read", "--apply",
                           "--plan-token", plan["planToken"])
        self.assertEqual(applied["status"], "applied")
        policy = self.policy.read_text()
        self.assertIn('level = "Read"', policy)
        self.assertIn('level = "Deny"', policy)
        self.assertIn("example/api", policy)
        self.assertIn("example/secret", policy)
        self.assertNotIn(str(self.directory), policy)
        config = self.config.read_text()
        mode = applied["configMode"]
        if mode == "profile":
            self.assertIn('default_permissions = "ai-workflow-home"', config)
            self.assertIn("[permissions.ai-workflow-home.filesystem]", config)
            self.assertIn(str(self.api), config)
            self.assertIn(str(self.directory / "missing-secret"), config)
        else:
            self.assertEqual(mode, "read-only")
            self.assertIn('sandbox_mode = "read-only"', config)
            self.assertTrue(applied["limitations"])
        self.assertEqual(self.git(self.home, "check-ignore", ".codex/config.toml").returncode, 0)
        self.assertIn("# Existing local exclusions\n.env\n",
                      (self.home / ".gitignore").read_text())
        after = self.files()
        for path, contents in before.items():
            if path != Path("home/.gitignore"):
                self.assertEqual(after[path], contents, path)

    def test_supported_codex_version_generates_path_specific_profile(self):
        self.codex_version("0.200.0")
        self.apply("--permission", "api", "Read")
        config = self.config.read_text()
        self.assertIn('default_permissions = "ai-workflow-home"', config)
        self.assertIn("[permissions.ai-workflow-home.filesystem]", config)
        self.assertIn(str(self.api), config)
        self.assertIn(str(self.directory / "missing-secret"), config)
        self.assertNotIn('sandbox_mode = "read-only"', config)

    def test_old_codex_version_generates_read_only_fallback_with_limitation(self):
        self.codex_version("0.100.0")
        plan = self.apply("--permission", "api", "Read")
        self.assertEqual(plan["configMode"], "read-only")
        self.assertTrue(plan["limitations"])
        self.assertIn('sandbox_mode = "read-only"', self.config.read_text())
        self.assertNotIn("default_permissions", self.config.read_text())

    def test_five_levels_have_precise_operation_capabilities(self):
        self.codex_version("0.200.0")
        matrix = {
            "Deny": set(),
            "Read": {"read"},
            "Write": {"read", "write", "test"},
            "Develop": {"read", "write", "test", "branch", "worktree", "commit"},
            "Full": {"read", "write", "test", "branch", "worktree", "commit", "push", "pr"},
        }
        actions = matrix["Full"]
        for level, allowed in matrix.items():
            with self.subTest(level=level):
                plan = self.apply("--permission", "api", level)
                self.assertEqual(set(self.entries(plan)["api"]["capabilities"]), allowed)
                before = self.files()
                for action in sorted(actions):
                    with self.subTest(action=action):
                        decision = self.cli("--check", "api", action)
                        self.assertEqual(decision["decisionAllows"], action in allowed)
                        if action in allowed:
                            self.assertEqual(decision["effectiveStatus"], "unverified")
                            if action in {"branch", "worktree"}:
                                self.assertIn("Workspace Gate", decision["requiresGate"])
                            elif action == "commit":
                                self.assertIn("Review", decision["requiresGate"])
                            elif action in {"push", "pr"}:
                                self.assertEqual(decision["requiresGate"], "Delivery Gate")
                            elif action in {"write", "test"}:
                                self.assertTrue(decision["requiresGate"])
                        else:
                            self.assertEqual(decision["effectiveStatus"], "denied-by-decision")
                self.assertEqual(self.files(), before)

    def test_upgrade_preview_exposes_added_capabilities_and_binds_approval(self):
        self.codex_version("0.200.0")
        self.apply("--permission", "api", "Read")
        before = self.files()
        upgrade = self.cli("--permission", "api", "Develop")
        entry = self.entries(upgrade)["api"]
        self.assertEqual(entry["previousLevel"], "Read")
        self.assertEqual(set(entry["capabilityChanges"]["added"]),
                         {"write", "test", "branch", "worktree", "commit"})
        self.assertEqual(entry["capabilityChanges"]["removed"], [])
        self.cli("--permission", "api", "Develop", "--apply", success=False)
        self.cli("--permission", "api", "Full", "--apply", "--plan-token",
                 upgrade["planToken"], success=False)
        self.assertEqual(self.files(), before)
        self.cli("--permission", "api", "Develop", "--apply", "--plan-token",
                 upgrade["planToken"])
        self.assertIn('level = "Develop"', self.policy.read_text())
        downgrade = self.cli("--permission", "api", "Read")
        change = self.entries(downgrade)["api"]["capabilityChanges"]
        self.assertEqual(set(change["removed"]),
                         {"write", "test", "branch", "worktree", "commit"})

    def test_write_protects_git_metadata_but_develop_can_request_local_git(self):
        self.codex_version("0.200.0")
        self.apply("--permission", "api", "Write")
        config = self.config.read_text()
        self.assertIn(f'{json.dumps(str(self.api))} = "write"', config)
        self.assertIn(f'{json.dumps(str(self.api / ".git"))} = "read"', config)
        self.assertFalse(self.cli("--check", "api", "branch")["decisionAllows"])
        self.assertFalse(self.cli("--check", "api", "worktree")["decisionAllows"])
        self.assertFalse(self.cli("--check", "api", "commit")["decisionAllows"])
        self.apply("--permission", "api", "Develop")
        config = self.config.read_text()
        self.assertIn(f'{json.dumps(str(self.api))} = "write"', config)
        self.assertNotIn(f'{json.dumps(str(self.api / ".git"))} = "read"', config)
        self.assertTrue(self.cli("--check", "api", "commit")["requiresGate"])
        self.assertFalse(self.cli("--check", "api", "push")["decisionAllows"])

    def test_write_protects_linked_worktree_metadata_and_common_git_directory(self):
        self.codex_version("0.200.0")
        self.git(self.api, "-c", "user.name=Fixture", "-c",
                 "user.email=fixture@example.invalid", "commit", "--allow-empty", "-m", "Fixture")
        linked = self.directory / "linked"
        self.git(self.api, "worktree", "add", "-b", "linked-fixture", str(linked))
        self.agents.write_text(self.agents.read_text().replace("../api", "../linked"))
        self.apply("--permission", "api", "Write")
        config = self.config.read_text()
        git_file = linked / ".git"
        worktree_dir = Path(self.git(linked, "rev-parse", "--absolute-git-dir").stdout.strip())
        common_dir = Path(self.git(linked, "rev-parse", "--git-common-dir").stdout.strip())
        if not common_dir.is_absolute():
            common_dir = (linked / common_dir).resolve()
        self.assertIn(f'{json.dumps(str(linked))} = "write"', config)
        for protected in (git_file, worktree_dir, common_dir):
            self.assertIn(f'{json.dumps(str(protected))} = "read"', config)

    def test_develop_cannot_grant_write_to_home_shared_git_metadata(self):
        self.codex_version("0.200.0")
        self.git(self.home, "-c", "user.name=Fixture", "-c",
                 "user.email=fixture@example.invalid", "commit", "--allow-empty", "-m", "Fixture")
        linked = self.directory / "home-linked"
        self.git(self.home, "worktree", "add", "-b", "linked-home-fixture", str(linked))
        self.agents.write_text(self.agents.read_text() +
                               "- linked — ../home-linked — https://github.com/example/home.git\n")
        before = self.files()
        self.cli("--permission", "linked", "Develop", success=False)
        self.assertEqual(self.files(), before)

    def test_git_environment_override_cannot_substitute_checkout_identity(self):
        self.codex_version("0.200.0")
        before = self.files()
        self.environment["GIT_DIR"] = str(self.home / ".git")
        self.environment["GIT_WORK_TREE"] = str(self.api)
        self.cli("--permission", "api", "Develop", success=False)
        self.assertEqual(self.files(), before)

    def test_git_metadata_in_deny_repo_prevents_grant(self):
        self.codex_version("0.200.0")
        denied = self.repo("missing-secret")
        self.git(denied, "-c", "user.name=Fixture", "-c",
                 "user.email=fixture@example.invalid", "commit", "--allow-empty", "-m", "Fixture")
        linked = self.directory / "secret-linked"
        self.git(denied, "worktree", "add", "-b", "derived-fixture", str(linked))
        self.agents.write_text(self.agents.read_text() +
            "- linked — ../secret-linked — https://github.com/example/missing-secret.git\n")
        before = self.files()
        self.cli("--permission", "linked", "Develop", success=False)
        self.assertEqual(self.files(), before)

    def test_higher_level_legacy_fallback_discloses_missing_effective_capability(self):
        self.codex_version("0.100.0")
        for level in ("Write", "Develop", "Full"):
            with self.subTest(level=level):
                plan = self.apply("--permission", "api", level)
                self.assertEqual(plan["configMode"], "read-only")
                self.assertTrue(plan["limitations"])
                self.assertIn('sandbox_mode = "read-only"', self.config.read_text())
                check = self.cli("--check", "api", "write")
                self.assertTrue(check["decisionAllows"])
                self.assertEqual(check["effectiveStatus"], "unverified")

    def test_check_without_setup_or_unknown_operation_fails_closed(self):
        before = self.files()
        result = self.cli_result("--check", "api", "push")
        if result.returncode == 0:
            self.assertFalse(json.loads(result.stdout)["decisionAllows"])
        self.assertEqual(self.files(), before)
        self.apply("--permission", "api", "Full")
        after = self.files()
        self.cli("--check", "api", "arbitrary-command", success=False)
        self.assertEqual(self.files(), after)

    def test_operation_check_does_not_reuse_decision_after_navigation_drift(self):
        self.codex_version("0.200.0")
        self.apply("--permission", "api", "Full")
        self.agents.write_text(self.agents.read_text().replace("../api", "../missing-api"))
        before = self.files()
        result = self.cli_result("--check", "api", "push")
        if result.returncode == 0:
            self.assertFalse(json.loads(result.stdout)["decisionAllows"])
        self.assertEqual(self.files(), before)

    def test_unapproved_or_stale_token_is_rejected_without_writes(self):
        options = ("--permission", "api", "Read")
        plan = self.cli(*options)
        before = self.files()
        self.cli(*options, "--apply", success=False)
        self.cli(*options, "--apply", "--plan-token", "incorrect", success=False)
        self.assertEqual(self.files(), before)
        self.agents.write_text(self.agents.read_text().replace(
            "https://github.com/example/secret.git",
            "https://github.com/another/secret.git",
        ))
        changed = self.files()
        self.cli(*options, "--apply", "--plan-token", plan["planToken"], success=False)
        self.assertEqual(self.files(), changed)

    def test_read_remote_mismatch_rejected_and_deny_can_still_be_previewed(self):
        self.git(self.api, "remote", "set-url", "origin", "https://github.com/other/api.git")
        before = self.files()
        self.cli("--permission", "api", "Read", success=False)
        self.cli("--permission", "secret", "Read", success=False)
        self.assertEqual(self.files(), before)
        plan = self.cli("--permission", "api", "Deny")
        self.assertEqual(self.entries(plan)["api"]["identityStatus"], "not-checked")

    def test_tilde_pointer_paths_use_same_home_navigation_resolution(self):
        expanded_read = "~/" + os.path.relpath(self.api, Path.home())
        self.agents.write_text(self.agents.read_text().replace("../api", expanded_read))
        plan = self.cli("--permission", "api", "Read")
        self.assertEqual(self.entries(plan)["api"]["verifiedRoot"], str(self.api))
        self.assertEqual(self.entries(plan)["api"]["identityStatus"], "verified")

    def test_read_refuses_mismatched_push_remote(self):
        self.git(self.api, "remote", "set-url", "--push", "origin",
                 "https://github.com/elsewhere/api.git")
        before = self.files()
        self.cli("--permission", "api", "Read", success=False)
        self.assertEqual(self.files(), before)

    def test_invalid_alias_and_level_rejected(self):
        before = self.files()
        self.cli("--permission", "unknown", "Read", success=False)
        self.cli("--permission", "api", "Unknown", success=False)
        self.assertEqual(self.files(), before)

    def test_reuses_existing_permission_decisions(self):
        self.apply("--permission", "api", "Read")
        before = self.files()
        plan = self.cli()
        self.assertEqual(self.entries(plan)["api"]["level"], "Read")
        self.assertEqual(self.entries(plan)["api"]["identityStatus"], "verified")
        self.assertEqual(self.entries(plan)["secret"]["level"], "Deny")
        self.assertEqual(self.files(), before)

    def test_existing_local_user_config_and_fake_credential_not_exposed(self):
        self.config.parent.mkdir()
        secret = "SYNTHETIC_PASSWORD_FOR_TEST_ONLY"
        existing = f'model = "example-model"\n[custom.local]\npassword = "{secret}"\n'
        self.config.write_text(existing)
        plan = self.cli("--permission", "api", "Read")
        self.assertNotIn(secret, json.dumps(plan))
        self.assertIn("generated", plan)
        generated = json.dumps(plan["generated"])
        self.assertIn("example/api", generated)
        self.assertIn("sandbox_mode", generated)
        self.assertIn("/.codex/config.toml", generated)
        args = ("--permission", "api", "Read", "--apply", "--plan-token", plan["planToken"])
        result = self.cli_result(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(secret, result.stdout + result.stderr)
        self.assertIn(existing, self.config.read_text())
        self.assertNotIn(secret, self.policy.read_text())

    def test_managed_marker_text_inside_user_multiline_value_is_preserved(self):
        self.config.parent.mkdir()
        original = ('instructions = """\n'
                    '# BEGIN ai-workflow Home permissions\n'
                    'User text that must survive setup\n'
                    '# END ai-workflow Home permissions\n'
                    '"""\n')
        self.config.write_text(original)
        before = self.files()
        preview = self.cli_result("--permission", "api", "Read")
        if preview.returncode:
            self.assertEqual(self.files(), before)
            return
        token = json.loads(preview.stdout)["planToken"]
        self.cli("--permission", "api", "Read", "--apply", "--plan-token", token)
        self.assertIn(original, self.config.read_text())

    def test_decision_policy_is_trackable_even_when_parent_is_ignored(self):
        (self.home / ".gitignore").write_text(".agents/\n")
        before = self.files()
        preview = self.cli_result("--permission", "api", "Read")
        if preview.returncode:
            self.assertEqual(self.files(), before)
            return
        token = json.loads(preview.stdout)["planToken"]
        apply = self.cli_result("--permission", "api", "Read", "--apply", "--plan-token", token)
        if apply.returncode:
            self.assertEqual(self.files(), before)
            return
        self.assertNotEqual(self.git(self.home, "check-ignore", ".agents/permissions.toml",
                                     check=False).returncode, 0)

    def test_refuse_malformed_local_config_without_writing(self):
        self.config.parent.mkdir()
        self.config.write_text('model = "unterminated\n')
        before = self.files()
        self.cli("--permission", "api", "Read", success=False)
        self.assertEqual(self.files(), before)

    def test_refuse_conflicting_sandbox_or_already_tracked_local_config(self):
        self.config.parent.mkdir()
        self.config.write_text('sandbox_mode = "danger-full-access"\n')
        before = self.files()
        self.cli("--permission", "api", "Read", success=False)
        self.assertEqual(self.files(), before)
        self.config.write_text('model = "example-model"\n')
        self.git(self.home, "add", "-f", ".codex/config.toml")
        before = self.files()
        self.cli("--permission", "api", "Read", success=False)
        self.assertEqual(self.files(), before)


if __name__ == "__main__":
    unittest.main()
