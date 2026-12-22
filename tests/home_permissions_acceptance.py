"""Exercise the standalone Home permission setup through its CLI."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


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

    def test_narrow_checkpoint_directory_grant_requires_approved_setup_preview(self):
        self.codex_version("0.200.0")
        run_directory = self.home / ".agents/runs"
        options = ("--permission", "api", "Read")
        before = self.files()
        preview = self.cli(*options)
        self.assertEqual(preview["runtime"]["checkpointGrant"], "write")
        self.assertTrue(preview["runtime"]["checkpointWillCreateDirectory"])
        self.assertIn(".agents/runs", str(preview["runtime"]["checkpointPath"]))
        self.assertFalse(run_directory.exists())
        self.assertEqual(self.files(), before)
        self.cli(*options, "--apply", success=False)
        self.cli(*options, "--apply", "--plan-token", "wrong", success=False)
        self.assertFalse(run_directory.exists())
        self.assertEqual(self.files(), before)
        self.cli(*options, "--apply", "--plan-token", preview["planToken"])
        self.assertTrue(run_directory.is_dir())
        self.assertEqual(self.git(self.home, "check-ignore", ".agents/runs/fictional-run.json").returncode, 0)
        config = self.config.read_text()
        self.assertIn(f'{json.dumps(str(run_directory))} = "write"', config)
        for scope in (self.home, self.home / ".agents", self.home / ".git"):
            self.assertNotIn(f'{json.dumps(str(scope))} = "write"', config)
        self.assertEqual(self.git(self.home, "check-ignore", ".agents/permissions.toml", check=False).returncode, 1)
        (run_directory / "fictional-run.json").write_text("{\"fixture\":true}\n")
        before = self.files()
        repeated = self.cli()
        self.assertFalse(repeated["runtime"]["checkpointWillCreateDirectory"])
        self.assertFalse(repeated["requiresConfirmation"])
        self.assertEqual(self.files(), before)

    def test_checkpoint_grant_rejects_symlink_tracked_checkpoint_and_ignore_negation(self):
        self.codex_version("0.200.0")
        run_directory = self.home / ".agents/runs"
        run_directory.parent.mkdir()
        run_directory.symlink_to(self.api, target_is_directory=True)
        before = self.files()
        self.cli("--permission", "api", "Read", success=False)
        self.assertEqual(self.files(), before)
        self.assertTrue(run_directory.is_symlink())
        run_directory.unlink()
        run_directory.mkdir()
        checkpoint = run_directory / "tracked.json"
        checkpoint.write_text("{}")
        self.git(self.home, "add", "-f", ".agents/runs/tracked.json")
        before = self.files()
        self.cli("--permission", "api", "Read", success=False)
        self.assertEqual(self.files(), before)
        self.git(self.home, "rm", "--cached", ".agents/runs/tracked.json")
        checkpoint.unlink()
        (run_directory.parent / ".gitignore").write_text("!runs/\n!runs/*.json\n")
        before = self.files()
        self.cli("--permission", "api", "Read", success=False)
        self.assertEqual(self.files(), before)

    def test_legacy_profile_cannot_claim_checkpoint_write_grant(self):
        self.codex_version("0.100.0")
        plan = self.cli("--permission", "api", "Read")
        self.assertEqual(plan["runtime"]["checkpointGrant"], "unsupported")
        self.assertNotIn(str(self.home / ".agents/runs") + '" = "write"',
                         json.dumps(plan["generated"]))
        self.assertFalse((self.home / ".agents/runs").exists())

    def test_approved_symlink_checkout_only_emits_canonical_positive_profile_rules(self):
        self.codex_version("0.200.0")
        alias = self.directory / "api-alias"
        alias.symlink_to(self.api, target_is_directory=True)
        denied_alias = self.directory / "missing-secret"
        denied_alias.symlink_to("missing-secret", target_is_directory=True)
        self.agents.write_text(self.agents.read_text().replace("../api —", "../api-alias —"))
        for level, expected, git_access in (("Read", "read", "read"), ("Develop", "write", "write"),
                                            ("Full", "write", "write")):
            with self.subTest(level=level):
                plan = self.cli("--permission", "api", level)
                entries = self.entries(plan)
                self.assertEqual(entries["api"]["verifiedRoot"], str(self.api))
                self.assertEqual(entries["api"]["identityStatus"], "verified")
                self.assertEqual(entries["secret"]["identityStatus"], "not-checked")
                self.assertEqual(entries["secret"]["level"], "Deny")
                config = plan["generated"]["codexManagedSections"]
                self.assertIn(f'{json.dumps(str(self.api))} = "{expected}"', config)
                self.assertIn(f'{json.dumps(str(self.api / ".git"))} = "{git_access}"', config)
                self.assertIn(f'{json.dumps(str(self.api))} = true', config)
                self.assertNotIn(json.dumps(str(alias)), config)
                self.assertIn(f'{json.dumps(str(denied_alias))} = "deny"', config)
                self.assertNotIn(f'{json.dumps(str(denied_alias))} = true', config)
                self.assertNotIn(str(self.api), plan["generated"]["permissionsToml"])
                self.assertIn(hashlib.sha256(b"../api-alias").hexdigest(), plan["generated"]["permissionsToml"])
                self.cli("--permission", "api", level, "--apply", "--plan-token", plan["planToken"])
                self.validate_permissions_receipt(plan["planToken"])
                before = self.files()
                repeated = self.cli()
                self.assertFalse(repeated["requiresConfirmation"])
                self.assertEqual(repeated["changes"], [])
                self.assertEqual(self.files(), before)
        self.assertTrue(denied_alias.is_symlink())
        self.assertEqual(os.readlink(denied_alias), "missing-secret")

    def test_symlink_retarget_requires_fresh_local_profile_preview(self):
        self.codex_version("0.200.0")
        alias = self.directory / "api-alias"
        alias.symlink_to(self.api, target_is_directory=True)
        self.agents.write_text(self.agents.read_text().replace("../api —", "../api-alias —"))
        original = self.apply("--permission", "api", "Full")
        self.assertEqual(self.entries(original)["api"]["verifiedRoot"], str(self.api))
        replacement = self.repo("replacement")
        self.git(replacement, "remote", "set-url", "origin", "https://github.com/example/api.git")
        alias.unlink()
        alias.symlink_to(replacement, target_is_directory=True)
        before = self.files()
        preview = self.cli()
        self.assertTrue(preview["requiresConfirmation"])
        self.assertEqual(preview["repositoryChanges"], [])
        self.assertEqual(self.entries(preview)["api"]["verifiedRoot"], str(replacement))
        config = preview["generated"]["codexManagedSections"]
        self.assertIn(f'{json.dumps(str(replacement))} = "write"', config)
        self.assertNotIn(json.dumps(str(alias)), config)
        self.assertNotIn(f'{json.dumps(str(self.api))} = "write"', config)
        self.assertEqual(self.files(), before)
        self.cli("--apply", "--plan-token", original["planToken"], success=False)
        self.assertEqual(self.files(), before)
        self.cli("--apply", "--plan-token", preview["planToken"])
        self.assertNotIn(f'{json.dumps(str(self.api))} = "write"', self.config.read_text())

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

    def test_full_permission_keeps_common_sensitive_paths_protected(self):
        self.codex_version("0.200.0")
        plan = self.apply("--permission", "api", "Full")
        self.assertEqual(self.entries(plan)["api"]["level"], "Full")
        self.assertTrue(plan["shared"]["protectedPatterns"])
        for path in (".env", "config/.env.local", ".aws/credentials", ".ssh/id_rsa",
                     ".codex/auth.json", "nested/.ssh/id_ed25519"):
            with self.subTest(path=path):
                policy = self.cli("--check-sensitive", "api", path)
                self.assertFalse(policy["decisionAllows"])
                self.assertEqual(policy["effectiveStatus"], "denied-by-decision")
        ordinary = self.cli("--check-sensitive", "api", "src/main.py")
        self.assertTrue(ordinary["decisionAllows"])
        self.assertEqual(ordinary["effectiveStatus"], "unverified")
        self.assertFalse(self.cli("--check-sensitive", "secret", "src/main.py")["decisionAllows"])
        config = self.config.read_text()
        self.assertIn('"deny"', config)
        self.assertNotIn('":root" = "write"', config)

    def test_exact_sensitive_exception_requires_new_approval_and_stays_alias_scoped(self):
        self.codex_version("0.200.0")
        second = self.repo("second")
        self.agents.write_text(self.agents.read_text() +
                               "- second — ../second — https://github.com/example/second.git\n")
        fake_secret = "SYNTHETIC_EXCEPTION_FIXTURE_ONLY"
        (self.api / ".env").write_text(fake_secret)
        (second / ".env").write_text(fake_secret)
        self.apply("--permission", "api", "Full", "--permission", "second", "Read")
        before = self.files()
        options = ("--sensitive-exception", "api", ".env")
        preview = self.cli(*options)
        self.assertNotIn(fake_secret, json.dumps(preview))
        self.assertEqual(self.files(), before)
        self.assertFalse(self.cli("--check-sensitive", "api", ".env")["decisionAllows"])
        self.cli(*options, "--apply", success=False)
        self.cli("--sensitive-exception", "second", ".env", "--apply",
                 "--plan-token", preview["planToken"], success=False)
        self.assertEqual(self.files(), before)
        self.cli(*options, "--apply", "--plan-token", preview["planToken"])
        allowed_exception = self.cli("--check-sensitive", "api", ".env")
        self.assertTrue(allowed_exception["decisionAllows"])
        self.assertEqual(allowed_exception["effectiveStatus"], "unverified")
        self.assertFalse(self.cli("--check-sensitive", "api", ".env.local")["decisionAllows"])
        self.assertFalse(self.cli("--check-sensitive", "api", "nested/.env")["decisionAllows"])
        self.assertFalse(self.cli("--check-sensitive", "second", ".env")["decisionAllows"])
        self.assertNotIn(fake_secret, self.policy.read_text())
        self.assertNotIn(fake_secret, self.config.read_text())
        self.apply("--remove-sensitive-exception", "api", ".env")
        self.assertFalse(self.cli("--check-sensitive", "api", ".env")["decisionAllows"])

    def test_invalid_sensitive_exceptions_fail_without_probe_or_mutation(self):
        self.codex_version("0.200.0")
        self.apply("--permission", "api", "Read")
        (self.api / ".ssh").mkdir()
        secret = self.api / ".env"
        secret.symlink_to(self.directory / "missing-secret" / ".env")
        before = self.files()
        for alias, path in (("secret", ".env"), ("api", "../missing-secret/.env"),
                            ("api", "**/.env"), ("api", "/.env"),
                            ("api", "ordinary.txt"), ("api", ".env"), ("api", ".ssh")):
            with self.subTest(alias=alias, path=path):
                self.cli("--sensitive-exception", alias, path, success=False)
                self.assertEqual(self.files(), before)

    def test_network_defaults_closed_and_requires_exact_allowlist_approval(self):
        self.codex_version("0.200.0")
        self.apply("--permission", "api", "Full")
        self.assertFalse(self.cli("--check-network", "allowed.example.test")["decisionAllows"])
        options = ("--network-domain", "allowed.example.test",
                   "--network-domain", "*.other.example.test")
        before = self.files()
        preview = self.cli(*options)
        self.assertEqual(set(preview["shared"]["networkDomains"]),
                         {"allowed.example.test", "*.other.example.test"})
        self.assertEqual(self.files(), before)
        self.cli(*options, "--apply", success=False)
        self.cli("--network-domain", "different.example.test", "--apply",
                 "--plan-token", preview["planToken"], success=False)
        self.assertEqual(self.files(), before)
        self.cli(*options, "--apply", "--plan-token", preview["planToken"])
        config = self.config.read_text()
        self.assertIn("[permissions.ai-workflow-home.network]", config)
        self.assertIn("enabled = true", config)
        self.assertIn("network_proxy = true", config)
        self.assertIn('"allowed.example.test" = "allow"', config)
        self.assertNotIn('"*" = "allow"', config)
        for domain, allowed in (("allowed.example.test", True),
                                ("x.other.example.test", True),
                                ("other.example.test", False),
                                ("blocked.example.test", False),
                                ("allowed.example.test.evil.test", False)):
            decision = self.cli("--check-network", domain)
            self.assertEqual(decision["decisionAllows"], allowed)
            self.assertEqual(decision["effectiveStatus"],
                             "unverified" if allowed else "denied-by-decision")
        self.assertEqual(set(self.cli()["shared"]["networkDomains"]),
                         {"allowed.example.test", "*.other.example.test"})
        self.apply("--clear-network")
        self.assertFalse(self.cli("--check-network", "allowed.example.test")["decisionAllows"])
        self.assertIn("enabled = false", self.config.read_text())

    def test_network_proxy_merge_preserves_unrelated_features_or_refuses_conflict(self):
        self.codex_version("0.200.0")
        self.config.parent.mkdir()
        self.config.write_text('model = "fixture-model"\n[features]\nfixture_option = true\n')
        self.apply("--network-domain", "example.test")
        config = self.config.read_text()
        self.assertIn('model = "fixture-model"', config)
        self.assertIn("fixture_option = true", config)
        self.assertIn("network_proxy = true", config)
        self.assertEqual(config.count("[features]"), 1)
        self.apply("--clear-network")
        self.assertIn("fixture_option = true", self.config.read_text())
        self.config.write_text('[features]\nnetwork_proxy = false\nfixture_option = true\n')
        before = self.files()
        self.cli("--network-domain", "example.test", success=False)
        self.assertEqual(self.files(), before)

    def test_apex_and_subdomain_pattern_does_not_allow_unrelated_suffixes(self):
        self.codex_version("0.200.0")
        self.apply("--network-domain", "**.example.test")
        for domain, expected in (("example.test", True), ("nested.api.example.test", True),
                                 ("unrelatedexample.test", False), ("example.test.evil", False)):
            self.assertEqual(self.cli("--check-network", domain)["decisionAllows"], expected)

    def test_invalid_network_patterns_cannot_widen_access(self):
        self.codex_version("0.200.0")
        before = self.files()
        for value in ("*", "https://example.test/path", "user:synthetic-token@example.test",
                      "foo.*.example.test"):
            with self.subTest(value=value):
                response = self.cli("--network-domain", value, success=False)
                self.assertNotIn("synthetic-token", response.stdout + response.stderr)
                self.assertEqual(self.files(), before)

    def test_target_checkpoint_grant_requires_ignored_develop_path_and_no_child_mkdir(self):
        self.codex_version("0.200.0")
        runs = self.api / ".agents/runs"
        runs.parent.mkdir()
        self.apply("--permission", "api", "Write")
        self.cli("--allow-target-checkpoint", "api", success=False)
        self.apply("--permission", "api", "Develop")
        self.cli("--allow-target-checkpoint", "api", success=False)
        (self.api / ".gitignore").write_text("/.agents/runs/\n")
        before = self.files()
        preview = self.cli("--allow-target-checkpoint", "api")
        self.assertTrue(preview["requiresConfirmation"])
        checkpoints = preview["runtime"]["targetCheckpoints"]
        self.assertEqual(len(checkpoints), 1)
        entry = checkpoints[0]
        self.assertEqual(entry["selector"], "api")
        self.assertEqual(entry["root"], str(self.api))
        self.assertEqual(entry["repository"], "example/api")
        self.assertIn(".agents/runs", entry["path"])
        self.assertFalse(entry["directoryPresentBefore"])
        self.assertEqual(entry["grant"], "write")
        self.assertIn("api", json.dumps(preview["runtime"]["targetCheckpointChanges"]))
        self.assertFalse(runs.exists())
        self.assertEqual(self.files(), before)
        self.cli("--allow-target-checkpoint", "api", "--apply", success=False)
        self.assertFalse(runs.exists())
        self.cli("--allow-target-checkpoint", "api", "--apply", "--plan-token", preview["planToken"])
        self.assertFalse(runs.exists())
        self.assertEqual((self.api / ".gitignore").read_text(), "/.agents/runs/\n")
        self.assertEqual({path: data for path, data in self.files().items() if path.parts[0] == "api"},
                         {path: data for path, data in before.items() if path.parts[0] == "api"})
        self.assertIn(f'{json.dumps(str(runs))} = "write"', self.config.read_text())
        self.assertNotIn(f'{json.dumps(str(runs.parent))} = "write"', self.config.read_text())
        manifest = json.loads((self.home / ".agents/setup/home-permissions-runtime.json").read_text())
        self.assertIn("api", json.dumps(manifest["targetCheckpointRoutes"]))
        self.assertNotIn(str(self.api).encode(), self.policy.read_bytes())
        repeated = self.cli()
        self.assertFalse(repeated["requiresConfirmation"])
        self.assertFalse(runs.exists())
        self.apply("--remove-target-checkpoint", "api")
        self.assertNotIn(f'{json.dumps(str(runs))} = "write"', self.config.read_text())
        self.assertFalse(runs.exists())

    def test_target_checkpoint_rejects_denied_symlink_tracked_or_ignore_drift(self):
        self.codex_version("0.200.0")
        self.apply("--permission", "api", "Develop")
        self.cli("--allow-target-checkpoint", "secret", success=False)
        runs = self.api / ".agents/runs"
        runs.parent.mkdir()
        (self.api / ".gitignore").write_text("/.agents/runs/\n")
        outside = self.directory / "outside-runs"
        outside.mkdir()
        runs.symlink_to(outside, target_is_directory=True)
        self.cli("--allow-target-checkpoint", "api", success=False)
        runs.unlink()
        runs.mkdir()
        checkpoint = runs / "tracked.json"
        checkpoint.write_text("{}")
        self.git(self.api, "add", "-f", ".agents/runs/tracked.json")
        self.cli("--allow-target-checkpoint", "api", success=False)
        self.git(self.api, "rm", "--cached", ".agents/runs/tracked.json")
        checkpoint.unlink()
        runs.rmdir()
        plan = self.cli("--allow-target-checkpoint", "api")
        (self.api / ".gitignore").write_text("# no effective checkpoint ignore\n")
        before = self.files()
        self.cli("--allow-target-checkpoint", "api", "--apply", "--plan-token", plan["planToken"], success=False)
        self.assertEqual(self.files(), before)
        self.assertFalse(runs.exists())

    def test_tool_runtime_read_requires_exact_preview_and_keeps_machine_path_untracked(self):
        self.codex_version("0.200.0")
        runtime = self.directory / "tool-runtime"
        runtime.mkdir()
        (runtime / "normal.txt").write_text("FIXTURE_RUNTIME_DATA")
        (runtime / ".env").write_text("SYNTHETIC_RUNTIME_SECRET_MUST_NOT_BE_PRINTED")
        self.apply("--permission", "api", "Read", "--tool", "helper", "Allow")
        policy = self.policy.read_bytes()
        before = self.files()
        unchanged = self.cli()
        self.assertFalse(unchanged["requiresConfirmation"])
        self.assertEqual(unchanged["runtime"]["toolRuntimeReads"], [])
        options = ("--tool-runtime-read", "helper", str(runtime))
        preview = self.cli(*options)
        self.assertTrue(preview["requiresConfirmation"])
        grants = preview["runtime"]["toolRuntimeReads"]
        self.assertEqual(len(grants), 1)
        self.assertEqual(grants[0]["tool"], "helper")
        self.assertEqual(grants[0]["path"], str(runtime))
        self.assertIn(str(runtime), json.dumps(preview["runtime"]["toolRuntimeChanges"]))
        self.assertNotIn("SYNTHETIC_RUNTIME_SECRET", json.dumps(preview))
        self.assertEqual(self.files(), before)
        self.cli(*options, "--apply", success=False)
        self.cli(*options, "--apply", "--plan-token", "wrong", success=False)
        self.assertEqual(self.files(), before)
        self.cli(*options, "--apply", "--plan-token", preview["planToken"])
        self.assertEqual(self.policy.read_bytes(), policy)
        self.assertNotIn(str(runtime).encode(), policy)
        generated = self.config.read_text()
        self.assertIn(f'{json.dumps(str(runtime))} = "read"', generated)
        self.assertNotIn(f'{json.dumps(str(runtime))} = "write"', generated)
        self.assertIn(f'{json.dumps(str(runtime))} = true', generated)
        self.assertIn('"**/.env" = "deny"', generated)
        manifest_path = self.home / ".agents/setup/home-permissions-runtime.json"
        manifest = json.loads(manifest_path.read_text())
        self.assertEqual(manifest["toolRuntimeReads"], grants)
        self.assertFalse(manifest["approvalAuthority"])
        self.assertNotIn("SYNTHETIC_RUNTIME_SECRET", json.dumps(manifest))
        self.assertEqual(self.git(self.home, "check-ignore", ".agents/setup/home-permissions-runtime.json").returncode, 0)
        self.assertTrue(self.cli("--check-tool", "helper")["decisionAllows"])
        repeated = self.cli()
        self.assertFalse(repeated["requiresConfirmation"])
        self.assertEqual(repeated["runtime"]["toolRuntimeReads"], grants)
        revoke = ("--remove-tool-runtime-read", "helper", str(runtime))
        preview = self.cli(*revoke)
        self.assertTrue(preview["requiresConfirmation"])
        self.assertEqual(preview["runtime"]["toolRuntimeReads"], [])
        self.assertIn(str(runtime), json.dumps(preview["runtime"]["toolRuntimeChanges"]))
        self.cli(*revoke, "--apply", "--plan-token", preview["planToken"])
        self.assertNotIn(f'{json.dumps(str(runtime))} = "read"', self.config.read_text())
        self.assertEqual(self.policy.read_bytes(), policy)
        self.assertTrue(self.cli("--check-tool", "helper")["decisionAllows"])

    def test_tool_runtime_grants_reject_denied_unknown_noncanonical_sensitive_and_repo_paths(self):
        self.codex_version("0.200.0")
        runtime = self.directory / "runtime"
        runtime.mkdir()
        (runtime / "helper").write_text("fixture")
        secret = runtime / ".env"
        secret.write_text("SYNTHETIC_PRIVATE_NO_READ")
        denied = self.directory / "missing-secret"
        denied.mkdir()
        (denied / "sentinel").write_text("SYNTHETIC_DENIED_DATA")
        alias = self.directory / "alias"
        alias.symlink_to(runtime, target_is_directory=True)
        self.apply("--permission", "api", "Read", "--tool", "helper", "Allow", "--tool", "other", "Deny")
        before = self.files()
        for tool, path in (
            ("other", str(runtime)), ("unknown", str(runtime)),
            ("helper", "runtime/helper"), ("helper", str(runtime / ".." / "runtime")),
            ("helper", str(alias / "helper")), ("helper", str(alias)), ("helper", str(secret)),
            ("helper", str(self.home)), ("helper", str(self.home / "AGENTS.md")),
            ("helper", str(self.api)), ("helper", str(self.api / ".git")),
            ("helper", str(denied)), ("helper", str(denied / "sentinel")),
            ("helper", str(self.directory)), ("helper", str(runtime / "missing")),
        ):
            with self.subTest(tool=tool, path=path):
                result = self.cli("--tool-runtime-read", tool, path, success=False)
                self.assertNotIn("SYNTHETIC_PRIVATE", result.stdout + result.stderr)
                self.assertNotIn("SYNTHETIC_DENIED", result.stdout + result.stderr)
                self.assertEqual(self.files(), before)
        options = ("--tool-runtime-read", "helper", str(runtime / "helper"))
        plan = self.cli(*options)
        actual = runtime / "helper"
        actual.unlink()
        actual.symlink_to(secret)
        changed = self.files()
        self.cli(*options, "--apply", "--plan-token", plan["planToken"], success=False)
        self.assertEqual(self.files(), changed)

    def test_tool_runtime_grant_revoke_and_downgrade_stay_preview_bound(self):
        self.codex_version("0.200.0")
        executable = self.directory / "tool"
        executable.write_text("fixture")
        args = ("--tool", "helper", "Allow", "--tool-runtime-read", "helper", str(executable))
        self.apply(*args)
        self.assertIn(f'{json.dumps(str(executable))} = "read"', self.config.read_text())
        before = self.files()
        downgrade = self.cli("--tool", "helper", "Deny")
        self.assertTrue(downgrade["requiresConfirmation"])
        self.assertEqual(downgrade["runtime"]["toolRuntimeReads"], [])
        self.assertIn(str(executable), json.dumps(downgrade["runtime"]["toolRuntimeChanges"]))
        self.assertEqual(self.files(), before)
        self.cli("--tool", "helper", "Deny", "--apply", "--plan-token", downgrade["planToken"])
        self.assertNotIn(f'{json.dumps(str(executable))} = "read"', self.config.read_text())
        self.assertFalse(self.cli("--check-tool", "helper")["decisionAllows"])
        self.apply(*args)
        executable.unlink()
        revoke = ("--remove-tool-runtime-read", "helper", str(executable))
        self.apply(*revoke)
        self.assertNotIn(f'{json.dumps(str(executable))} = "read"', self.config.read_text())

    def test_tool_decisions_are_explicit_scoped_and_policy_only(self):
        self.codex_version("0.200.0")
        self.apply("--permission", "api", "Full")
        self.assertFalse(self.cli("--check-tool", "git")["decisionAllows"])
        self.assertFalse(self.cli("--check-tool", "docker")["decisionAllows"])
        before = self.files()
        plan = self.cli("--tool", "git", "Allow", "--tool", "docker", "Deny")
        self.assertEqual(self.files(), before)
        self.assertIn("tools", plan["shared"])
        self.cli("--tool", "git", "Allow", "--tool", "docker", "Deny",
                 "--apply", "--plan-token", plan["planToken"])
        allowed = self.cli("--check-tool", "git")
        self.assertTrue(allowed["decisionAllows"])
        self.assertEqual(allowed["effectiveStatus"], "unverified")
        for tool in ("docker", "unknown-tool"):
            self.assertFalse(self.cli("--check-tool", tool)["decisionAllows"])
        self.apply("--tool", "docker", "Allow")
        self.assertTrue(self.cli("--check-tool", "git")["decisionAllows"])
        self.assertTrue(self.cli("--check-tool", "docker")["decisionAllows"])
        self.cli("--tool", "*", "Allow", success=False)

    def test_legacy_reports_shared_limits_without_unfiltered_network(self):
        self.codex_version("0.100.0")
        plan = self.apply("--permission", "api", "Full",
                          "--network-domain", "allowed.example.test", "--tool", "git", "Allow")
        self.assertEqual(plan["configMode"], "read-only")
        joined = " ".join(plan["limitations"]).lower()
        self.assertIn("sensitive", joined)
        self.assertIn("network", joined)
        self.assertIn("tool", joined)
        config = self.config.read_text()
        self.assertIn('sandbox_mode = "read-only"', config)
        self.assertNotIn("network_access = true", config)
        self.assertNotIn("enabled = true", config)
        self.assertEqual(self.entries(plan)["api"]["level"], "Full")
        self.assertEqual(self.cli("--check-network", "allowed.example.test")["effectiveStatus"],
                         "unverified")

    def test_shared_policy_upgrade_preserves_schema_one_repository_decisions(self):
        self.codex_version("0.200.0")
        self.policy.parent.mkdir()
        fingerprint = hashlib.sha256(b"../api").hexdigest()
        self.policy.write_text(
            'schema_version = 1\n[[repositories]]\n'
            'alias = "api"\nrepository = "example/api"\nlevel = "Develop"\n'
            f'pointer_sha256 = "{fingerprint}"\n'
        )
        self.config.parent.mkdir()
        self.config.write_text(
            '# BEGIN ai-workflow Home permissions\n'
            'default_permissions = "ai-workflow-home"\n'
            '# END ai-workflow Home permissions\n'
            'model = "fixture-model"\n'
            '# BEGIN ai-workflow Home filesystem\n'
            '[permissions.ai-workflow-home.filesystem]\n'
            '":minimal" = "read"\n'
            f'{json.dumps(str(self.home))} = "read"\n'
            f'{json.dumps(str(self.api))} = "write"\n'
            f'{json.dumps(str(self.api / ".git"))} = "write"\n'
            '# END ai-workflow Home filesystem\n'
        )
        before = self.files()
        preview = self.cli("--tool", "git", "Allow")
        self.assertEqual(self.entries(preview)["api"]["level"], "Develop")
        self.assertEqual(self.entries(preview)["api"]["previousLevel"], "Develop")
        self.assertEqual(self.files(), before)
        self.cli("--tool", "git", "Allow", "--apply", "--plan-token", preview["planToken"])
        self.assertIn("schema_version = 2", self.policy.read_text())
        self.assertIn('model = "fixture-model"', self.config.read_text())
        self.assertTrue(self.cli("--check", "api", "commit")["decisionAllows"])
        self.assertFalse(self.cli("--check", "api", "push")["decisionAllows"])
        self.assertTrue(self.cli("--check-tool", "git")["decisionAllows"])

    def test_existing_quoted_profile_cannot_merge_unapproved_permissions(self):
        self.codex_version("0.200.0")
        self.config.parent.mkdir()
        self.config.write_text('[permissions."ai-workflow-home"]\nextends = ":workspace"\n')
        before = self.files()
        self.cli("--permission", "api", "Full", success=False)
        self.assertEqual(self.files(), before)

    def test_repeated_setup_is_exact_noop_including_receipt_and_file_mtimes(self):
        self.codex_version("0.200.0")
        self.apply("--permission", "api", "Develop", "--network-domain", "example.test",
                   "--tool", "git", "Allow")
        before = self.files()
        times = {path: (self.directory / path).stat().st_mtime_ns for path in before}
        plan = self.cli()
        self.assertEqual(plan["changes"], [])
        self.assertEqual(plan["repositoryChanges"], [])
        self.assertFalse(plan["requiresConfirmation"])
        self.assertEqual(plan["sharedChanges"]["networkDomains"], {"added": [], "removed": []})
        self.assertEqual(plan["sharedChanges"]["toolDecisions"], [])
        applied = self.cli("--apply", "--plan-token", plan["planToken"])
        self.assertFalse(applied.get("receipt"))
        self.assertEqual(self.files(), before)
        self.assertEqual({path: (self.directory / path).stat().st_mtime_ns for path in before}, times)

    def test_incremental_added_and_removed_repo_deltas_preserve_other_decisions(self):
        self.codex_version("0.200.0")
        self.apply("--permission", "api", "Develop")
        self.agents.write_text(self.agents.read_text().replace(
            "- secret — ../missing-secret — https://github.com/example/secret.git\n",
            "- new — ../does-not-exist — https://github.com/example/new.git\n"))
        before = self.files()
        plan = self.cli()
        changes = {change["alias"]: change for change in plan["repositoryChanges"]}
        self.assertEqual(set(changes), {"secret", "new"})
        self.assertEqual(changes["secret"]["kind"], "removed")
        self.assertEqual(changes["new"]["kind"], "added")
        self.assertEqual(self.entries(plan)["new"]["level"], "Deny")
        self.assertEqual(self.entries(plan)["new"]["identityStatus"], "not-checked")
        self.assertEqual(self.entries(plan)["api"]["level"], "Develop")
        self.assertTrue(plan["requiresConfirmation"])
        self.assertEqual(self.files(), before)
        self.cli("--apply", "--plan-token", plan["planToken"])
        self.assertNotIn("example/secret", self.policy.read_text())
        self.assertIn("example/new", self.policy.read_text())
        self.assertTrue(self.cli("--check", "api", "commit")["decisionAllows"])

    def test_changed_pointer_identity_defaults_deny_until_separately_reapproved(self):
        self.codex_version("0.200.0")
        self.apply("--permission", "api", "Full")
        self.agents.write_text(self.agents.read_text().replace("../api", "../missing-new-api"))
        before = self.files()
        preview = self.cli()
        change = next(item for item in preview["repositoryChanges"] if item["alias"] == "api")
        self.assertEqual(change["kind"], "identity-changed")
        self.assertEqual(change["previousLevel"], "Full")
        self.assertEqual(change["level"], "Deny")
        self.assertEqual(self.entries(preview)["api"]["identityStatus"], "not-checked")
        self.assertFalse(self.cli("--check", "api", "push")["decisionAllows"])
        self.assertEqual(self.files(), before)
        self.cli("--permission", "api", "Full", "--apply", "--plan-token",
                 preview["planToken"], success=False)
        self.assertEqual(self.files(), before)
        self.cli("--apply", "--plan-token", preview["planToken"])
        self.assertIn('level = "Deny"', self.policy.read_text())

    def test_incremental_shared_changes_report_only_added_removed_and_changed(self):
        self.codex_version("0.200.0")
        self.apply("--permission", "api", "Full", "--network-domain", "old.example.test",
                   "--network-domain", "same.example.test", "--tool", "git", "Allow",
                   "--tool", "docker", "Deny", "--sensitive-exception", "api", ".env")
        before = self.files()
        options = ("--network-domain", "same.example.test", "--network-domain", "new.example.test",
                   "--tool", "docker", "Allow", "--remove-sensitive-exception", "api", ".env")
        preview = self.cli(*options)
        changes = preview["sharedChanges"]
        self.assertEqual(changes["networkDomains"], {"added": ["new.example.test"],
                                                      "removed": ["old.example.test"]})
        self.assertEqual(changes["toolDecisions"],
                         [{"name": "docker", "previousDecision": "Deny", "decision": "Allow"}])
        self.assertEqual(changes["sensitiveExceptions"]["added"], [])
        self.assertEqual(len(changes["sensitiveExceptions"]["removed"]), 1)
        self.assertEqual(changes["sensitiveExceptions"]["removed"][0]["alias"], "api")
        self.assertEqual(changes["sensitiveExceptions"]["removed"][0]["path"], ".env")
        self.assertEqual(self.files(), before)
        self.assertEqual(preview["repositoryChanges"], [])
        self.cli(*options, "--apply", "--plan-token", preview["planToken"])
        self.assertTrue(self.cli("--check-tool", "git")["decisionAllows"])
        self.assertFalse(self.cli("--check-network", "old.example.test")["decisionAllows"])
        self.assertFalse(self.cli("--check-sensitive", "api", ".env")["decisionAllows"])

    def validate_permissions_receipt(self, token, *, success=True):
        receipt = self.home / ".agents/setup/home-permissions-receipt.json"
        validator = ROOT / "skills/setup-matt-pocock-skills/scripts/validate_setup_receipt.py"
        result = subprocess.run([sys.executable, "-B", str(validator), str(self.home),
                                 "--receipt", str(receipt), "--plan-token", token],
                                text=True, capture_output=True, env=self.environment)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return receipt

    def test_local_config_only_repair_keeps_durable_receipt(self):
        self.codex_version("0.200.0")
        original = self.apply("--permission", "api", "Read")
        receipt = self.validate_permissions_receipt(original["planToken"])
        evidence = receipt.read_bytes()
        policy = self.policy.read_bytes()
        self.config.unlink()
        plan = self.cli()
        self.assertEqual(plan["repositoryChanges"], [])
        self.assertEqual(plan["localConfigChange"], "missing")
        self.assertEqual({item["path"] for item in plan["changes"]}, {".codex/config.toml"})
        self.assertFalse(plan["receiptWillWrite"])
        self.cli("--apply", "--plan-token", plan["planToken"])
        self.assertEqual(self.policy.read_bytes(), policy)
        self.assertEqual(receipt.read_bytes(), evidence)
        self.validate_permissions_receipt(original["planToken"])

    def test_stale_remote_or_ignore_context_preserves_existing_setup(self):
        self.codex_version("0.200.0")
        self.apply("--permission", "api", "Read")
        options = ("--permission", "api", "Develop")
        preview = self.cli(*options)
        self.git(self.api, "remote", "set-url", "origin", "https://github.com/other/api.git")
        before = self.files()
        self.cli(*options, "--apply", "--plan-token", preview["planToken"], success=False)
        self.assertEqual(self.files(), before)
        self.git(self.api, "remote", "set-url", "origin", "https://github.com/example/api.git")
        preview = self.cli(*options)
        (self.config.parent / ".gitignore").write_text("!config.toml\n")
        before = self.files()
        self.cli(*options, "--apply", "--plan-token", preview["planToken"], success=False)
        self.assertEqual(self.files(), before)

    def test_injected_second_atomic_write_failure_rolls_back_first_write(self):
        self.codex_version("0.200.0")
        options = ("--permission", "api", "Develop")
        preview = self.cli(*options)
        before = self.files()
        spec = importlib.util.spec_from_file_location("fixture_home_permissions", SETUP)
        module = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, "path", [str(SETUP.parent), *sys.path]):
            spec.loader.exec_module(module)
        original_write = module.atomic_write
        calls = []

        def fail_once(target, data):
            calls.append(target)
            if len(calls) == 2:
                raise OSError("synthetic second write failure")
            return original_write(target, data)

        argv = [str(SETUP), str(self.home), *options, "--apply",
                "--plan-token", preview["planToken"]]
        with mock.patch.object(module, "atomic_write", side_effect=fail_once), \
                mock.patch.object(sys, "argv", argv), \
                mock.patch.dict(os.environ, self.environment, clear=True):
            with self.assertRaises(SystemExit):
                module.main()
        self.assertGreaterEqual(len(calls), 2)
        self.assertEqual(self.files(), before)
        self.assertFalse((self.home / ".agents/setup/home-permissions-receipt.json").exists())

    def test_stale_or_tampered_permission_receipt_is_rejected(self):
        self.codex_version("0.200.0")
        self.config.parent.mkdir()
        fake_secret = "SYNTHETIC_CREDENTIAL_DO_NOT_RECORD"
        self.config.write_text(f'[fixture]\npassword = "{fake_secret}"\n')
        initial_ignore = b"# Existing local exclusions\r\n.env"
        (self.home / ".gitignore").write_bytes(initial_ignore)
        preview = self.apply("--permission", "api", "Read")
        self.assertTrue((self.home / ".gitignore").read_bytes().startswith(initial_ignore))
        token = preview["planToken"]
        receipt = self.validate_permissions_receipt(token)
        self.validate_permissions_receipt("sha256:" + "0" * 64, success=False)
        original = receipt.read_bytes()
        record = json.loads(original)
        self.assertEqual(record["planToken"], token)
        self.assertFalse(record["approvalAuthority"])
        self.assertNotIn(fake_secret, receipt.read_text())
        mutations = {item["path"]: item for item in record["mutations"]}
        self.assertEqual(set(mutations), {".agents/permissions.toml", ".gitignore"})
        for path, old in ((".agents/permissions.toml", b""), (".gitignore", initial_ignore)):
            mutation = mutations[path]
            self.assertEqual(mutation["beforeHash"], "sha256:" + hashlib.sha256(old).hexdigest())
            self.assertEqual(mutation["afterHash"], "sha256:" +
                             hashlib.sha256((self.home / path).read_bytes()).hexdigest())
            self.assertEqual(mutation["provenance"], "setup/configuration")
            self.assertTrue(mutation["hunks"])
        self.assertEqual(self.git(self.home, "check-ignore", str(receipt.relative_to(self.home))).returncode, 0)
        self.assertEqual(self.git(self.home, "check-ignore", ".codex/config.toml").returncode, 0)
        record["approvalAuthority"] = True
        receipt.write_text(json.dumps(record))
        self.validate_permissions_receipt(token, success=False)
        receipt.write_bytes(original)
        self.validate_permissions_receipt(token)
        forged = json.loads(original)
        forged["mutations"] = forged["mutations"][1:]
        forged.pop("checksum")
        canonical = json.dumps(forged, sort_keys=True, separators=(",", ":")).encode()
        forged["checksum"] = "sha256:" + hashlib.sha256(canonical).hexdigest()
        receipt.write_text(json.dumps(forged))
        self.validate_permissions_receipt(token, success=False)
        receipt.write_bytes(original)
        original_policy = self.policy.read_bytes()
        self.policy.write_bytes(original_policy + b"# drift\n")
        self.validate_permissions_receipt(token, success=False)
        self.policy.write_bytes(original_policy)
        self.validate_permissions_receipt(token)
        original_config = self.config.read_bytes()
        self.config.write_bytes(original_config + b"# local drift\n")
        self.validate_permissions_receipt(token, success=False)
        self.config.write_bytes(original_config)
        self.validate_permissions_receipt(token)
        for path in (self.policy, self.home / ".gitignore", self.config):
            with self.subTest(mode_drift=path.name):
                mode = path.stat().st_mode & 0o777
                path.chmod(mode ^ 0o100)
                self.validate_permissions_receipt(token, success=False)
                path.chmod(mode)
                self.validate_permissions_receipt(token)

    def test_rollback_if_local_gitignore_overrides_config_exclusion(self):
        self.codex_version("0.200.0")
        self.config.parent.mkdir()
        (self.config.parent / ".gitignore").write_text("!config.toml\n")
        before = self.files()
        preview = self.cli_result("--permission", "api", "Develop")
        if preview.returncode == 0:
            token = json.loads(preview.stdout)["planToken"]
            self.cli("--permission", "api", "Develop", "--apply",
                     "--plan-token", token, success=False)
        self.assertEqual(self.files(), before)
        self.assertFalse((self.home / ".agents/setup/home-permissions-receipt.json").exists())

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
