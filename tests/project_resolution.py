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
        return result.stdout if success else result.stderr + result.stdout

    def configure(self, name, *options):
        root = self.folder / name
        subprocess.run(["git", "init", "-q", root], check=True)
        subprocess.run(["git", "-C", root, "remote", "add", "origin",
                        f"git@github.com:example/{name}.git"], check=True)
        args = ("configure_repository.py", root, "--github-repository", f"example/{name}",
                "--contract-file", ROOT / "tests/fixtures/legacy-project-contract.md",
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

    def policy_fixture(self, complete="make verify", include_complete=True):
        agents = self.api / "AGENTS.md"
        instructions = "\n## Engineering practices\n"
        if include_complete:
            instructions += f"Run `{complete}` for complete verification.\n"
        instructions += (
            "For focused tests run `make unit`.\n"
            "## Project-specific restrictions\n"
            "- Never modify generated schema files.\n"
        )
        agents.write_text(agents.read_text() + instructions)
        (self.api / "Makefile").write_text("verify:\n\t@true\nunit:\n\t@true\n")
        (self.api / "README.md").write_text(
            "# Development\n\nRun `make verify` for complete verification.\n"
        )
        workflows = self.api / ".github/workflows"
        workflows.mkdir(parents=True)
        (workflows / "verify.yml").write_text(
            "name: Verify\non: [push]\njobs:\n  verify:\n"
            "    runs-on: ubuntu-latest\n    steps:\n      - run: make verify\n"
        )
        return self.api / ".agents/project-contract.md"

    def discover_policy(self, success=True):
        result = self.cli("discover_project_policy.py", self.api, success=success)
        return json.loads(result) if success else result

    def test_agents_policy_is_discovered_without_standalone_contract(self):
        self.policy_fixture().unlink()
        before = self.snapshot()
        policy = self.discover_policy()
        self.assertEqual(policy["completeVerification"], "make verify")
        self.assertIn("make unit", policy["focusedVerification"])
        self.assertIn("Never modify generated schema files.", policy["restrictions"])
        evidence = json.dumps(policy["sources"])
        for path in ("AGENTS.md", "Makefile", "README.md", "verify.yml", "git"):
            self.assertIn(path, evidence, path)
        self.cli("validate_setup.py", self.api, "--require-project-policy", "--require-github",
                 "--remote-name", "origin")
        selected = json.loads(self.cli("resolve_project.py", self.api))
        self.assertEqual(selected["mode"], "standalone")
        self.assertEqual(selected["repository"], "example/api")
        self.assertEqual(before, self.snapshot())

    def test_project_policy_does_not_depend_on_named_markdown_sections(self):
        self.policy_fixture().unlink()
        agents = self.api / "AGENTS.md"
        contents = agents.read_text().split("\n## Engineering practices\n", 1)[0]
        agents.write_text(contents + (
            "\nBefore handing off, execute make verify.\n"
            "For targeted checks execute make unit.\n"
            "Never modify generated schema files.\n"
        ))
        before = self.snapshot()
        policy = self.discover_policy()
        self.assertEqual(policy["completeVerification"], "make verify")
        self.assertIn("make unit", policy["focusedVerification"])
        self.assertIn("Never modify generated schema files.", policy["restrictions"])
        self.assertEqual(before, self.snapshot())

    def assert_policy_blocked(self, *details):
        before = self.snapshot()
        error = self.discover_policy(success=False)
        for detail in details:
            self.assertIn(detail, error)
        self.cli("validate_setup.py", self.api, "--require-project-policy", "--require-github",
                 "--remote-name", "origin", success=False)
        self.cli("resolve_project.py", self.api, success=False)
        self.assertEqual(before, self.snapshot())

    def test_focused_test_cannot_replace_missing_complete_verification(self):
        self.policy_fixture(include_complete=False).unlink()
        self.assert_policy_blocked("AGENTS.md")

    def test_genuine_conflict_between_agents_and_legacy_contract_blocks(self):
        contract = self.policy_fixture()
        contract.write_text(contract.read_text().replace("make verify", "make unit"))
        self.assert_policy_blocked("AGENTS.md", "project-contract.md", "make verify", "make unit")

    def test_complete_verification_disagrees_with_repository_documentation(self):
        self.policy_fixture().unlink()
        (self.api / "README.md").write_text(
            "# Developing\n\nRun `make unit` for complete verification.\n"
        )
        self.assert_policy_blocked("AGENTS.md", "README.md", "make verify", "make unit")

    def test_complete_verification_disagrees_with_ci(self):
        self.policy_fixture().unlink()
        workflow = self.api / ".github/workflows/verify.yml"
        workflow.write_text(workflow.read_text().replace("make verify", "make unit"))
        self.assert_policy_blocked("verify.yml", "make verify", "make unit")

    def test_complete_verification_target_does_not_exist_in_build_tool(self):
        self.policy_fixture().unlink()
        (self.api / "Makefile").write_text("unit:\n\t@true\n")
        self.assert_policy_blocked("Makefile", "make verify")

    def test_legacy_policy_cannot_silently_ignore_explicit_conflicting_docs(self):
        (self.api / "README.md").write_text(
            "# Development\n\nRun `make unit` for complete verification.\n"
        )
        self.assert_policy_blocked("project-contract.md", "README.md", "make verify", "make unit")

    def test_focused_ci_workflow_does_not_conflict_with_full_verification(self):
        self.policy_fixture().unlink()
        (self.api / ".github/workflows/unit-tests.yml").write_text(
            "name: Unit tests\non: [push]\njobs:\n  unit:\n"
            "    runs-on: ubuntu-latest\n    steps:\n      - run: make unit\n"
        )
        (self.api / ".github/workflows/tests.yml").write_text(
            "name: Tests\non: [push]\njobs:\n  tests:\n"
            "    runs-on: ubuntu-latest\n    steps:\n      - run: make test\n"
        )
        before = self.snapshot()
        self.assertEqual(self.discover_policy()["completeVerification"], "make verify")
        self.cli("resolve_project.py", self.api)
        self.assertEqual(before, self.snapshot())

    def test_prohibited_focused_verification_cannot_be_selected(self):
        self.policy_fixture().unlink()
        agents = self.api / "AGENTS.md"
        agents.write_text(agents.read_text() + "Never run `make unit`.\n")
        self.assert_policy_blocked("AGENTS.md", "make unit")

    def test_legacy_build_target_is_checked_when_build_information_exists(self):
        (self.api / "Makefile").write_text("unit:\n\t@true\n")
        self.assert_policy_blocked("Makefile", "make verify")

    def test_legacy_complete_verification_is_scoped_to_verification_section(self):
        contract = self.api / ".agents/project-contract.md"
        text = contract.read_text()
        contract.write_text(text.replace(
            "## Verification\n", "## Notes\n- Complete verification: make unit\n\n## Verification\n", 1
        ))
        before = self.snapshot()
        self.assertEqual(self.discover_policy()["completeVerification"], "make verify")
        self.assertEqual(before, self.snapshot())

    def test_package_script_arguments_do_not_change_declared_script_name(self):
        initial = "npm test -- --runInBand"
        self.policy_fixture(complete=initial).unlink()
        agents = self.api / "AGENTS.md"
        instructions = agents.read_text()
        workflow = self.api / ".github/workflows/verify.yml"
        original_workflow = workflow.read_text()
        (self.api / "package.json").write_text('{"scripts": {"test": "jest", "verify": "jest"}}')
        for command in (initial, "npm run verify -- --coverage"):
            with self.subTest(command=command):
                agents.write_text(instructions.replace(initial, command))
                (self.api / "README.md").write_text(
                    f"# Test\nRun `{command}` for complete verification.\n"
                )
                workflow.write_text(original_workflow.replace("make verify", command))
                before = self.snapshot()
                self.assertEqual(self.discover_policy()["completeVerification"], command)
                self.cli("resolve_project.py", self.api)
                self.assertEqual(before, self.snapshot())

    def test_invalid_package_script_definition_reports_concrete_evidence(self):
        self.policy_fixture(complete="npm test").unlink()
        (self.api / "README.md").write_text("# Test\nRun `npm test` for complete verification.\n")
        workflow = self.api / ".github/workflows/verify.yml"
        workflow.write_text(workflow.read_text().replace("make verify", "npm test"))
        for package in ("[]", '{"scripts": null}'):
            with self.subTest(package=package):
                (self.api / "package.json").write_text(package)
                self.assert_policy_blocked("package.json")

    def test_legacy_contract_remains_valid_without_new_agents_policy(self):
        before = self.snapshot()
        policy = self.discover_policy()
        self.assertEqual(policy["completeVerification"], "make verify")
        self.assertIn(".agents/project-contract.md", json.dumps(policy["sources"]))
        self.cli("validate_setup.py", self.api, "--require-contract", "--require-github",
                 "--remote-name", "origin")
        self.cli("resolve_project.py", self.api)
        self.assertEqual(before, self.snapshot())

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
        result = subprocess.run([*argv, *args], text=True, capture_output=True,
                                env=getattr(self, "runtime_environment", None))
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
                "--contract-file", ROOT / "tests/fixtures/legacy-project-contract.md",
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
                       "--remote-name", "service-source", "--contract-file", ROOT / "tests/fixtures/legacy-project-contract.md",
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
                "--remote-name", "source", "--contract-file", ROOT / "tests/fixtures/legacy-project-contract.md",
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

    def grant_permissions(self, home, *options):
        helper = ROOT / "skills/setup-home-repo-permissions/scripts/setup_permissions.py"
        argv = [sys.executable, "-B", str(helper), str(home)]
        plan = self.delegated_cli(argv, *options)
        self.delegated_cli(argv, *options, "--apply", "--plan-token", plan["planToken"])

    def home(self, *, approved=True):
        home = self.configure("home", "--home-project", "api", "../api", "example/api")
        if approved:
            self.grant_permissions(home, "--permission", "api", "Read")
        return home

    def nested_home(self, *, root_level="Read"):
        project = self.configure("project", "--home-project", "api", "../api", "example/api")
        self.grant_permissions(project, "--permission", "api", "Full")
        home = self.configure("nested-home", "--home-project", "project", "../project",
                              "example/project")
        self.grant_permissions(home, "--permission", "project", root_level)
        return home, project

    def snapshot(self):
        return {p: p.read_bytes() for p in self.folder.rglob("*")
                if p.is_file() and ".git" not in p.parts}

    def test_home_setup_and_read_only_resolution(self):
        home = self.home(approved=False)
        self.cli("validate_setup_receipt.py", home)
        self.grant_permissions(home, "--permission", "api", "Read")
        before = self.snapshot()
        selected = json.loads(self.cli("resolve_project.py", home, "--target", "api"))
        self.assertEqual(selected["mode"], "home")
        self.assertEqual(selected["root"], str(self.api))
        self.assertEqual(selected["repository"], "example/api")
        self.assertEqual(selected["permissionLevel"], "Read")
        self.assertEqual(selected["effectiveStatus"], "unverified")
        self.assertEqual(selected["route"][0]["alias"], "api")
        self.assertEqual(selected["route"][0]["target"]["role"], "service")
        self.assertEqual(self.snapshot(), before)

    def test_symlink_home_navigation_enrolls_only_canonical_roots_in_runtime_profile(self):
        self.runtime_profile()
        api_alias = self.folder / "api-link"
        api_alias.symlink_to(self.api, target_is_directory=True)
        project = self.configure("project", "--home-project", "api", "../api-link", "example/api")
        self.grant_permissions(project, "--permission", "api", "Develop")
        project_alias = self.folder / "project-link"
        project_alias.symlink_to(project, target_is_directory=True)
        home = self.configure("root-home", "--home-project", "project", "../project-link", "example/project")
        self.grant_permissions(home, "--permission", "project", "Read")
        before = self.snapshot()
        selected = json.loads(self.cli("resolve_project.py", home, "--target", "project/api"))
        direct = json.loads(self.cli("resolve_project.py", project, "--target", "api"))
        self.assertEqual(selected["root"], str(self.api))
        self.assertEqual(selected["permissionLevel"], "Develop")
        self.assertEqual(direct["root"], selected["root"])
        self.assertEqual(direct["permissionLevel"], selected["permissionLevel"])
        self.assertEqual(self.snapshot(), before)
        self.assertTrue(self.runtime_check(home, "project/api", "commit")["operationBlocked"])
        self.runtime_setup(home, "--include-route", "project/api")
        root_config = (home / ".codex/config.toml").read_text()
        project_config = (project / ".codex/config.toml").read_text()
        for config in (root_config, project_config):
            self.assertIn(f'{json.dumps(str(self.api))} = "write"', config)
            self.assertIn(f'{json.dumps(str(self.api))} = true', config)
            self.assertNotIn(json.dumps(str(api_alias)), config)
            self.assertNotIn(json.dumps(str(project_alias)), config)
        self.assertIn(f'{json.dumps(str(project))} = "read"', root_config)
        self.assertIn(f'{json.dumps(str(project))} = true', root_config)
        allowed = self.runtime_check(home, "project/api", "commit")
        self.assertFalse(allowed["operationBlocked"])
        self.assertEqual(allowed["effectiveStatus"], "unverified")
        self.assertFalse(self.runtime_setup(home, apply=False)["requiresConfirmation"])
        # Older duplicated positive lexical entries can fail sandbox startup;
        # drift toward that invalid configuration must block preflight.
        config_path = project / ".codex/config.toml"
        for section, rule in (("[permissions.ai-workflow-home.filesystem]", f'{json.dumps(str(api_alias))} = "write"'),
                              ("[permissions.ai-workflow-home.workspace_roots]", f'{json.dumps(str(api_alias))} = true')):
            config_path.write_text(project_config.replace(section, section + "\n" + rule))
            result = self.runtime_check(project, "api", "commit")
            self.assertTrue(result["operationBlocked"])
            self.assertEqual(result["configurationStatus"], "drift")
        config_path.write_text(project_config)
        # Retargeting the registered route to a different identity cannot
        # silently change the pinned runtime configuration.
        api_alias.unlink()
        api_alias.symlink_to(project, target_is_directory=True)
        self.assertTrue(self.runtime_check(home, "project/api", "commit")["operationBlocked"])

    def test_nested_selector_has_same_leaf_permission_as_direct_project_home(self):
        home, project = self.nested_home()
        before = self.snapshot()
        root_selected = json.loads(self.cli("resolve_project.py", home, "--target", "project/api"))
        direct = json.loads(self.cli("resolve_project.py", project, "--target", "api"))
        for result in (root_selected, direct):
            self.assertEqual(result["root"], str(self.api))
            self.assertEqual(result["repository"], "example/api")
            self.assertEqual(result["permissionLevel"], "Full")
            self.assertEqual(result["effectiveStatus"], "unverified")
        root_route = root_selected["route"]
        self.assertEqual(len(root_route), 2)
        self.assertEqual(root_route[0]["home"], {"root": str(home), "repository": "example/nested-home"})
        self.assertEqual(root_route[0]["target"], {"root": str(project), "repository": "example/project",
                                                  "role": "project-home"})
        self.assertEqual(root_route[0]["permissionLevel"], "Read")
        self.assertEqual(root_route[1], direct["route"][0])
        self.assertEqual(root_route[1]["permissionLevel"], "Full")
        project_only = json.loads(self.cli("resolve_project.py", home, "--target", "project"))
        self.assertEqual(project_only["root"], str(project))
        self.assertEqual(project_only["permissionLevel"], "Read")
        self.assertEqual(len(project_only["route"]), 1)
        self.assertEqual(self.snapshot(), before)
        self.grant_permissions(project, "--permission", "api", "Deny")
        (self.api / "AGENTS.md").unlink()
        (self.api / "AGENTS.md").mkdir()
        before = self.snapshot()
        for launch, selector in ((home, "project/api"), (project, "api")):
            denial = self.cli("resolve_project.py", launch, "--target", selector, success=False)
            self.assertIn("den", denial.lower())
            self.assertNotIn("regular file", denial.lower())
        self.assertEqual(self.snapshot(), before)

    def test_denied_intermediate_or_missing_decision_stops_before_target_probe(self):
        home, project = self.nested_home(root_level="Deny")
        # A malformed target document must not be read to decide a denied hop.
        (project / "AGENTS.md").unlink()
        (project / "AGENTS.md").mkdir()
        before = self.snapshot()
        message = self.cli("resolve_project.py", home, "--target", "project/api", success=False)
        self.assertIn("den", message.lower())
        self.assertNotIn("regular file", message.lower())
        self.assertEqual(self.snapshot(), before)

        unconfigured = self.configure("no-policy", "--home-project", "ghost", "../missing-target",
                                      "example/missing")
        before = self.snapshot()
        message = self.cli("resolve_project.py", unconfigured, "--target", "ghost", success=False)
        self.assertTrue("den" in message.lower() or "permission" in message.lower())
        self.assertNotIn("No such file", message)
        self.assertEqual(self.snapshot(), before)

    def test_nonselected_sibling_and_denied_leaf_are_not_resolved(self):
        unrelated = self.configure("unrelated")
        home = self.configure("lazy-home", "--home-project", "api", "../api", "example/api",
                              "--home-project", "unused", "../unrelated", "example/unrelated",
                              "--home-project", "loop", "../loop", "example/loop")
        self.grant_permissions(home, "--permission", "api", "Read", "--permission", "unused", "Read")
        (unrelated / "AGENTS.md").unlink()
        (unrelated / "AGENTS.md").mkdir()
        (self.folder / "loop").symlink_to("loop")
        before = self.snapshot()
        selected = json.loads(self.cli("resolve_project.py", home, "--target", "api"))
        self.assertEqual(selected["root"], str(self.api))
        denied = self.cli("resolve_project.py", home, "--target", "loop", success=False)
        self.assertIn("den", denied.lower())
        self.assertNotIn("symlink loop", denied.lower())
        self.assertEqual(self.snapshot(), before)
        instructions = home / "AGENTS.md"
        instructions.write_text(instructions.read_text().replace("../api —", "../changed-loop —"))
        (self.folder / "changed-loop").symlink_to("changed-loop")
        before = self.snapshot()
        stale = self.cli("resolve_project.py", home, "--target", "api", success=False)
        self.assertTrue("den" in stale.lower() or "stale" in stale.lower())
        self.assertNotIn("symlink loop", stale.lower())
        self.assertEqual(self.snapshot(), before)

    def test_drifted_approved_symlink_cannot_probe_declared_denied_sibling(self):
        blocked = self.configure("blocked")
        home = self.configure("alias-home", "--home-project", "api", "../api", "example/api",
                              "--home-project", "blocked", "../blocked", "example/blocked")
        self.grant_permissions(home, "--permission", "api", "Full")
        self.api.rename(self.folder / "api-original")
        self.api.symlink_to(blocked)
        (blocked / "AGENTS.md").unlink()
        (blocked / "AGENTS.md").mkdir()
        before = self.snapshot()
        denial = self.cli("resolve_project.py", home, "--target", "api", success=False)
        self.assertTrue(any(word in denial.lower() for word in ("den", "ambiguous", "shares", "overlap")))
        self.assertNotIn("regular file", denial.lower())
        self.assertEqual(self.snapshot(), before)
        self.api.unlink()
        (self.folder / "api-original").rename(self.api)
        (self.api / ".git").rename(self.api / ".git-fixture-backup")
        (self.api / ".git").write_text(f"gitdir: {blocked / '.git'}\n")
        before = self.snapshot()
        denial = self.cli("resolve_project.py", home, "--target", "api", success=False)
        self.assertIn("den", denial.lower())
        self.assertIn("metadata", denial.lower())
        self.assertEqual(self.snapshot(), before)

    def test_nested_route_cannot_enter_an_ancestor_home_denied_checkout(self):
        blocked = self.configure("blocked")
        project = self.configure("project", "--home-project", "api", "../api", "example/api")
        self.grant_permissions(project, "--permission", "api", "Full")
        home = self.configure("ancestor-home", "--home-project", "project", "../project", "example/project",
                              "--home-project", "blocked", "../blocked", "example/blocked")
        self.grant_permissions(home, "--permission", "project", "Read")
        self.api.rename(self.folder / "api-original")
        self.api.symlink_to(blocked)
        (blocked / "AGENTS.md").unlink()
        (blocked / "AGENTS.md").mkdir()
        before = self.snapshot()
        denial = self.cli("resolve_project.py", home, "--target", "project/api", success=False)
        self.assertIn("den", denial.lower())
        self.assertNotIn("regular file", denial.lower())
        self.assertEqual(self.snapshot(), before)

    def test_nested_cycles_and_bad_segment_selectors_fail_without_mutation(self):
        project = self.configure("cycle-project", "--home-project", "back", "../cycle-home",
                                 "example/cycle-home", "--home-project", "api", "../api", "example/api")
        home = self.configure("cycle-home", "--home-project", "project", "../cycle-project",
                              "example/cycle-project")
        self.grant_permissions(project, "--permission", "back", "Read", "--permission", "api", "Read")
        self.grant_permissions(home, "--permission", "project", "Read")
        before = self.snapshot()
        for selector in ("project/back", "project//api", "project/../api", "/project/api",
                         "project/API", "project/api/extra", "project/"):
            with self.subTest(selector=selector):
                self.cli("resolve_project.py", home, "--target", selector, success=False)
        self.assertEqual(self.snapshot(), before)

    def runtime_profile(self, version="0.200.0"):
        mock_bin = self.folder / "runtime-bin"
        mock_bin.mkdir(exist_ok=True)
        binary = mock_bin / "codex"
        binary.write_text(f"#!/bin/sh\nprintf '%s\\n' 'codex-cli {version}'\n")
        binary.chmod(0o755)
        self.runtime_environment = dict(os.environ)
        self.runtime_environment["PATH"] = str(mock_bin) + os.pathsep + self.runtime_environment.get("PATH", "")

    def runtime_command(self, home):
        script = ROOT / "skills/setup-home-repo-permissions/scripts/check_permissions.py"
        return [sys.executable, "-B", str(script), str(home)]

    def runtime_check(self, home, selector, action, *args):
        result = subprocess.run(self.runtime_command(home) + ["--target", selector, "--action", action, *args],
                                text=True, capture_output=True,
                                env=getattr(self, "runtime_environment", None))
        self.assertNotIn("Traceback", result.stderr)
        try:
            diagnostic = json.loads(result.stdout)
        except ValueError:
            self.fail(result.stdout + result.stderr)
        self.assertIn("operationBlocked", diagnostic)
        return diagnostic

    def runtime_setup(self, home, *args, apply=True):
        script = ROOT / "skills/setup-home-repo-permissions/scripts/setup_permissions.py"
        argv = [sys.executable, "-B", str(script), str(home)]
        preview = self.delegated_cli(argv, *args)
        if apply:
            self.delegated_cli(argv, *args, "--apply", "--plan-token", preview["planToken"])
        return preview

    def test_runtime_diagnostic_is_read_only_and_does_not_infer_effective_authority(self):
        self.runtime_profile()
        home = self.home()
        before = self.snapshot()
        allowed = self.runtime_check(home, "api", "read")
        self.assertTrue(allowed["decisionAllows"])
        self.assertEqual(allowed["configurationStatus"], "matched")
        self.assertEqual(allowed["effectiveStatus"], "unverified")
        self.assertFalse(allowed["operationBlocked"])
        self.assertEqual(allowed["sessionEvidence"]["authority"], "informational-only")
        self.assertEqual(allowed["sessionEvidence"]["hookTrust"], "unverified")
        denied = self.runtime_check(home, "api", "write")
        self.assertFalse(denied["decisionAllows"])
        self.assertTrue(denied["operationBlocked"])
        self.assertEqual(denied["effectiveStatus"], "denied-by-decision")
        self.assertEqual(self.snapshot(), before)
        self.runtime_environment["CODEX_SESSION_ID"] = "fixture-untrusted-marker"
        self.runtime_environment["CODEX_PERMISSION_PROFILE"] = "ai-workflow-home"
        self.runtime_environment["CODEX_SANDBOX"] = "workspace-write"
        self.assertEqual(self.runtime_check(home, "api", "read")["effectiveStatus"], "unverified")
        self.assertTrue(self.runtime_check(home, "api", "write")["operationBlocked"])
        self.assertEqual(self.snapshot(), before)

    def test_session_start_registration_preserves_custom_hook_and_never_trusts_itself(self):
        self.runtime_profile()
        home = self.home(approved=False)
        local_hooks = home / ".codex/hooks.json"
        local_hooks.parent.mkdir()
        custom = {"matcher": "startup", "hooks": [{"type": "command",
                                                   "command": "printf fixture-not-executed"}]}
        local_hooks.write_text(json.dumps({"hooks": {"SessionStart": [custom]}}))
        plan = self.runtime_setup(home, "--permission", "api", "Read")
        self.assertTrue(plan["runtime"]["hookTrustRequired"])
        hooks = json.loads(local_hooks.read_text())
        self.assertIn(custom, hooks["hooks"]["SessionStart"])
        self.assertIn("check_permissions.py", json.dumps(hooks))
        self.assertNotIn("trust_level", (home / ".codex/config.toml").read_text())
        self.assertEqual(subprocess.run(["git", "-C", str(home), "check-ignore", ".codex/hooks.json"],
                                        capture_output=True).returncode, 0)
        transcript = self.folder / "synthetic-transcript.txt"
        transcript.write_text("SYNTHETIC_PRIVATE_TRANSCRIPT_MUST_NOT_BE_READ")
        before = self.snapshot()
        payload = {"hook_event_name": "SessionStart", "session_id": "fixture-session",
                   "cwd": str(self.api), "source": "startup", "permission_mode": "bypassPermissions",
                   "transcript_path": str(transcript)}
        result = subprocess.run(self.runtime_command(home) + ["--session-start"],
                                input=json.dumps(payload), text=True, capture_output=True,
                                env=self.runtime_environment)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        advisory = json.loads(result.stdout)
        self.assertEqual(advisory["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertIn("unverified", json.dumps(advisory).lower())
        self.assertNotIn("SYNTHETIC_PRIVATE_TRANSCRIPT", result.stdout + result.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_route_drift_blocks_only_affected_repo_but_shared_config_drift_blocks_both(self):
        self.runtime_profile()
        web = self.configure("web")
        home = self.configure("runtime-home", "--home-project", "api", "../api", "example/api",
                              "--home-project", "web", "../web", "example/web")
        self.grant_permissions(home, "--permission", "api", "Develop", "--permission", "web", "Read")
        self.assertFalse(self.runtime_check(home, "api", "commit")["operationBlocked"])
        self.assertFalse(self.runtime_check(home, "web", "read")["operationBlocked"])
        config = home / ".codex/config.toml"
        original = config.read_text()
        config.write_text(original.replace(f'{json.dumps(str(self.api))} = "write"',
                                           f'{json.dumps(str(self.api))} = "read"'))
        self.assertTrue(self.runtime_check(home, "api", "commit")["operationBlocked"])
        self.assertFalse(self.runtime_check(home, "web", "read")["operationBlocked"])
        config.write_text(original.replace(f'{json.dumps(str(home))} = "read"',
                                           f'{json.dumps(str(home))} = "write"'))
        self.assertTrue(self.runtime_check(home, "web", "read")["operationBlocked"])
        config.write_text(original)
        subprocess.run(["git", "-C", str(self.api), "remote", "set-url", "origin",
                        "https://github.com/other/api.git"], check=True)
        before = self.snapshot()
        self.assertTrue(self.runtime_check(home, "api", "commit")["operationBlocked"])
        self.assertEqual(self.runtime_check(home, "api", "commit")["configurationStatus"], "drift")
        self.assertFalse(self.runtime_check(home, "web", "read")["operationBlocked"])
        self.assertEqual(self.runtime_check(home, "web", "read")["configurationStatus"], "matched")
        self.assertEqual(self.snapshot(), before)
        config = home / ".codex/config.toml"
        config.write_text(config.read_text().replace('enabled = false', 'enabled = true'))
        before = self.snapshot()
        web_result = self.runtime_check(home, "web", "read")
        self.assertTrue(web_result["operationBlocked"])
        self.assertEqual(web_result["configurationStatus"], "drift")
        self.assertEqual(self.snapshot(), before)

    def test_missing_runtime_manifest_or_hook_is_reported_not_auto_repaired(self):
        self.runtime_profile()
        home = self.home()
        hooks = home / ".codex/hooks.json"
        before_hooks = hooks.read_bytes()
        hooks.unlink()
        before = self.snapshot()
        result = self.runtime_check(home, "api", "read")
        self.assertIn("hook", json.dumps(result).lower())
        self.assertEqual(self.snapshot(), before)
        hooks.write_bytes(before_hooks)
        manifest = home / ".agents/setup/home-permissions-runtime.json"
        manifest.unlink()
        before = self.snapshot()
        result = self.runtime_check(home, "api", "read")
        self.assertTrue(result["operationBlocked"])
        self.assertEqual(result["configurationStatus"], "missing")
        self.assertEqual(self.snapshot(), before)

    def test_legacy_runtime_reports_unsupported_write_and_no_capability_elevation(self):
        self.runtime_profile("0.100.0")
        home = self.home(approved=False)
        self.grant_permissions(home, "--permission", "api", "Full")
        result = self.runtime_check(home, "api", "write")
        self.assertTrue(result["decisionAllows"])
        self.assertTrue(result["operationBlocked"])
        self.assertEqual(result["configurationStatus"], "unsupported")
        self.assertNotEqual(result["effectiveStatus"], "verified")

    def test_nested_runtime_grant_requires_separate_approval_and_owner_policy_remains_source(self):
        self.runtime_profile()
        home, project = self.nested_home()
        policy = home / ".agents/permissions.toml"
        root_policy = policy.read_bytes()
        child_before = {path: contents for path, contents in self.snapshot().items()
                        if project in path.parents or self.api in path.parents}
        initial = self.runtime_check(home, "project/api", "commit")
        self.assertTrue(initial["operationBlocked"])
        self.assertTrue(initial["decisionAllows"])
        before = self.snapshot()
        preview = self.runtime_setup(home, "--include-route", "project/api", apply=False)
        self.assertIn("project/api", json.dumps(preview["runtime"]["includedRoutes"]))
        self.assertTrue(preview["requiresConfirmation"])
        self.assertEqual(self.snapshot(), before)
        script = ROOT / "skills/setup-home-repo-permissions/scripts/setup_permissions.py"
        argv = [sys.executable, "-B", str(script), str(home)]
        self.delegated_cli(argv, "--include-route", "project/api", "--apply", success=False)
        current = self.delegated_cli(argv)
        self.delegated_cli(argv, "--include-route", "project/api", "--apply",
                           "--plan-token", current["planToken"], success=False)
        self.assertEqual(self.snapshot(), before)
        self.delegated_cli(argv, "--include-route", "project/api", "--apply",
                           "--plan-token", preview["planToken"])
        self.assertEqual(policy.read_bytes(), root_policy)
        self.assertEqual({path: contents for path, contents in self.snapshot().items()
                          if project in path.parents or self.api in path.parents}, child_before)
        config = (home / ".codex/config.toml").read_text()
        self.assertIn(f'{json.dumps(str(self.api))} = "write"', config)
        manifest_path = home / ".agents/setup/home-permissions-runtime.json"
        manifest = json.loads(manifest_path.read_text())
        self.assertFalse(manifest["approvalAuthority"])
        self.assertIn("project/api", json.dumps(manifest["includedRoutes"]))
        self.assertEqual(subprocess.run(["git", "-C", str(home), "check-ignore",
                                        ".agents/setup/home-permissions-runtime.json"],
                                        capture_output=True).returncode, 0)
        allowed = self.runtime_check(home, "project/api", "commit")
        self.assertTrue(allowed["decisionAllows"])
        self.assertFalse(allowed["operationBlocked"])
        self.assertEqual(allowed["effectiveStatus"], "unverified")
        self.runtime_setup(home, "--remove-route", "project/api")
        self.assertEqual(policy.read_bytes(), root_policy)
        self.assertTrue(self.runtime_check(home, "project/api", "commit")["operationBlocked"])

    def test_nested_runtime_owner_drift_blocks_only_selected_route_and_skips_other_children(self):
        self.runtime_profile()
        unused = self.configure("unused")
        web = self.configure("web")
        project = self.configure("runtime-project", "--home-project", "api", "../api", "example/api",
                                 "--home-project", "unused", "../unused", "example/unused")
        self.grant_permissions(project, "--permission", "api", "Full", "--permission", "unused", "Read")
        home = self.configure("nested-runtime", "--home-project", "project", "../runtime-project",
                              "example/runtime-project", "--home-project", "web", "../web", "example/web")
        self.grant_permissions(home, "--permission", "project", "Read", "--permission", "web", "Read")
        self.runtime_setup(home, "--include-route", "project/api")
        (unused / "AGENTS.md").unlink()
        (unused / "AGENTS.md").mkdir()
        before = self.snapshot()
        self.assertFalse(self.runtime_check(home, "project/api", "commit")["operationBlocked"])
        self.assertEqual(self.snapshot(), before)
        config = home / ".codex/config.toml"
        original = config.read_text()
        config.write_text(original.replace(f'{json.dumps(str(project))} = "read"',
                                           f'{json.dumps(str(project))} = "write"'))
        self.assertTrue(self.runtime_check(home, "project/api", "commit")["operationBlocked"])
        self.assertFalse(self.runtime_check(home, "web", "read")["operationBlocked"])
        # A missing workspace root can remove sensitive-path globs for that scope.
        for scope in (project, home):
            rule = f'{json.dumps(str(scope))} = true\n'
            self.assertIn(rule, original)
            config.write_text(original.replace(rule, ""))
            self.assertTrue(self.runtime_check(home, "project/api", "commit")["operationBlocked"])
            web_check = self.runtime_check(home, "web", "read")
            self.assertEqual(web_check["operationBlocked"], scope == home)
        table = "[permissions.ai-workflow-home.filesystem]"
        self.assertIn(table, original)
        config.write_text(original.replace(table, '[permissions.ai-workflow-home]\nextends = ":workspace"\n' + table))
        for selector in ("project/api", "web"):
            self.assertTrue(self.runtime_check(home, selector, "read")["operationBlocked"])
        config.write_text(original)
        # Change the owner decision without changing the root's local runtime profile.
        owner_policy = project / ".agents/permissions.toml"
        contents = owner_policy.read_text()
        self.assertIn('level = "Full"', contents)
        owner_policy.write_text(contents.replace('level = "Full"', 'level = "Read"', 1))
        before = self.snapshot()
        affected = self.runtime_check(home, "project/api", "commit")
        self.assertTrue(affected["operationBlocked"])
        self.assertEqual(affected["configurationStatus"], "drift")
        unaffected = self.runtime_check(home, "web", "read")
        self.assertFalse(unaffected["operationBlocked"])
        self.assertEqual(unaffected["configurationStatus"], "matched")
        self.assertEqual(self.snapshot(), before)

    def test_tool_runtime_current_path_and_profile_drift_blocks_selected_tool(self):
        self.runtime_profile()
        home = self.home()
        runtime = self.folder / "external-tool-runtime"
        runtime.mkdir()
        (runtime / "tool").write_text("fixture")
        self.runtime_setup(home, "--tool", "helper", "Allow", "--tool-runtime-read", "helper", str(runtime))
        allowed = self.runtime_check(home, "api", "read", "--tool", "helper")
        self.assertFalse(allowed["operationBlocked"])
        self.assertEqual(allowed["effectiveStatus"], "unverified")
        config = home / ".codex/config.toml"
        original = config.read_text()
        expected = f'{json.dumps(str(runtime))} = "read"'
        self.assertIn(expected, original)
        config.write_text(original.replace(expected, f'{json.dumps(str(runtime))} = "write"'))
        before = self.snapshot()
        result = self.runtime_check(home, "api", "read", "--tool", "helper")
        self.assertTrue(result["operationBlocked"])
        self.assertEqual(result["configurationStatus"], "drift")
        self.assertEqual(self.snapshot(), before)
        config.write_text(original)
        replacement = self.folder / "replacement-runtime"
        runtime.rename(replacement)
        runtime.symlink_to(replacement, target_is_directory=True)
        before = self.snapshot()
        result = self.runtime_check(home, "api", "read", "--tool", "helper")
        self.assertTrue(result["operationBlocked"])
        self.assertEqual(result["configurationStatus"], "drift")
        self.assertEqual(self.snapshot(), before)

    def test_nested_tool_runtime_grant_is_removed_when_owner_revokes_tool(self):
        self.runtime_profile()
        home, project = self.nested_home()
        runtime = self.folder / "shared-tool-runtime"
        runtime.mkdir()
        self.runtime_setup(home, "--tool", "helper", "Allow")
        self.runtime_setup(project, "--tool", "helper", "Allow")
        self.runtime_setup(home, "--include-route", "project/api")
        self.runtime_setup(home, "--tool-runtime-read", "helper", str(runtime))
        self.assertFalse(self.runtime_check(home, "project/api", "read", "--tool", "helper")["operationBlocked"])
        root_policy = (home / ".agents/permissions.toml").read_bytes()
        config = home / ".codex/config.toml"
        self.assertIn(f'{json.dumps(str(runtime))} = "read"', config.read_text())
        self.runtime_setup(project, "--tool", "helper", "Deny")
        result = self.runtime_check(home, "project/api", "read", "--tool", "helper")
        self.assertTrue(result["operationBlocked"])
        before = self.snapshot()
        preview = self.runtime_setup(home, apply=False)
        self.assertEqual(preview["runtime"]["toolRuntimeReads"], [])
        self.assertIn(str(runtime), json.dumps(preview["runtime"]["toolRuntimeChanges"]))
        self.assertTrue(preview["requiresConfirmation"])
        self.assertEqual(self.snapshot(), before)
        self.runtime_setup(home)
        self.assertEqual((home / ".agents/permissions.toml").read_bytes(), root_policy)
        self.assertNotIn(f'{json.dumps(str(runtime))} = "read"', config.read_text())
        script = ROOT / "skills/setup-home-repo-permissions/scripts/setup_permissions.py"
        self.delegated_cli([sys.executable, "-B", str(script), str(home)],
                           "--tool-runtime-read", "helper", str(runtime), success=False)

    def test_nested_tool_runtime_forgery_cannot_read_unselected_denied_sibling(self):
        self.runtime_profile()
        denied = self.folder / "denied-runtime-sibling"
        denied.mkdir()
        forbidden = denied / "ordinary.txt"
        forbidden.write_text("SYNTHETIC_DENIED_RUNTIME_SENTINEL")
        project = self.configure("project", "--home-project", "api", "../api", "example/api",
                                 "--home-project", "denied", "../denied-runtime-sibling", "example/denied")
        self.grant_permissions(project, "--permission", "api", "Full", "--tool", "helper", "Allow")
        home = self.configure("nested-runtime-home", "--home-project", "project", "../project", "example/project")
        self.grant_permissions(home, "--permission", "project", "Read", "--tool", "helper", "Allow")
        self.runtime_setup(home, "--include-route", "project/api")
        self.assertFalse(self.runtime_check(home, "project/api", "read", "--tool", "helper")["operationBlocked"])
        manifest_path = home / ".agents/setup/home-permissions-runtime.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["toolRuntimeReads"].append({"tool": "helper", "path": str(forbidden), "kind": "file"})
        manifest.pop("checksum")
        canonical = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
        manifest["checksum"] = "sha256:" + hashlib.sha256(canonical).hexdigest()
        manifest_path.write_text(json.dumps(manifest))
        config = home / ".codex/config.toml"
        section = "[permissions.ai-workflow-home.filesystem]"
        original = config.read_text()
        config.write_text(original.replace(section, section + f'\n{json.dumps(str(forbidden))} = "read"'))
        before = self.snapshot()
        result = self.runtime_check(home, "project/api", "read", "--tool", "helper")
        self.assertTrue(result["operationBlocked"])
        self.assertNotIn("SYNTHETIC_DENIED_RUNTIME_SENTINEL", json.dumps(result))
        self.assertEqual(self.snapshot(), before)

    def test_nested_target_checkpoint_grant_requires_enrolled_route_and_preserves_owner(self):
        self.runtime_profile()
        home, project = self.nested_home()
        runs = self.api / ".agents/runs"
        ignore = self.api / ".gitignore"
        ignore.write_text(ignore.read_text() + "\n/.agents/runs/\n")
        script = ROOT / "skills/setup-home-repo-permissions/scripts/setup_permissions.py"
        argv = [sys.executable, "-B", str(script), str(home)]
        self.delegated_cli(argv, "--allow-target-checkpoint", "project/api", success=False)
        self.runtime_setup(home, "--include-route", "project/api")
        before = self.snapshot()
        preview = self.runtime_setup(home, "--allow-target-checkpoint", "project/api", apply=False)
        self.assertTrue(preview["requiresConfirmation"])
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(preview["runtime"]["targetCheckpoints"][0]["selector"], "project/api")
        self.runtime_setup(home, "--allow-target-checkpoint", "project/api")
        self.assertFalse(runs.exists())
        self.assertEqual({path: content for path, content in self.snapshot().items()
                          if project in path.parents or self.api in path.parents},
                         {path: content for path, content in before.items()
                          if project in path.parents or self.api in path.parents})
        config = home / ".codex/config.toml"
        self.assertIn(f'{json.dumps(str(runs))} = "write"', config.read_text())
        self.assertNotIn(f'{json.dumps(str(runs))} = "write"',
                         (project / ".codex/config.toml").read_text())
        self.runtime_setup(home, "--remove-target-checkpoint", "project/api")
        self.assertNotIn(f'{json.dumps(str(runs))} = "write"', config.read_text())
        self.assertFalse(runs.exists())

    def test_nested_shared_network_and_tool_decisions_never_widen_owner_restrictions(self):
        self.runtime_profile()
        home, project = self.nested_home()
        self.runtime_setup(home, "--network-domain", "root.example.test",
                           "--network-domain", "common.example.test", "--tool", "git", "Allow",
                           "--tool", "helper", "Allow")
        self.runtime_setup(project, "--network-domain", "child.example.test",
                           "--network-domain", "common.example.test", "--tool", "git", "Deny",
                           "--tool", "helper", "Allow")
        self.runtime_setup(home, "--include-route", "project/api")
        before = self.snapshot()
        for domain in ("root.example.test", "child.example.test"):
            self.assertTrue(self.runtime_check(home, "project/api", "read",
                                               "--network-domain", domain)["operationBlocked"])
        self.assertTrue(self.runtime_check(home, "project/api", "read", "--tool", "git")["operationBlocked"])
        shared = self.runtime_check(home, "project/api", "read", "--network-domain", "common.example.test")
        self.assertFalse(shared["operationBlocked"])
        self.assertEqual(shared["effectiveStatus"], "unverified")
        self.assertEqual(self.runtime_check(home, "project/api", "read",
                                            "--tool", "helper")["effectiveStatus"], "unverified")
        config = (home / ".codex/config.toml").read_text()
        self.assertNotIn('"root.example.test" = "allow"', config)
        self.assertNotIn('"child.example.test" = "allow"', config)
        self.assertIn('"common.example.test" = "allow"', config)
        self.assertEqual(self.snapshot(), before)
        self.runtime_environment["CODEX_SANDBOX_NETWORK_DISABLED"] = "1"
        marked = self.runtime_check(home, "project/api", "read", "--network-domain", "common.example.test")
        self.assertTrue(marked["sessionEvidence"]["networkDisabledMarker"])
        self.assertEqual(marked["effectiveStatus"], "unverified")
        self.assertIn("network disabled", " ".join(marked["reasons"]).lower())
        manifest_path = home / ".agents/setup/home-permissions-runtime.json"
        manifest = json.loads(manifest_path.read_text())
        manifest.pop("checksum")
        manifest["tools"].append("git")
        raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
        manifest["checksum"] = "sha256:" + hashlib.sha256(raw).hexdigest()
        manifest_path.write_text(json.dumps(manifest))
        before = self.snapshot()
        self.assertTrue(self.runtime_check(home, "project/api", "read", "--tool", "git")["operationBlocked"])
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
        home = self.home()
        subprocess.run(["git", "-C", self.api, "remote", "set-url", "origin",
                        "https://github.com/example/ui.git"], check=True)
        for path in (self.api / "AGENTS.md", self.api / "docs/agents/issue-tracker.md"):
            path.write_text(path.read_text().replace("example/api", "example/ui"))
        self.cli("validate_setup.py", self.api, "--require-github", "--require-contract")
        before = self.snapshot()
        self.cli("resolve_project.py", home, "--target", "api", success=False)
        self.assertEqual(self.snapshot(), before)

    def test_refuse_missing_target_contract(self):
        home = self.home()
        (self.api / ".agents/project-contract.md").unlink()
        self.cli("resolve_project.py", home, "--target", "api", success=False)


if __name__ == "__main__":
    unittest.main()
