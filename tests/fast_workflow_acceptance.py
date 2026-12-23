"""Exercise the shipped fast-workflow mapping through its public validator."""

import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import project_resolution


ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "scripts/validate_fast_workflow.py"
GUARD = ROOT / "skills/fast-workflow/scripts/permission_guard.py"


class FastWorkflowAcceptance(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.skills = shutil.copytree(ROOT / "skills", self.root / "skills")

    def validate(self, root, *, accepted):
        result = subprocess.run(
            [sys.executable, str(VALIDATOR), str(root)], capture_output=True, text=True
        )
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode, 0 if accepted else 1, result.stderr)

    def test_execution_plan_boundaries(self):
        mapping = self.skills / "fast-workflow/references/state-machine.json"
        original = mapping.read_text()
        self.validate(self.root, accepted=True)
        for section, field, value in (
            ("stageSkills", "grill", ["grilling"]),
            ("stageSkills", "implementation", ["tdd"]),
            ("stageSkills", "review", []),
            ("constraints", "writableRepositories", 2),
            ("constraints", "beforeApproval", "workspace"),
            ("constraints", "approval", "implicit"),
            ("constraints", "parallelWorkers", ["implementation"]),
            ("constraints", "commitRequires", ["approved-plan", "verified-diff"]),
            ("constraints", "commitLimit", 2),
            ("effects", "commit", "worker"),
            ("effects", "issues", True),
            ("effects", "push", True),
            ("effects", "pullRequest", True),
            ("retryPolicy", "maximumAutomaticRetries", 4),
            ("retryPolicy", "noProgress", "retry"),
            ("retryPolicy", "counter", "reset-on-resume"),
            ("retryPolicy", "resume", "trust-checkpoint"),
            ("retryPolicy", "helper", "different.py"),
        ):
            with self.subTest(field=field):
                model = json.loads(original)
                model[section][field] = value
                mapping.write_text(json.dumps(model))
                self.validate(self.root, accepted=False)

        model = json.loads(original)
        model["states"].remove("execution-plan-gate")
        mapping.write_text(json.dumps(model))
        self.validate(self.root, accepted=False)

    def test_policy_mapping_cannot_substitute_shared_discovery_or_version_binding(self):
        mapping = self.skills / "fast-workflow/references/state-machine.json"
        original = json.loads(mapping.read_text())
        self.assertEqual(original["projectResolver"], "scripts/resolve_fast.py")
        self.assertEqual(original["projectPolicy"]["helper"],
                         "../setup-matt-pocock-skills/scripts/discover_project_policy.py")
        self.assertEqual(original["projectPolicy"]["selectionField"], "projectPolicies")
        self.assertEqual(original["projectPolicy"]["authorization"], "evidence-only")
        self.assertEqual(original["runVersionPolicy"]["selection"], "complete-retained-package")
        self.assertEqual(original["runVersionPolicy"]["authorization"], "evidence-only")
        self.validate(self.root, accepted=True)
        for section, field, substitution in (
            ("projectPolicy", "helper", "different.py"),
            ("projectPolicy", "selectionField", "invented"),
            ("projectPolicy", "authorization", "automatic"),
            ("runVersionPolicy", "selection", "current-version"),
        ):
            with self.subTest(field=field):
                model = copy.deepcopy(original)
                model[section][field] = substitution
                mapping.write_text(json.dumps(model))
                self.validate(self.root, accepted=False)

    def test_permission_guard_model_rejects_scope_action_and_authority_substitution(self):
        mapping = self.skills / "fast-workflow/references/state-machine.json"
        original = json.loads(mapping.read_text())
        policy = original["homePermissionPolicy"]
        self.assertEqual(policy["primaryScope"], "one-explicit-verified-target")
        self.assertEqual(policy["contextScope"], "explicit-read-only-targets")
        self.assertEqual(policy["authorization"], "existing-execution-plan")
        self.assertEqual(policy["operations"]["read-context"], "read-repository")
        self.assertEqual(policy["operations"]["check-execution-plan"], "commit-ticket")
        self.assertEqual(policy["operations"]["commit-local"], "commit-ticket")
        self.assertEqual(original["constraints"]["commitRequires"],
                         ["approved-plan", "verified-diff", "standards-pass", "spec-pass"])
        self.assertEqual(original["effects"], {"commit": "controller", "issues": False,
                                              "push": False, "pullRequest": False})
        self.validate(self.root, accepted=True)
        for mutation in (
            lambda model: model.pop("homePermissionPolicy"),
            lambda model: model["homePermissionPolicy"].update(helper="different.py"),
            lambda model: model["homePermissionPolicy"].update(sharedGuard="different.py"),
            lambda model: model["homePermissionPolicy"].update(configurationCheck="different.py"),
            lambda model: model["homePermissionPolicy"].update(primaryScope="multiple-targets"),
            lambda model: model["homePermissionPolicy"].update(contextScope="full-access-context"),
            lambda model: model["homePermissionPolicy"].update(authorization="permission-level-is-approval"),
            lambda model: model["homePermissionPolicy"]["operations"].update({"read-context": "write-repository"}),
            lambda model: model["homePermissionPolicy"]["operations"].update({"check-execution-plan": "write-repository"}),
            lambda model: model["homePermissionPolicy"]["operations"].pop("commit-local"),
            lambda model: model["homePermissionPolicy"]["operations"].update({"push": "push-feature-branch"}),
        ):
            draft = copy.deepcopy(original)
            mutation(draft)
            mapping.write_text(json.dumps(draft))
            self.validate(self.root, accepted=False)

    def test_staged_install_requires_shared_and_transitive_dependencies(self):
        self.validate(self.skills, accepted=True)
        for dependency in (
            "ai-workflow/references/harness.md",
            "ai-workflow/references/preflight.md",
            "ai-workflow/references/checkpoints.md",
            "ai-workflow/scripts/retry_state.py",
            "ai-workflow/scripts/verification_evidence.py",
            "fast-workflow/scripts/permission_guard.py",
            "ai-workflow/scripts/permission_guard.py",
            "setup-home-repo-permissions/scripts/check_permissions.py",
            "setup-matt-pocock-skills/scripts/resolve_project.py",
            "domain-modeling/SKILL.md",
            "grilling/SKILL.md",
        ):
            with self.subTest(dependency=dependency):
                path = self.skills / dependency
                missing = path.rename(self.root / "missing")
                try:
                    self.validate(self.skills, accepted=False)
                finally:
                    missing.rename(path)


