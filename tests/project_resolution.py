"""Public setup and read-only project selection against disposable sibling repos."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/setup-matt-pocock-skills/scripts"


class ProjectResolution(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.api = self.configure("api")

    def cli(self, script, *args, success=True):
        result = subprocess.run([sys.executable, SCRIPTS / script, *args],
                                text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        if not success:
            self.assertNotIn("Traceback", result.stderr)
        return result.stdout

    def configure(self, name, *options):
        root = self.folder / name
        subprocess.run(["git", "init", "-q", root], check=True)
        subprocess.run(["git", "-C", root, "remote", "add", "origin",
                        f"git@github.com:example/{name}.git"], check=True)
        args = ("configure_repository.py", root, "--github-repository", f"example/{name}",
                "--contract-file", ROOT / ".agents/project-contract.md",
                "--instruction-file", "AGENTS.md", *options)
        preview = self.cli(*args)
        token = next(line.split(": ", 1)[1] for line in preview.splitlines()
                     if line.startswith("Setup plan token: "))
        self.assertFalse((root / "AGENTS.md").exists())
        self.cli(*args, "--apply", "--confirmed", "--workspace-confirmed",
                 "--contract-confirmed", "--plan-token", token)
        return root

    def test_standalone(self):
        selected = json.loads(self.cli("resolve_project.py", self.api))
        self.assertEqual(selected["mode"], "standalone")
        self.assertEqual(selected["root"], str(self.api))
        self.assertEqual(selected["repository"], "example/api")

    def permission_handoff(self, root, *args, success=True):
        result = self.cli("setup_permissions_handoff.py", root, *args, success=success)
        return json.loads(result) if success else result

    def delegated_command(self, route):
        handoff = route["permissionSetup"]
        self.assertEqual(handoff["skill"], "setup-home-repo-permissions")
        self.assertEqual(handoff["permissionDecisionStage"], "separate-preview-and-approval")
        argv = handoff["previewArgv"]
        self.assertIn("-B", argv)
        expected_script = ROOT / "skills/setup-home-repo-permissions/scripts/setup_permissions.py"
        self.assertIn(str(expected_script), argv)
        self.assertIn(route["root"], argv)
        return argv

    def delegated_cli(self, argv, *args, success=True):
        result = subprocess.run([*argv, *args], text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return json.loads(result.stdout) if success else result

    def test_standalone_setup_does_not_route_to_home_permissions(self):
        before = self.snapshot()
        route = self.permission_handoff(self.api)
        self.assertEqual(route["mode"], "standalone")
        self.assertEqual(route["root"], str(self.api))
        self.assertIsNone(route["permissionSetup"])
        self.assertFalse((self.api / ".agents/permissions.toml").exists())
        self.assertFalse((self.api / ".codex/config.toml").exists())
        self.permission_handoff(self.api, "--expect-home", success=False)
        self.assertEqual(self.snapshot(), before)

    def test_new_home_core_setup_and_permission_approval_are_independent(self):
        home = self.folder / "home"
        subprocess.run(["git", "init", "-q", home], check=True)
        subprocess.run(["git", "-C", home, "remote", "add", "origin",
                        "https://github.com/example/home.git"], check=True)
        args = ("configure_repository.py", home, "--github-repository", "example/home",
                "--contract-file", ROOT / ".agents/project-contract.md",
                "--instruction-file", "AGENTS.md",
                "--home-project", "api", "../api", "example/api",
                "--home-project", "missing", "../absent", "example/missing")
        initial = self.snapshot()
        self.permission_handoff(home, "--expect-home", success=False)
        preview = self.cli(*args)
        token = next(line.split(": ", 1)[1] for line in preview.splitlines()
                     if line.startswith("Setup plan token: "))
        self.assertEqual(self.snapshot(), initial)
        self.cli(*args, "--apply", "--confirmed", "--workspace-confirmed",
                 "--contract-confirmed", "--plan-token", token)
        self.assertFalse((home / ".agents/permissions.toml").exists())
        self.assertFalse((home / ".codex/config.toml").exists())
        self.assertFalse((home / ".agents/setup/home-permissions-receipt.json").exists())
        original_child = {path: content for path, content in initial.items() if self.api in path.parents}
        self.assertEqual({path: content for path, content in self.snapshot().items()
                          if self.api in path.parents}, original_child)
        protected_core = {path: (home / path).read_bytes() for path in
                          ("AGENTS.md", ".agents/project-contract.md",
                           "docs/agents/issue-tracker.md", "docs/agents/domain.md",
                           ".agents/setup/receipt.json")}
        before_handoff = self.snapshot()
        route = self.permission_handoff(home, "--expect-home")
        self.assertEqual(route["mode"], "home")
        self.assertEqual(route["root"], str(home))
        argv = self.delegated_command(route)
        self.assertEqual(self.snapshot(), before_handoff)
        permission_preview = self.delegated_cli(argv, "--permission", "api", "Read")
        levels = {entry["alias"]: entry["level"] for entry in permission_preview["repositories"]}
        self.assertEqual(levels, {"api": "Read", "missing": "Deny"})
        self.assertTrue(permission_preview["requiresConfirmation"])
        self.assertEqual(self.snapshot(), before_handoff)
        self.delegated_cli(argv, "--permission", "api", "Read", "--apply",
                           "--plan-token", token, success=False)
        self.assertEqual(self.snapshot(), before_handoff)
        applied = self.delegated_cli(argv, "--permission", "api", "Read", "--apply",
                                      "--plan-token", permission_preview["planToken"])
        self.assertEqual(applied["status"], "applied")
        self.assertTrue((home / ".agents/permissions.toml").is_file())
        self.assertTrue((home / ".codex/config.toml").is_file())
        self.assertTrue((home / ".agents/setup/home-permissions-receipt.json").is_file())
        self.assertEqual({path: (home / path).read_bytes() for path in protected_core},
                         protected_core)
        self.cli("validate_setup_receipt.py", home, "--receipt",
                 ".agents/setup/home-permissions-receipt.json",
                 "--plan-token", permission_preview["planToken"])
        self.assertEqual({path: content for path, content in self.snapshot().items()
                          if self.api in path.parents}, original_child)
        self.assertFalse((self.folder / "absent").exists())
        # Exercise the previous release's origin-based receipt shape without
        # requiring a real user's existing checkout or installing old Skills.
        receipt_path = home / ".agents/setup/home-permissions-receipt.json"
        legacy = json.loads(receipt_path.read_text())
        binding = legacy["approvedPlan"]["binding"]
        binding["inputs"].pop("docs/agents/issue-tracker.md")
        def canonical(value):
            return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()

        old_token = "sha256:" + hashlib.sha256(canonical(binding)).hexdigest()
        legacy["approvedPlan"]["token"] = old_token
        legacy["planToken"] = old_token
        legacy.pop("checksum")
        legacy["checksum"] = "sha256:" + hashlib.sha256(canonical(legacy)).hexdigest()
        receipt_path.write_text(json.dumps(legacy))
        self.cli("validate_setup_receipt.py", home, "--receipt",
                 ".agents/setup/home-permissions-receipt.json", "--plan-token", old_token)
        final = self.snapshot()
        repeated = self.permission_handoff(home, "--expect-home")
        no_change = self.delegated_cli(self.delegated_command(repeated))
        self.assertFalse(no_change["requiresConfirmation"])
        self.assertEqual(no_change["repositoryChanges"], [])
        self.assertEqual(self.snapshot(), final)

    def test_home_user_owned_navigation_and_custom_remote_remain_supported(self):
        home = self.folder / "custom-home"
        subprocess.run(["git", "init", "-q", home], check=True)
        subprocess.run(["git", "-C", home, "remote", "add", "source",
                        "https://github.com/example/custom-home.git"], check=True)
        target = self.folder / "custom-target"
        subprocess.run(["git", "init", "-q", target], check=True)
        subprocess.run(["git", "-C", target, "remote", "add", "service-source",
                        "https://github.com/example/custom-target.git"], check=True)
        target_args = ("configure_repository.py", target, "--github-repository", "example/custom-target",
                       "--remote-name", "service-source", "--contract-file", ROOT / ".agents/project-contract.md",
                       "--instruction-file", "AGENTS.md")
        target_preview = self.cli(*target_args)
        target_token = next(line.split(": ", 1)[1] for line in target_preview.splitlines()
                            if line.startswith("Setup plan token: "))
        self.cli(*target_args, "--apply", "--confirmed", "--workspace-confirmed",
                 "--contract-confirmed", "--plan-token", target_token)
        user_text = ("# Local instructions\nPreserve deployment conventions.\n\n"
                     "## Other Repos\n\n- api — ../custom-target — https://github.com/example/custom-target.git\n")
        (home / "AGENTS.md").write_text(user_text)
        (home / "CLAUDE.md").write_text("# Existing Claude notes\nPreserve local guidance.\n")
        before = self.snapshot()
        self.permission_handoff(home, "--expect-home", success=False)
        self.assertEqual(self.snapshot(), before)
        args = ("configure_repository.py", home, "--github-repository", "example/custom-home",
                "--remote-name", "source", "--contract-file", ROOT / ".agents/project-contract.md",
                "--instruction-file", "AGENTS.md")
        preview = self.cli(*args)
        token = next(line.split(": ", 1)[1] for line in preview.splitlines()
                     if line.startswith("Setup plan token: "))
        self.cli(*args, "--apply", "--confirmed", "--workspace-confirmed",
                 "--contract-confirmed", "--plan-token", token)
        self.assertIn(user_text.strip(), (home / "AGENTS.md").read_text())
        self.assertIn("Preserve local guidance.", (home / "CLAUDE.md").read_text())
        route = self.permission_handoff(home, "--expect-home")
        argv = self.delegated_command(route)
        target_before = {path: content for path, content in self.snapshot().items()
                         if target in path.parents}
        permission = self.delegated_cli(argv, "--permission", "api", "Read")
        self.assertEqual(permission["home"], "example/custom-home")
        self.assertEqual(permission["repositories"][0]["identityStatus"], "verified")
        self.delegated_cli(argv, "--permission", "api", "Read", "--apply",
                           "--plan-token", permission["planToken"])
        self.assertEqual({path: content for path, content in self.snapshot().items()
                          if target in path.parents}, target_before)
        receipt = json.loads((home / ".agents/setup/home-permissions-receipt.json").read_text())
        self.assertEqual(receipt["repository"]["remoteName"], "source")
        self.cli("validate_setup_receipt.py", home, "--receipt",
                 ".agents/setup/home-permissions-receipt.json",
                 "--plan-token", permission["planToken"])
        self.assertIn(user_text.strip(), (home / "AGENTS.md").read_text())
        self.assertIn("Preserve local guidance.", (home / "CLAUDE.md").read_text())

    def test_home_handoff_rejects_ambiguous_or_drifted_core_setup(self):
        home = self.home()
        environment = dict(os.environ)
        environment["GIT_DIR"] = str(self.api / ".git")
        environment["GIT_WORK_TREE"] = str(home)
        before = self.snapshot()
        result = subprocess.run([sys.executable, str(SCRIPTS / "setup_permissions_handoff.py"),
                                 str(home), "--expect-home"], env=environment,
                                text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.snapshot(), before)
        instructions = home / "AGENTS.md"
        original = instructions.read_text()
        pointer = next(line for line in original.splitlines() if "../api" in line)
        instructions.write_text(original.replace(pointer, pointer + "\n" + pointer))
        before = self.snapshot()
        self.permission_handoff(home, "--expect-home", success=False)
        self.assertEqual(self.snapshot(), before)
        instructions.write_text(original)
        (home / ".agents/project-contract.md").unlink()
        before = self.snapshot()
        self.permission_handoff(home, "--expect-home", success=False)
        self.assertEqual(self.snapshot(), before)

    def home(self):
        return self.configure("home", "--home-project", "api", "../api", "example/api")

    def snapshot(self):
        return {p: p.read_bytes() for p in self.folder.rglob("*")
                if p.is_file() and ".git" not in p.parts}

    def test_home_setup_and_read_only_resolution(self):
        home = self.home()
        self.cli("validate_setup_receipt.py", home)
        before = self.snapshot()
        selected = json.loads(self.cli("resolve_project.py", home, "--target", "api"))
        self.assertEqual(selected["mode"], "home")
        self.assertEqual(selected["root"], str(self.api))
        self.assertEqual(selected["repository"], "example/api")
        self.assertEqual(self.snapshot(), before)

    def test_refuse_ambiguous_or_missing_target(self):
        home = self.home()
        self.cli("resolve_project.py", home, success=False)
        self.cli("resolve_project.py", home, "--target", "unknown", success=False)
        self.cli("resolve_project.py", self.api, "--target", "api", success=False)
        instructions = home / "AGENTS.md"
        content = instructions.read_text()
        pointer = next(line for line in content.splitlines() if "../api" in line)
        instructions.write_text(content.replace(pointer, pointer + "\n" + pointer))
        self.cli("resolve_project.py", home, "--target", "api", success=False)

    def test_refuse_drifted_remote_on_either_side(self):
        home = self.home()
        for root in (self.api, home):
            with self.subTest(repository=root.name):
                git = ["git", "-C", root, "config"]
                subprocess.run([*git, "remote.origin.pushurl", "git@github.com:other/fork.git"],
                               check=True)
                self.cli("resolve_project.py", home, "--target", "api", success=False)
                subprocess.run([*git, "--unset", "remote.origin.pushurl"], check=True)

    def test_pointer_must_agree_with_target_even_when_both_setups_are_valid(self):
        home = self.configure("home", "--home-project", "api", "../api", "example/ui")
        self.cli("resolve_project.py", home, "--target", "api", success=False)

    def test_refuse_missing_target_contract(self):
        home = self.home()
        (self.api / ".agents/project-contract.md").unlink()
        self.cli("resolve_project.py", home, "--target", "api", success=False)


if __name__ == "__main__":
    unittest.main()