class FastPermissionAcceptance(unittest.TestCase):
    def setUp(self):
        self.fixture = project_resolution.ProjectResolution()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.runtime_profile()
        self.api = self.fixture.api
        self.folder = self.fixture.folder
        self.environment = self.fixture.runtime_environment

    def resolve(self, root, selector=None):
        options = ("--target", selector) if selector is not None else ()
        return json.loads(self.fixture.cli("resolve_project.py", root, *options))

    def resolve_fast(self, root, selector=None, *, accepted=True):
        options = ("--target", selector) if selector is not None else ()
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "skills/fast-workflow/scripts/resolve_fast.py"),
             str(root), *options], capture_output=True, text=True, env=self.environment,
        )
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode == 0, accepted, result.stdout + result.stderr)
        return json.loads(result.stdout) if accepted else result.stderr + result.stdout

    def native_project(self, name, *options):
        root = self.folder / name
        subprocess.run(["git", "init", "-q", root], check=True)
        subprocess.run(["git", "-C", root, "remote", "add", "origin",
                        f"git@github.com:example/{name}.git"], check=True)
        (root / "Makefile").write_text("verify:\n\t@true\nunit:\n\t@true\n")
        draft = self.folder / f"{name}-reviewed.md"
        draft.write_text(
            "# Engineering agreement\n\n"
            "Before handing off, execute make verify.\n"
            "For focused tests run `make unit`.\n"
            "Never modify generated schema files.\n"
        )
        args = ("configure_repository.py", root, "--github-repository", f"example/{name}",
                "--agents-file", draft, *options)
        preview = self.fixture.cli(*args)
        token = next(line.split(": ", 1)[1] for line in preview.splitlines()
                     if line.startswith("Setup plan token: "))
        self.fixture.cli(*args, "--apply", "--confirmed", "--plan-token", token)
        self.assertFalse((root / ".agents/project-contract.md").exists())
        return root

    def assert_native_policy(self, root, selection, repo):
        policy = selection["projectPolicies"][repo]
        discovered = json.loads(self.fixture.cli("discover_project_policy.py", root))
        self.assertEqual(policy, {"root": str(root), **discovered})
        self.assertEqual(policy["completeVerification"], "make verify")
        self.assertIn("make unit", policy["focusedVerification"])
        self.assertIn("Never modify generated schema files.", policy["restrictions"])
        self.assertFalse(policy["legacyContract"])

    def test_fast_native_standalone_uses_same_discovered_policy(self):
        root = self.native_project("native")
        before = self.fixture.snapshot()
        selection = self.resolve_fast(root)
        self.assertEqual(before, self.fixture.snapshot())
        self.assertEqual(selection["mode"], "standalone")
        self.assertEqual(selection["root"], str(root))
        self.assertEqual(set(selection["projectPolicies"]), {"example/native"})
        self.assert_native_policy(root, selection, "example/native")
        result = self.guard(root, selection, "check-execution-plan")
        self.assertFalse(result["operationBlocked"])
        self.assertEqual(result["requiresGate"], "execution-plan")
        self.assertEqual(result["projectPolicies"], selection["projectPolicies"])
        self.assertFalse((root / ".agents/project-contract.md").exists())

    def test_fast_native_policy_evidence_cannot_be_removed_or_reused_after_changes(self):
        root = self.native_project("native")
        selection = self.resolve_fast(root)
        stripped = copy.deepcopy(selection)
        stripped.pop("projectPolicies")
        self.assertTrue(self.blocked(root, stripped, "check-execution-plan"))
        forged = copy.deepcopy(selection)
        forged["projectPolicies"]["example/native"]["completeVerification"] = "make unit"
        self.assertTrue(self.blocked(root, forged, "check-execution-plan"))
        instructions = root / "AGENTS.md"
        instructions.write_text(instructions.read_text() + "Never edit generated docs.\n")
        self.assertTrue(self.blocked(root, selection, "commit-local"))
        current = self.resolve_fast(root)
        self.assertIn("Never edit generated docs.",
                      current["projectPolicies"]["example/native"]["restrictions"])
        self.assertFalse(self.guard(root, current, "check-execution-plan")["operationBlocked"])
        instructions.write_text(instructions.read_text() + "Run `make unit` for complete verification.\n")
        self.assertTrue(self.blocked(root, current, "check-execution-plan"))
        self.assertIn("conflicting", self.resolve_fast(root, accepted=False))

    def test_fast_native_home_keeps_unselected_routes_and_context_read_only(self):
        leaf = self.native_project("native")
        home = self.native_project("home", "--home-project", "native", "../native", "example/native",
                                   "--home-project", "api", "../api", "example/api",
                                   "--home-project", "denied", "../missing", "example/missing")
        self.fixture.grant_permissions(home, "--permission", "native", "Develop",
                                      "--permission", "api", "Full")
        before = self.fixture.snapshot()
        selected = self.resolve_fast(home, "native")
        self.assertEqual(self.fixture.snapshot(), before)
        self.assertEqual(set(selected["projectPolicies"]), {"example/home", "example/native"})
        self.assert_native_policy(home, selected, "example/home")
        self.assert_native_policy(leaf, selected, "example/native")
        self.assertFalse(self.guard(home, selected, "check-execution-plan",
                                    "--target", "native")["operationBlocked"])
        context = self.guard(home, selected, "read-context", "--target", "native",
                             "--context-selector", "api")
        self.assertFalse(context["operationBlocked"])
        self.assertTrue(context["contextOnly"])
        self.assertIsNone(context["requiresGate"])
        self.assertEqual(context["primaryRepository"], "example/native")
        self.assertEqual(context["projectPolicies"], selected["projectPolicies"])
        self.assertTrue(context["contextProjectPolicies"]["example/api"]["legacyContract"])
        for op in ("test-repository", "commit-local", "write-repository"):
            self.assertTrue(self.blocked(home, selected, op, "--target", "native",
                                         "--context-selector", "api"))
        for op in ("create-parent-specification-issue", "push-feature-branch", "create-pull-request"):
            self.assertTrue(self.blocked(home, selected, op, "--target", "native"))
        self.assertFalse((self.folder / "missing").exists())
        self.assertFalse((leaf / ".agents/project-contract.md").exists())

    def test_fast_native_nested_home_policy_is_bound_to_verified_route(self):
        leaf = self.native_project("native")
        project = self.native_project("project", "--home-project", "native",
                                      "../native", "example/native")
        self.fixture.grant_permissions(project, "--permission", "native", "Full")
        home = self.native_project("root-home", "--home-project", "project",
                                   "../project", "example/project")
        self.fixture.grant_permissions(home, "--permission", "project", "Read")
        selected = self.resolve_fast(home, "project/native")
        direct = self.resolve_fast(project, "native")
        self.assertEqual(set(selected["projectPolicies"]),
                         {"example/root-home", "example/project", "example/native"})
        for root, repo in ((home, "example/root-home"), (project, "example/project"),
                           (leaf, "example/native")):
            self.assert_native_policy(root, selected, repo)
        self.assertEqual(direct["projectPolicies"]["example/native"],
                         selected["projectPolicies"]["example/native"])
        self.assertTrue(self.blocked(home, selected, "commit-local", "--target", "project/native"))
        self.fixture.runtime_setup(home, "--include-route", "project/native")
        current = self.resolve_fast(home, "project/native")
        for launch, selection, selector in ((home, current, "project/native"),
                                             (project, direct, "native")):
            checked = self.guard(launch, selection, "check-execution-plan", "--target", selector)
            self.assertFalse(checked["operationBlocked"])
            self.assertEqual(checked["requiresGate"], "execution-plan")
        agents = project / "AGENTS.md"
        agents.write_text(agents.read_text() + "Never edit system policies.\n")
        self.assertTrue(self.blocked(home, current, "commit-local", "--target", "project/native"))
        self.assertTrue(self.blocked(project, direct, "commit-local", "--target", "native"))

    def test_fast_native_linked_workspace_checks_policy_before_local_commit(self):
        root = self.native_project("native")
        selected = self.resolve_fast(root)
        subprocess.run(["git", "-C", root, "add", "AGENTS.md", "Makefile", "docs", ".gitignore"],
                       check=True)
        subprocess.run(["git", "-C", root, "-c", "user.name=Fixture",
                        "-c", "user.email=fixture@example.test", "commit", "-qm", "fixture"],
                       check=True)
        linked = self.folder / "fast-native-worktree"
        subprocess.run(["git", "-C", root, "worktree", "add", "-qb", "fast-native", linked],
                       check=True)
        selected = self.resolve_fast(root)
        checked = self.guard(root, selected, "commit-local", "--workspace-root", str(linked))
        self.assertFalse(checked["operationBlocked"])
        self.assertEqual(checked["requiresGate"], "execution-plan")
        agents = linked / "AGENTS.md"
        agents.write_text(agents.read_text() + "Never edit documentation.\n")
        self.assertTrue(self.blocked(root, selected, "commit-local", "--workspace-root", str(linked)))

    def guard(self, launch, selection, operation, *options, result_required=True):
        path = self.folder / "fast-target-selection.json"
        path.write_text(json.dumps(selection))
        def snapshot():
            return {file: file.read_bytes() for file in self.folder.rglob("*") if file.is_file()}

        before = snapshot()
        result = subprocess.run([sys.executable, "-B", str(GUARD), str(launch), str(path),
                                 "--operation", operation, *options],
                                text=True, capture_output=True, env=self.environment)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(snapshot(), before)
        if result_required or result.stdout.strip():
            try:
                parsed = json.loads(result.stdout)
            except ValueError:
                self.fail(result.stdout + result.stderr)
            self.assertFalse(parsed["approvalAuthority"])
            return parsed
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return {"operationBlocked": True}

    def blocked(self, launch, selection, operation, *options):
        return self.guard(launch, selection, operation, *options, result_required=False)["operationBlocked"]

    def test_direct_home_levels_and_local_commit_preserve_execution_plan_gate(self):
        home = self.fixture.home(approved=False)
        retained = None
        for level, can_commit in (
            ("Read", False), ("Write", False), ("Develop", True), ("Full", True),
        ):
            with self.subTest(level=level):
                self.fixture.grant_permissions(home, "--permission", "api", level)
                selection = self.resolve(home, "api")
                retained = selection
                read = self.guard(home, selection, "read-repository", "--target", "api")
                self.assertFalse(read["operationBlocked"])
                self.assertEqual(read["effectiveStatus"], "unverified")
                self.assertEqual(read["registeredRoot"], str(self.api))
                self.assertIsNone(read["requiresGate"])
                plan = self.guard(home, selection, "check-execution-plan", "--target", "api")
                self.assertEqual(plan["decisionAllows"], can_commit)
                self.assertEqual(plan["operationBlocked"], not can_commit)
                self.assertEqual(plan["requiresGate"], "execution-plan")
                for operation in ("write-repository", "test-repository", "create-or-switch-branch",
                                  "create-or-switch-worktree", "stage-local-commit", "commit-local",
                                  "write-project-knowledge", "configure-checkpoint-ignore"):
                    result = self.guard(home, selection, operation, "--target", "api")
                    self.assertEqual(result["operationBlocked"], not can_commit, operation)
                    self.assertEqual(result["requiresGate"], "execution-plan", operation)
                    if can_commit:
                        self.assertTrue(result["decisionAllows"], operation)
                        self.assertEqual(result["effectiveStatus"], "unverified")
        self.fixture.grant_permissions(home, "--permission", "api", "Deny")
        self.fixture.cli("resolve_project.py", home, "--target", "api", success=False)
        self.assertTrue(self.blocked(home, retained, "read-repository", "--target", "api"))
        self.assertTrue(self.blocked(home, retained, "commit-local", "--target", "api"))

    def test_fast_context_is_read_only_even_if_context_repository_has_full(self):
        web = self.fixture.configure("web")
        home = self.fixture.configure("fast-home", "--home-project", "api", "../api", "example/api",
                                      "--home-project", "web", "../web", "example/web",
                                      "--home-project", "denied", "../missing", "example/missing")
        self.fixture.grant_permissions(home, "--permission", "api", "Develop", "--permission", "web", "Full")
        selection = self.resolve(home, "api")
        primary = self.guard(home, selection, "commit-local", "--target", "api")
        self.assertFalse(primary["operationBlocked"])
        context = self.guard(home, selection, "read-context", "--target", "api", "--context-selector", "web")
        self.assertFalse(context["operationBlocked"])
        self.assertEqual(context["registeredRoot"], str(web))
        self.assertIsNone(context["requiresGate"])
        self.assertTrue(context["contextOnly"])
        self.assertEqual(context["primaryRepository"], "example/api")
        self.assertEqual(context["primaryRoot"], str(self.api))
        self.assertEqual(context["primarySelector"], "api")
        for operation in ("write-repository", "test-repository", "create-or-switch-branch",
                          "create-or-switch-worktree", "stage-local-commit", "commit-local",
                          "configure-checkpoint-ignore", "write-project-knowledge"):
            self.assertTrue(self.blocked(home, selection, operation, "--target", "api", "--context-selector", "web"))
        for selector in ("denied", "unknown", "../web"):
            self.assertTrue(self.blocked(home, selection, "read-context", "--target", "api", "--context-selector", selector))
        self.assertFalse((self.folder / "missing").exists())
        self.assertTrue(self.blocked(home, selection, "read-context", "--target", "api"))
        self.assertTrue(self.blocked(home, selection, "read-context", "--target", "api", "--context-selector", "web",
                                     "--workspace-root", str(web)))
        self.assertTrue(self.blocked(home, selection, "commit-local", "--target", "web"))
        self.assertTrue(self.blocked(home, selection, "commit-local", "--target", "api", "--workspace-root", str(web)))
        self.assertTrue(self.blocked(home, selection, "write-repository", "--target", "api", "--target", "web"))
        self.assertTrue(self.blocked(home, selection, "write-repository", "--target", "web", "--target", "api"))
        self.assertTrue(self.blocked(home, selection, "read-context", "--target", "api",
                                     "--context-selector", "denied", "--context-selector", "web"))
        for operation in ("push-feature-branch", "create-pull-request", "create-parent-specification-issue",
                          "read-tracker", "link-tracker-relationships"):
            self.assertTrue(self.blocked(home, selection, operation, "--target", "api"))
        still_primary = self.guard(home, selection, "commit-local", "--target", "api")
        self.assertEqual(still_primary["registeredRoot"], str(self.api))
        self.assertFalse(still_primary["operationBlocked"])

    def test_nested_fast_uses_leaf_owner_and_requires_separately_enrolled_runtime_route(self):
        home, project = self.fixture.nested_home()
        through_root = self.resolve(home, "project/api")
        direct = self.resolve(project, "api")
        self.assertEqual(through_root["permissionLevel"], direct["permissionLevel"])
        self.assertTrue(self.blocked(home, through_root, "commit-local", "--target", "project/api"))
        self.fixture.runtime_setup(home, "--include-route", "project/api")
        for launch, selected, target in ((home, through_root, "project/api"), (project, direct, "api")):
            result = self.guard(launch, selected, "commit-local", "--target", target)
            self.assertFalse(result["operationBlocked"])
            self.assertEqual(result["registeredRoot"], str(self.api))
            self.assertEqual(result["effectiveStatus"], "unverified")
            self.assertEqual(result["requiresGate"], "execution-plan")
        self.fixture.grant_permissions(project, "--permission", "api", "Read")
        self.assertTrue(self.blocked(home, through_root, "commit-local", "--target", "project/api"))
        self.assertTrue(self.blocked(project, direct, "commit-local", "--target", "api"))

    def test_fast_resumed_selection_drift_and_forged_identity_fail_closed(self):
        home = self.fixture.home(approved=False)
        self.fixture.grant_permissions(home, "--permission", "api", "Develop")
        selected = self.resolve(home, "api")
        self.assertFalse(self.guard(home, selected, "commit-local", "--target", "api")["operationBlocked"])
        self.assertTrue(self.blocked(home, selected, "commit-local"))
        self.assertTrue(self.blocked(home, selected, "commit-local", "--target", "unknown"))
        for field, replacement in (("root", str(home)), ("repository", "example/home"),
                                   ("permissionLevel", "Full"), ("route", [])):
            forged = copy.deepcopy(selected)
            forged[field] = replacement
            self.assertTrue(self.blocked(home, forged, "commit-local", "--target", "api"))
        # Even still-permissive escalation changes the recorded selection on resume.
        self.fixture.grant_permissions(home, "--permission", "api", "Full")
        self.assertTrue(self.blocked(home, selected, "commit-local", "--target", "api"))
        current = self.resolve(home, "api")
        self.assertFalse(self.guard(home, current, "commit-local", "--target", "api")["operationBlocked"])
        subprocess.run(["git", "-C", str(self.api), "remote", "set-url", "origin",
                        "https://github.com/other/api.git"], check=True)
        self.assertTrue(self.blocked(home, current, "read-repository", "--target", "api"))

    def test_fast_checkpoint_and_existing_worktree_remain_bound_to_primary(self):
        home = self.fixture.home(approved=False)
        self.fixture.grant_permissions(home, "--permission", "api", "Develop")
        selected = self.resolve(home, "api")
        checkpoint = ".agents/runs/fixture.json"
        self.assertTrue(self.blocked(home, selected, "write-run-checkpoint", "--target", "api",
                                     "--checkpoint-path", checkpoint))
        ignore = self.api / ".gitignore"
        ignore.write_text(ignore.read_text() + "\n/.agents/runs/\n")
        self.assertTrue(self.blocked(home, selected, "write-run-checkpoint", "--target", "api",
                                     "--checkpoint-path", checkpoint))
        before = self.fixture.snapshot()
        preview = self.fixture.runtime_setup(home, "--allow-target-checkpoint", "api", apply=False)
        self.assertTrue(preview["requiresConfirmation"])
        self.assertEqual(self.fixture.snapshot(), before)
        self.fixture.runtime_setup(home, "--allow-target-checkpoint", "api")
        self.assertFalse((self.api / ".agents/runs").exists())
        planned = self.guard(home, selected, "write-run-checkpoint", "--target", "api", "--checkpoint-path", checkpoint)
        self.assertFalse(planned["operationBlocked"])
        self.assertEqual(planned["registeredRoot"], str(self.api))
        self.assertEqual(planned["requiresGate"], "execution-plan")
        manifest_path = home / ".agents/setup/home-permissions-runtime.json"
        original_manifest = manifest_path.read_bytes()
        forged = json.loads(original_manifest)
        forged["targetCheckpointRoutes"][0]["pointer_sha256"] = "0" * 64
        forged.pop("checksum")
        canonical = (json.dumps(forged, indent=2, sort_keys=True) + "\n").encode()
        forged["checksum"] = "sha256:" + hashlib.sha256(canonical).hexdigest()
        manifest_path.write_text(json.dumps(forged))
        self.assertTrue(self.blocked(home, selected, "write-run-checkpoint", "--target", "api",
                                     "--checkpoint-path", checkpoint))
        manifest_path.write_bytes(original_manifest)
        self.assertTrue(self.blocked(home, selected, "write-run-checkpoint", "--target", "api",
                                     "--checkpoint-path", ".agents/permissions.toml"))
        self.assertTrue(self.blocked(home, selected, "write-run-checkpoint", "--target", "api",
                                     "--checkpoint-path", checkpoint, "--workspace-root", str(home)))
        subprocess.run(["git", "-C", str(self.api), "add", "AGENTS.md", ".gitignore"], check=True)
        subprocess.run(["git", "-C", str(self.api), "-c", "user.name=Fixture",
                        "-c", "user.email=fixture@example.test", "commit", "-qm", "fixture"], check=True)
        linked = self.folder / "fast-worktree"
        subprocess.run(["git", "-C", str(self.api), "worktree", "add", "-q", "--detach", str(linked)], check=True)
        commit = self.guard(home, selected, "commit-local", "--target", "api", "--workspace-root", str(linked))
        self.assertFalse(commit["operationBlocked"])
        self.assertEqual(commit["registeredRoot"], str(self.api))
        self.assertEqual(commit["workspaceRoot"], str(linked))
        self.assertEqual(commit["requiresGate"], "execution-plan")
        self.assertTrue(self.blocked(home, selected, "write-run-checkpoint", "--target", "api",
                                     "--checkpoint-path", checkpoint, "--workspace-root", str(linked)))
        config = home / ".codex/config.toml"
        original = config.read_text()
        rule = f'{json.dumps(str(self.api / ".agents/runs"))} = "write"'
        self.assertIn(rule, original)
        config.write_text(original.replace(rule, rule.replace('"write"', '"read"')))
        self.assertTrue(self.blocked(home, selected, "write-run-checkpoint", "--target", "api",
                                     "--checkpoint-path", checkpoint))
        config.write_text(original)
        self.fixture.runtime_setup(home, "--remove-target-checkpoint", "api")
        self.assertTrue(self.blocked(home, selected, "write-run-checkpoint", "--target", "api",
                                     "--checkpoint-path", checkpoint))

    def test_fast_standalone_keeps_local_gate_no_context_selector_or_remote(self):
        standalone = self.resolve(self.api)
        for operation in ("read-repository", "check-execution-plan", "write-repository", "test-repository", "commit-local"):
            result = self.guard(self.api, standalone, operation)
            self.assertFalse(result["operationBlocked"])
            self.assertIsNone(result["decisionAllows"])
            self.assertEqual(result["effectiveStatus"], "unverified")
            self.assertEqual(result["registeredRoot"], str(self.api))
            self.assertEqual(result["requiresGate"], None if operation == "read-repository" else "execution-plan")
        for operation, options in (("read-context", ("--context-selector", "web")),
                                   ("commit-local", ("--target", "api")),
                                   ("push-feature-branch", ()), ("create-pull-request", ()),
                                   ("create-parent-specification-issue", ())):
            self.assertTrue(self.blocked(self.api, standalone, operation, *options))


if __name__ == "__main__":
    unittest.main()
