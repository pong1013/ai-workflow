"""Validate multi-repository selection, artifact routing and scheduling on disposable repos."""

import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SETUP = ROOT / "skills/setup-matt-pocock-skills/scripts/configure_repository.py"
RESOLVER = ROOT / "skills/ai-workflow/scripts/resolve_feature.py"
SCHEDULER = ROOT / "skills/ai-workflow/scripts/schedule_tickets.py"
GUARD = ROOT / "skills/ai-workflow/scripts/permission_guard.py"


class MultiRepositoryAcceptance(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.backend = self.configure("backend")
        self.frontend = self.configure("frontend")
        self.home = self.configure(
            "home",
            "--home-project", "api", "../backend", "example/backend",
            "--home-project", "web", "../frontend", "example/frontend",
        )
        self.grant(self.home, "--permission", "api", "Full", "--permission", "web", "Full")

    def cli(self, script, *args, accepted=True):
        result = subprocess.run([sys.executable, str(script), *map(str, args)],
                                capture_output=True, text=True,
                                env=getattr(self, "guard_environment", None))
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode == 0, accepted, result.stdout + result.stderr)
        return result.stdout

    def configure(self, name, *options, repository=None, native_policy=False):
        root = self.folder / name
        repository = repository or f"example/{name}"
        subprocess.run(["git", "init", "-q", root], check=True)
        subprocess.run(["git", "-C", root, "remote", "add", "origin",
                        f"git@github.com:{repository}.git"], check=True)
        approval = ()
        if native_policy:
            draft = self.folder / f"{name}-policy.md"
            draft.write_text("# Engineering agreement\n\n"
                             "Before handing off, execute make verify.\n"
                             "For focused tests run `make unit`.\n"
                             "Never modify generated schema files.\n")
            (root / "Makefile").write_text("verify:\n\t@true\nunit:\n\t@true\n")
            policy_arguments = ("--agents-file", draft)
        else:
            policy_arguments = ("--contract-file", ROOT / "tests/fixtures/legacy-project-contract.md")
            approval = ("--workspace-confirmed", "--contract-confirmed")
        arguments = (root, "--github-repository", repository,
                     *policy_arguments, "--instruction-file", "AGENTS.md", *options)
        preview = self.cli(SETUP, *arguments)
        token = next(line.split(": ", 1)[1] for line in preview.splitlines()
                     if line.startswith("Setup plan token: "))
        self.cli(SETUP, *arguments, "--apply", "--confirmed", *approval, "--plan-token", token)
        return root

    def grant(self, home, *options):
        helper = ROOT / "skills/setup-home-repo-permissions/scripts/setup_permissions.py"
        preview = json.loads(self.cli(helper, home, *options))
        self.cli(helper, home, *options, "--apply", "--plan-token", preview["planToken"])

    def nested_fixture(self, *, project_level="Read"):
        project = self.configure("project",
                                 "--home-project", "api", "../backend", "example/backend",
                                 "--home-project", "web", "../frontend", "example/frontend")
        self.grant(project, "--permission", "api", "Full", "--permission", "web", "Full")
        other = self.configure("other")
        home = self.configure("nested-home",
                              "--home-project", "project", "../project", "example/project",
                              "--home-project", "other", "../other", "example/other")
        self.grant(home, "--permission", "project", project_level, "--permission", "other", "Full")
        return home, project, other

    def snapshot(self):
        return {p.relative_to(self.folder): p.read_bytes()
                for p in self.folder.rglob("*") if p.is_file()}

    def resolve(self, launch, *options, plan=None, accepted=True):
        if plan is not None:
            self.plan_file = self.folder / "approved-plan.json"
            self.plan_file.write_text(json.dumps(plan))
            options += ("--plan", self.plan_file)
        before = self.snapshot()
        result = self.cli(RESOLVER, launch, *options, accepted=accepted)
        self.assertEqual(self.snapshot(), before)
        return json.loads(result) if accepted else None

    @staticmethod
    def plan():
        return {
            "specRepositories": ["example/backend", "example/frontend"],
            "specificationIssue": "example/home#21",
            "tickets": [
                {"id": "T01", "repositories": ["example/backend"], "blockers": [],
                 "issue": "example/backend#22"},
                {"id": "T02", "repositories": ["example/frontend"], "blockers": [],
                 "issue": "example/frontend#22"},
                {"id": "T03", "repositories": ["example/backend", "example/frontend"],
                 "blockers": ["T01", "T02"], "issue": "example/home#23"},
            ],
        }

    def profile_for_guard(self):
        mock_bin = self.folder / "guard-bin"
        mock_bin.mkdir(exist_ok=True)
        codex = mock_bin / "codex"
        codex.write_text("#!/bin/sh\nprintf '%s\\n' 'codex-cli 0.200.0'\n")
        codex.chmod(0o755)
        self.guard_environment = dict(os.environ)
        self.guard_environment["PATH"] = str(mock_bin) + os.pathsep + self.guard_environment.get("PATH", "")

    def guard(self, selection, repository, operation, *options):
        path = self.folder / "guard-selection.json"
        path.write_text(json.dumps(selection))
        before = self.snapshot()
        result = subprocess.run([sys.executable, "-B", str(GUARD), str(path), "--repository", repository,
                                 "--operation", operation, *options],
                                capture_output=True, text=True, env=getattr(self, "guard_environment", None))
        self.assertNotIn("Traceback", result.stderr)
        try:
            parsed = json.loads(result.stdout)
        except ValueError:
            self.fail(result.stdout + result.stderr)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(parsed["approvalAuthority"])
        self.assertTrue(parsed["hostCapabilityRequired"])
        return parsed

    def test_full_stage_permissions_are_per_repository_and_never_supply_gate_authority(self):
        self.profile_for_guard()
        self.grant(self.home, "--permission", "api", "Write", "--permission", "web", "Develop",
                   "--network-domain", "github.com", "--tool", "git", "Allow", "--tool", "gh", "Allow")
        selected = self.resolve(self.home, "--target", "api", "--target", "web")
        stages = {
            "read-repository": (True, True),
            "write-repository": (True, True),
            "test-repository": (True, True),
            "create-or-switch-feature-branch": (False, True),
            "create-or-switch-feature-worktree": (False, True),
            "create-ticket-worktree": (False, True),
            "synchronize-ticket-worktree": (False, True),
            "stage-ticket": (False, True),
            "commit-ticket": (False, True),
            "integrate-ticket-fast-forward": (False, True),
            "create-pull-request": (False, False),
            "push-feature-branch": (False, False),
            "update-pull-request": (False, False),
            "mark-pull-request-ready": (False, False),
            "merge-pull-request": (False, False),
        }
        for operation, allowed in stages.items():
            for repository, expected in zip(("example/backend", "example/frontend"), allowed):
                with self.subTest(operation=operation, repository=repository):
                    extra = (("--network-domain", "github.com", "--tool", "gh")
                             if operation in {"create-pull-request", "update-pull-request", "mark-pull-request-ready", "merge-pull-request"}
                             else ("--network-domain", "github.com", "--tool", "git")
                             if operation == "push-feature-branch" else ())
                    result = self.guard(selected, repository, operation, *extra)
                    self.assertEqual(result["decisionAllows"], expected)
                    self.assertEqual(result["operationBlocked"], not expected)
                    if expected:
                        self.assertEqual(result["effectiveStatus"], "unverified")
        self.grant(self.home, "--permission", "web", "Full")
        selected = self.resolve(self.home, "--target", "api", "--target", "web")
        for operation, gate, tool in (
            ("create-pull-request", "delivery", "gh"),
            ("push-feature-branch", "delivery", "git"),
            ("update-pull-request", "delivery", "gh"),
            ("mark-pull-request-ready", "delivery", "gh"),
            ("merge-pull-request", "auto-merge-authority", "gh"),
        ):
            result = self.guard(selected, "example/frontend", operation,
                                "--network-domain", "github.com", "--tool", tool)
            self.assertTrue(result["decisionAllows"])
            self.assertFalse(result["operationBlocked"])
            self.assertEqual(result["requiresGate"], gate)
            self.assertEqual(result["effectiveStatus"], "unverified")
            self.assertTrue(self.guard(selected, "example/frontend", operation,
                                       "--network-domain", "other.example.test", "--tool", tool)["operationBlocked"])

    def test_permission_guard_revalidates_only_affected_route_and_rejects_forged_scope(self):
        self.profile_for_guard()
        self.grant(self.home, "--permission", "api", "Develop", "--permission", "web", "Develop")
        selected = self.resolve(self.home, "--target", "api", "--target", "web")
        self.assertFalse(self.guard(selected, "example/backend", "commit-ticket")["operationBlocked"])
        self.assertFalse(self.guard(selected, "example/frontend", "commit-ticket")["operationBlocked"])
        # Changing one approved level invalidates that selection without blocking the unrelated route.
        self.grant(self.home, "--permission", "api", "Read")
        self.assertTrue(self.guard(selected, "example/backend", "commit-ticket")["operationBlocked"])
        self.assertFalse(self.guard(selected, "example/frontend", "commit-ticket")["operationBlocked"])
        for operation in ("write-repository", "push-feature-branch"):
            self.assertTrue(self.guard(selected, "example/home", operation)["operationBlocked"])
        forged = copy.deepcopy(selected)
        forged["routes"][0]["selector"] = "web"
        self.assertTrue(self.guard(forged, "example/backend", "commit-ticket")["operationBlocked"])
        forged = copy.deepcopy(selected)
        forged["projects"][0]["root"] = str(self.frontend)
        self.assertTrue(self.guard(forged, "example/backend", "read-repository")["operationBlocked"])
        forged["routes"][0]["root"] = str(self.frontend)
        self.assertTrue(self.guard(forged, "example/backend", "read-repository")["operationBlocked"])
        subprocess.run(["git", "-C", str(self.backend), "remote", "set-url", "origin",
                        "https://github.com/other/backend.git"], check=True)
        self.assertTrue(self.guard(selected, "example/backend", "read-repository")["operationBlocked"])
        self.assertFalse(self.guard(selected, "example/frontend", "read-repository")["operationBlocked"])

    def test_guard_binds_existing_linked_worktree_to_selected_git_identity(self):
        self.profile_for_guard()
        self.grant(self.home, "--permission", "api", "Develop")
        selected = self.resolve(self.home, "--target", "api")
        subprocess.run(["git", "-C", str(self.backend), "add", "AGENTS.md"], check=True)
        subprocess.run(["git", "-C", str(self.backend), "-c", "user.name=Fixture",
                        "-c", "user.email=fixture@example.test", "commit", "-qm", "fixture"], check=True)
        linked = self.folder / "backend-worktree"
        subprocess.run(["git", "-C", str(self.backend), "worktree", "add", "-q", "--detach", str(linked)], check=True)
        genuine = self.guard(selected, "example/backend", "synchronize-ticket-worktree",
                             "--workspace-root", str(linked))
        self.assertFalse(genuine["operationBlocked"])
        self.assertEqual(genuine["workspaceRoot"], str(linked))
        self.assertEqual(genuine["effectiveStatus"], "unverified")
        self.assertEqual(genuine["requiresGate"], "ticket-workspace-authority")
        subprocess.run(["git", "-C", str(self.backend), "config", "extensions.worktreeConfig", "true"], check=True)
        subprocess.run(["git", "-C", str(linked), "config", "--worktree", "remote.origin.pushurl",
                        "https://github.com/other/backend.git"], check=True)
        self.assertTrue(self.guard(selected, "example/backend", "synchronize-ticket-worktree",
                                   "--workspace-root", str(linked))["operationBlocked"])
        subprocess.run(["git", "-C", str(linked), "config", "--worktree", "--unset", "remote.origin.pushurl"], check=True)
        for incorrect in (self.frontend, self.folder / "does-not-exist"):
            bad = self.guard(selected, "example/backend", "synchronize-ticket-worktree",
                             "--workspace-root", str(incorrect))
            self.assertTrue(bad["operationBlocked"])
        # A separate checkout with the same claimed GitHub remote is not a linked worktree.
        impostor = self.configure("impostor", repository="example/backend")
        self.assertTrue(self.guard(selected, "example/backend", "synchronize-ticket-worktree",
                                   "--workspace-root", str(impostor))["operationBlocked"])
        denied = self.folder / "denied-worktree"
        subprocess.run(["git", "-C", str(self.backend), "worktree", "add", "-q", "--detach", str(denied)], check=True)
        instructions = self.home / "AGENTS.md"
        text = instructions.read_text()
        pointer = next(line for line in text.splitlines() if "../backend" in line)
        instructions.write_text(text.replace(pointer, pointer + "\n- denied — ../denied-worktree — https://github.com/example/denied.git"))
        self.grant(self.home)
        selected = self.resolve(self.home, "--target", "api")
        self.assertTrue(self.guard(selected, "example/backend", "synchronize-ticket-worktree",
                                   "--workspace-root", str(denied))["operationBlocked"])

    def test_parent_tracker_destination_is_exact_and_not_a_product_write_grant(self):
        self.profile_for_guard()
        home, project, other = self.nested_fixture()
        self.grant(project, "--network-domain", "github.com", "--tool", "gh", "Allow")
        self.grant(home, "--network-domain", "github.com", "--tool", "gh", "Allow")
        self.grant(home, "--include-route", "project/api", "--include-route", "project/web")
        plan = self.plan()
        plan.pop("specificationIssue")
        for item in plan["tickets"]:
            item.pop("issue", None)
        selected = self.resolve(home, "--target", "project/api", "--target", "project/web", plan=plan)
        self.assertEqual(selected["specification"]["repository"], "example/project")
        self.assertNotIn("example/project", {row["repository"] for row in selected["projects"]})
        remote = ("--network-domain", "github.com", "--tool", "gh")
        parent = self.guard(selected, "example/project", "create-parent-specification-issue", *remote)
        self.assertEqual(parent["action"], "read")
        self.assertTrue(parent["decisionAllows"])
        self.assertFalse(parent["operationBlocked"])
        self.assertEqual(parent["requiresGate"], "specification")
        self.assertEqual(parent["effectiveStatus"], "unverified")
        connector = self.guard(selected, "example/project", "create-parent-specification-issue", *remote, "--connector")
        self.assertFalse(connector["operationBlocked"])
        self.assertEqual(connector["effectiveStatus"], "unverified")
        self.assertIn("connector", " ".join(connector["reasons"]).lower())
        self.assertTrue(self.guard(selected, "example/project", "create-parent-specification-issue",
                                   "--tool", "gh", "--connector")["operationBlocked"])
        for incorrect in ("example/nested-home", "example/backend", "example/other"):
            self.assertTrue(self.guard(selected, incorrect, "create-parent-specification-issue", *remote)["operationBlocked"])
        self.assertTrue(self.guard(selected, "example/project", "write-repository")["operationBlocked"])
        self.assertTrue(self.guard(selected, "example/project", "create-parent-specification-issue")["operationBlocked"])
        self.assertTrue(self.guard(selected, "example/project", "create-parent-specification-issue",
                                   "--network-domain", "other.example.test", "--tool", "gh")["operationBlocked"])
        self.assertTrue(self.guard(selected, "example/project", "create-parent-specification-issue",
                                   "--network-domain", "github.com", "--tool", "unknown")["operationBlocked"])
        single = self.guard(selected, "example/backend", "create-ticket-sub-issues", *remote, "--ticket-id", "T01")
        self.assertFalse(single["operationBlocked"])
        self.assertEqual(single["requiresGate"], "ticket-breakdown")
        cross = self.guard(selected, "example/project", "create-ticket-sub-issues", *remote, "--ticket-id", "T03")
        self.assertFalse(cross["operationBlocked"])
        self.assertTrue(self.guard(selected, "example/backend", "create-ticket-sub-issues", *remote,
                                   "--ticket-id", "T03")["operationBlocked"])
        self.assertTrue(self.guard(selected, "example/project", "create-ticket-sub-issues", *remote,
                                   "--ticket-id", "unknown")["operationBlocked"])
        for tracker in ("example/project", "example/backend"):
            link = self.guard(selected, tracker, "link-tracker-relationships", *remote, "--ticket-id", "T01")
            self.assertFalse(link["operationBlocked"])
            self.assertEqual(link["requiresGate"], "ticket-breakdown")
        self.assertTrue(self.guard(selected, "example/frontend", "link-tracker-relationships", *remote,
                                   "--ticket-id", "T01")["operationBlocked"])
        forged = copy.deepcopy(selected)
        forged["specification"]["repository"] = "example/nested-home"
        self.assertTrue(self.guard(forged, "example/nested-home", "create-parent-specification-issue", *remote)["operationBlocked"])
        # Tracker authorization is still tied to live navigation and policy.
        self.grant(project, "--tool", "gh", "Deny")
        self.assertTrue(self.guard(selected, "example/project", "create-parent-specification-issue", *remote)["operationBlocked"])
        self.assertTrue(self.guard(selected, "example/backend", "create-ticket-sub-issues", *remote,
                                   "--ticket-id", "T01")["operationBlocked"])

    def test_checkpoint_guard_is_narrow_and_retains_workspace_authority(self):
        self.profile_for_guard()
        self.grant(self.home, "--permission", "api", "Develop", "--permission", "web", "Develop")
        selected = self.resolve(self.home, "--target", "api", "--target", "web")
        canonical_path = ".agents/runs/feature-123.json"
        granted = self.guard(selected, "example/home", "write-run-checkpoint", "--checkpoint-path", canonical_path)
        self.assertFalse(granted["operationBlocked"])
        self.assertEqual(granted["requiresGate"], "feature-request-and-workspace")
        self.assertEqual(granted["effectiveStatus"], "unverified")
        self.assertTrue(self.guard(selected, "example/home", "write-repository")["operationBlocked"])
        self.assertTrue(self.guard(selected, "example/home", "write-run-checkpoint")["operationBlocked"])
        for invalid in (".agents/permissions.toml", ".git/config", ".agents/runs/../permissions.toml",
                        ".agents/runs/feature-123.txt", str(self.home / canonical_path)):
            self.assertTrue(self.guard(selected, "example/home", "write-run-checkpoint",
                                       "--checkpoint-path", invalid)["operationBlocked"])
        path = self.home / canonical_path
        path.symlink_to(self.backend / "AGENTS.md")
        self.assertTrue(self.guard(selected, "example/home", "write-run-checkpoint",
                                   "--checkpoint-path", canonical_path)["operationBlocked"])
        path.unlink()
        path.write_text("{}")
        subprocess.run(["git", "-C", str(self.home), "add", "-f", canonical_path], check=True)
        self.assertTrue(self.guard(selected, "example/home", "write-run-checkpoint",
                                   "--checkpoint-path", canonical_path)["operationBlocked"])
        subprocess.run(["git", "-C", str(self.home), "rm", "--cached", canonical_path], check=True,
                       capture_output=True)
        path.unlink()
        config = self.home / ".codex/config.toml"
        original = config.read_text()
        config.write_text(original.replace(f'{json.dumps(str(path.parent))} = "write"',
                                           f'{json.dumps(str(path.parent))} = "read"'))
        self.assertTrue(self.guard(selected, "example/home", "write-run-checkpoint",
                                   "--checkpoint-path", canonical_path)["operationBlocked"])
        for drift in (
            original.replace('[permissions.ai-workflow-home.filesystem]',
                             '[permissions.ai-workflow-home]\nextends = ":workspace"\n[permissions.ai-workflow-home.filesystem]'),
            original.replace(f'{json.dumps(str(self.home))} = true\n', ""),
            original.replace('"**/.env" = "deny"', '"**/.env" = "read"'),
            original.replace('[permissions.ai-workflow-home.filesystem]',
                             '[permissions.ai-workflow-home.filesystem]\n' + json.dumps(str(self.home / "AGENTS.md")) + ' = "write"'),
        ):
            self.assertNotEqual(drift, original)
            config.write_text(drift)
            self.assertTrue(self.guard(selected, "example/home", "write-run-checkpoint",
                                       "--checkpoint-path", canonical_path)["operationBlocked"])
        self.assertTrue(self.guard(selected, "example/home", "create-or-switch-feature-branch")["operationBlocked"])

    def test_standalone_guard_preserves_existing_authority_without_synthetic_full(self):
        standalone = self.resolve(self.backend)
        for operation, gate in (("write-repository", "approved-work-scope"),
                                ("commit-ticket", "ticket-commit-authority"),
                                ("push-feature-branch", "delivery")):
            extra = ("--network-domain", "github.com", "--tool", "git") if operation == "push-feature-branch" else ()
            result = self.guard(standalone, "example/backend", operation, *extra)
            self.assertIsNone(result["decisionAllows"])
            self.assertEqual(result["effectiveStatus"], "unverified")
            self.assertEqual(result["requiresGate"], gate)
        self.assertTrue(self.guard(standalone, "example/frontend", "write-repository")["operationBlocked"])

    def test_full_standalone_uses_new_setup_policy_without_a_separate_contract(self):
        checkout = self.configure("native", native_policy=True)
        self.assertFalse((checkout / ".agents/project-contract.md").exists())
        result = self.resolve(checkout)
        self.assertEqual(result["mode"], "standalone")
        self.assertEqual(result["projects"], [
            {"repository": "example/native", "root": str(checkout)},
        ])
        self.assertEqual(set(result["projectPolicies"]), {"example/native"})
        policy = result["projectPolicies"]["example/native"]
        self.assertEqual(policy["root"], str(checkout))
        self.assertEqual(policy["completeVerification"], "make verify")
        self.assertIn("make unit", policy["focusedVerification"])
        self.assertIn("Never modify generated schema files.", policy["restrictions"])
        self.assertFalse(policy["legacyContract"])
        self.assertIn("AGENTS.md", policy["sourceHashes"])
        self.assertIn("Makefile", policy["sourceHashes"])
        self.assertNotIn(".agents/project-contract.md", policy["sourceHashes"])
        self.assertFalse((checkout / ".agents/project-contract.md").exists())

    def test_full_routed_feature_keeps_distinct_native_and_legacy_policies(self):
        native = self.configure("native", native_policy=True)
        home = self.configure(
            "native-home",
            "--home-project", "new", "../native", "example/native",
            "--home-project", "old", "../backend", "example/backend",
            "--home-project", "unselected", "../frontend", "example/frontend",
            native_policy=True,
        )
        self.grant(home, "--permission", "new", "Full", "--permission", "old", "Read")
        (native / "AGENTS.md").write_text((native / "AGENTS.md").read_text().replace(
            "execute make verify.", "execute make inspect."))
        (native / "Makefile").write_text("inspect:\n\t@true\nunit:\n\t@true\n")
        (self.frontend / "AGENTS.md").write_text("Incomplete unrelated denied policy.\n")
        plan = {
            "specRepositories": ["example/native", "example/backend"],
            "specificationIssue": "example/native-home#17",
            "tickets": [{"id": "T", "repositories": ["example/native", "example/backend"],
                         "blockers": [], "issue": "example/native-home#18"}],
        }
        result = self.resolve(home, "--target", "new", "--target", "old", plan=plan)
        policies = result["projectPolicies"]
        self.assertEqual(set(policies), {"example/native-home", "example/native", "example/backend"})
        self.assertEqual(policies["example/native-home"]["root"], str(home))
        self.assertEqual(policies["example/native"]["root"], str(native))
        self.assertEqual(policies["example/backend"]["root"], str(self.backend))
        self.assertEqual(policies["example/native"]["completeVerification"], "make inspect")
        self.assertEqual(policies["example/backend"]["completeVerification"], "make verify")
        self.assertFalse(policies["example/native-home"]["legacyContract"])
        self.assertFalse(policies["example/native"]["legacyContract"])
        self.assertTrue(policies["example/backend"]["legacyContract"])
        self.assertEqual(result["specification"]["issue"], "example/native-home#17")
        self.assertEqual(result["tickets"][0]["issue"], "example/native-home#18")
        self.assertEqual({route["repository"]: route["permissionLevel"] for route in result["routes"]},
                         {"example/native": "Full", "example/backend": "Read"})
        self.assertEqual({project["repository"] for project in result["projects"]},
                         {"example/native", "example/backend"})

        # Re-resolving a later, modified policy must not reuse earlier evidence.
        self.resolve(home, "--target", "unselected", accepted=False)
        (native / "README.md").write_text("Run `make unit` for complete verification.\n")
        self.resolve(home, "--target", "new", accepted=False)
        unaffected = self.resolve(home, "--target", "old")
        self.assertEqual(set(unaffected["projectPolicies"]), {"example/native-home", "example/backend"})
        self.assertFalse((native / ".agents/project-contract.md").exists())

    def test_full_nested_resolution_collects_only_the_verified_ancestry(self):
        home, project, other = self.nested_fixture()
        # An invalid unselected sibling is not a governing source for this route.
        (other / "AGENTS.md").write_text("Incomplete unrelated policy.\n")
        result = self.resolve(home, "--target", "project/api")
        policies = result["projectPolicies"]
        self.assertEqual(set(policies), {"example/nested-home", "example/project", "example/backend"})
        self.assertEqual(policies["example/project"]["root"], str(project))
        self.assertEqual(policies["example/backend"]["root"], str(self.backend))
        self.assertEqual({row["repository"] for row in result["projects"]}, {"example/backend"})
        self.assertEqual(result["routes"][0]["permissionLevel"], "Full")

    def test_standalone_and_single_home_selection(self):
        standalone = self.resolve(self.backend)
        self.assertEqual(standalone["mode"], "standalone")
        self.assertEqual(standalone["launch"]["repository"], "example/backend")
        self.assertEqual(standalone["projects"],
                         [{"repository": "example/backend", "root": str(self.backend)}])
        selected = self.resolve(self.home, "--target", "api")
        self.assertEqual(selected["mode"], "home")
        self.assertEqual(selected["launch"]["repository"], "example/home")
        self.assertEqual(selected["projects"],
                         [{"repository": "example/backend", "root": str(self.backend)}])

    def test_multi_repo_scope_routes_tickets_and_preserves_qualified_duplicate_numbers(self):
        resolved = self.resolve(self.home, "--target", "api", "--target", "web",
                                plan=self.plan())
        self.assertEqual({p["repository"]: p["root"] for p in resolved["projects"]},
                         {"example/backend": str(self.backend), "example/frontend": str(self.frontend)})
        self.assertEqual(resolved["specification"]["repository"], "example/home")
        tickets = {t["id"]: t for t in resolved["tickets"]}
        self.assertEqual(tickets["T01"]["repository"], "example/backend")
        self.assertEqual(tickets["T02"]["repository"], "example/frontend")
        self.assertEqual(tickets["T01"]["issue"], "example/backend#22")
        self.assertEqual(tickets["T02"]["issue"], "example/frontend#22")
        self.assertEqual(tickets["T03"]["repository"], "example/home")
        self.assertCountEqual(tickets["T03"]["blockers"], ["T01", "T02"])
        self.assertEqual(tickets["T03"]["issueBlockers"],
                         ["example/backend#22", "example/frontend#22"])
        self.assertCountEqual(tickets["T03"]["repositories"],
                              ["example/backend", "example/frontend"])
        # Tracker routing to Home does not select Home as a writable target.
        self.assertNotIn("example/home", [p["repository"] for p in resolved["projects"]])

    def test_single_repo_routing_and_canonical_issue_case(self):
        plan = {
            "specRepositories": ["EXAMPLE/BACKEND"],
            "specificationIssue": "EXAMPLE/backend#21",
            "tickets": [
                {"id": "T01", "repositories": ["Example/Backend"], "blockers": [],
                 "issue": "example/BACKEND#22"},
                {"id": "T02", "repositories": ["example/backend"], "blockers": ["T01"]},
            ],
        }
        result = self.resolve(self.home, "--target", "api", "--target", "web", plan=plan)
        self.assertEqual(result["specification"]["issue"], "example/backend#21")
        self.assertEqual(result["tickets"][0]["issue"], "example/backend#22")
        self.assertEqual(result["tickets"][1]["issueBlockers"], ["example/backend#22"])
        self.assertNotIn("issue", result["tickets"][1])

    def test_unpublished_blocker_does_not_produce_partial_issue_references(self):
        plan = self.plan()
        del plan["tickets"][1]["issue"]
        result = self.resolve(self.home, "--target", "api", "--target", "web", plan=plan)
        cross_ticket = result["tickets"][2]
        self.assertEqual(cross_ticket["blockers"], ["T01", "T02"])
        self.assertNotIn("issueBlockers", cross_ticket)

    def test_spec_scope_cannot_widen_and_ticket_scope_cannot_escape_spec(self):
        for changes in (
            lambda p: p["specRepositories"].append("example/unknown"),
            lambda p: p["tickets"][1].update(repositories=["example/home"]),
            lambda p: p["specRepositories"].remove("example/frontend"),
        ):
            plan = self.plan()
            changes(plan)
            self.resolve(self.home, "--target", "api", "--target", "web",
                         plan=plan, accepted=False)

    def test_home_writable_scope_requires_explicit_selection(self):
        plan = {
            "specRepositories": ["example/home"],
            "specificationIssue": "example/home#21",
            "tickets": [{"id": "T01", "repositories": ["example/home"], "blockers": []}],
        }
        self.resolve(self.home, "--target", "api", plan=plan, accepted=False)
        selected = self.resolve(self.home, "--include-home", plan=plan)
        self.assertEqual(selected["projects"],
                         [{"repository": "example/home", "root": str(self.home)}])
        self.assertEqual(selected["tickets"][0]["repository"], "example/home")

    def test_wrong_routes_unqualified_or_duplicate_issues_and_invalid_graph_fail_closed(self):
        for changes in (
            lambda p: p["tickets"][0].update(issue="example/frontend#22"),
            lambda p: p["tickets"][0].update(issue="#22"),
            lambda p: p["tickets"][0].update(issue="example/backend#0"),
            lambda p: p.update(specificationIssue="example/backend#21"),
            lambda p: p["tickets"][1].update(id="T01"),
            lambda p: p["tickets"][2].update(blockers=["unknown"]),
            lambda p: p["tickets"][0].update(blockers=["T03"]),
        ):
            plan = self.plan()
            changes(plan)
            self.resolve(self.home, "--target", "api", "--target", "web",
                         plan=plan, accepted=False)
        duplicate = self.plan()
        duplicate["tickets"].append({"id": "T04", "repositories": ["example/backend"],
                                     "blockers": [], "issue": "EXAMPLE/backend#22"})
        self.resolve(self.home, "--target", "api", "--target", "web",
                     plan=duplicate, accepted=False)

    def test_aliases_remote_identity_drift_and_standalone_target_refusal(self):
        for options in (("--target", "api", "--target", "api"),
                        ("--target", "unknown")):
            self.resolve(self.home, *options, accepted=False)
        self.resolve(self.home, accepted=False)
        self.resolve(self.backend, "--target", "web", accepted=False)
        self.resolve(self.backend, "--include-home", accepted=False)
        subprocess.run(["git", "-C", self.frontend, "config", "remote.origin.pushurl",
                        "git@github.com:other/fork.git"], check=True)
        self.resolve(self.home, "--target", "api", "--target", "web", accepted=False)

    def test_duplicate_registered_identity_or_checkout_cannot_bypass_deny(self):
        instructions = self.home / "AGENTS.md"
        original = instructions.read_text()
        pointer = next(line for line in original.splitlines() if "../backend" in line)
        duplicate = pointer.replace("- api —", "- alias-api —")
        self.assertNotEqual(duplicate, pointer)
        instructions.write_text(original.replace(pointer, pointer + "\n" + duplicate))
        self.resolve(self.home, "--target", "api", accepted=False)
        self.resolve(self.home, "--target", "api", "--target", "alias-api", accepted=False)
        # An unrelated, uniquely declared web target remains eligible.
        selected = self.resolve(self.home, "--target", "web")
        self.assertEqual(selected["projects"], [{"root": str(self.frontend),
                                                  "repository": "example/frontend"}])

    def test_selected_nested_duplicate_git_identity_across_distinct_checkouts_is_rejected(self):
        duplicate = self.configure("backend-clone", repository="example/backend")
        first = self.configure("first", "--home-project", "api", "../backend", "example/backend")
        second = self.configure("second", "--home-project", "api", "../backend-clone", "example/backend")
        self.grant(first, "--permission", "api", "Read")
        self.grant(second, "--permission", "api", "Read")
        root = self.configure("duplicate-root",
                              "--home-project", "first", "../first", "example/first",
                              "--home-project", "second", "../second", "example/second")
        self.grant(root, "--permission", "first", "Read", "--permission", "second", "Read")
        one = self.resolve(root, "--target", "first/api")
        two = self.resolve(root, "--target", "second/api")
        self.assertEqual(one["projects"][0]["root"], str(self.backend))
        self.assertEqual(two["projects"][0]["root"], str(duplicate))
        self.resolve(root, "--target", "first/api", "--target", "second/api", accepted=False)

    def test_nested_sibling_tickets_use_deepest_common_verified_home(self):
        home, project, _ = self.nested_fixture()
        plan = self.plan()
        plan["specificationIssue"] = "example/project#21"
        plan["tickets"][2]["issue"] = "example/project#23"
        result = self.resolve(home, "--target", "project/api", "--target", "project/web",
                              plan=plan)
        self.assertEqual(result["launch"], {"root": str(home), "repository": "example/nested-home"})
        self.assertEqual(result["specification"]["repository"], "example/project")
        self.assertEqual(result["tickets"][2]["repository"], "example/project")
        self.assertCountEqual([entry["repository"] for entry in result["projects"]],
                              ["example/backend", "example/frontend"])
        self.assertEqual([route["selector"] for route in result["routes"]], ["project/api", "project/web"])
        for route in result["routes"]:
            self.assertEqual(route["permissionLevel"], "Full")
            self.assertEqual(route["effectiveStatus"], "unverified")
            self.assertEqual(route["route"][0]["permissionLevel"], "Read")
            self.assertEqual(route["route"][0]["target"]["root"], str(project))
        wrong = copy.deepcopy(plan)
        wrong["specificationIssue"] = "example/nested-home#21"
        self.resolve(home, "--target", "project/api", "--target", "project/web",
                     plan=wrong, accepted=False)
        direct = self.resolve(project, "--target", "api", "--target", "web", plan=plan)
        self.assertEqual(direct["specification"], result["specification"])

    def test_nested_cross_project_scope_and_project_home_selection_route_independently(self):
        home, project, other = self.nested_fixture(project_level="Full")
        plan = {
            "specRepositories": ["example/backend", "example/other", "example/project"],
            "specificationIssue": "example/nested-home#30",
            "tickets": [
                {"id": "nested", "repositories": ["example/backend", "example/project"],
                 "blockers": [], "issue": "example/project#31"},
                {"id": "cross", "repositories": ["example/backend", "example/other"],
                 "blockers": ["nested"], "issue": "example/nested-home#32"},
            ],
        }
        result = self.resolve(home, "--target", "project/api", "--target", "other",
                              "--target", "project", plan=plan)
        self.assertEqual(result["specification"]["repository"], "example/nested-home")
        self.assertEqual(result["tickets"][0]["repository"], "example/project")
        self.assertEqual(result["tickets"][1]["repository"], "example/nested-home")
        self.assertEqual(result["tickets"][1]["issueBlockers"], ["example/project#31"])
        routed = {item["selector"]: item for item in result["routes"]}
        self.assertEqual(routed["project"]["root"], str(project))
        self.assertEqual(routed["project"]["permissionLevel"], "Full")
        self.assertEqual(routed["other"]["root"], str(other))
        selected = self.resolve(home, "--target", "project/api", "--include-home")
        launch_route = next(route for route in selected["routes"] if route["selector"] is None)
        self.assertEqual(launch_route["route"], [])
        self.assertEqual(launch_route["root"], str(home))

    def schedule(self, tickets, *, active=(), completed=(), accepted=True):
        path = self.folder / "schedule.json"
        path.write_text(json.dumps({"tickets": tickets, "active": list(active),
                                    "completed": list(completed), "availableSlots": 8}))
        before = self.snapshot()
        result = self.cli(SCHEDULER, path, accepted=accepted)
        self.assertEqual(self.snapshot(), before)
        return json.loads(result) if accepted else None

    def test_multi_repo_ticket_conflicts_on_any_owned_repository(self):
        cross = {"id": "example/home#23", "blockers": [], "workspaceReady": True,
                 "ownershipByRepository": {
                     "example/backend": {"implementation": ["api/login.py"], "quality": []},
                     "example/frontend": {"implementation": [], "quality": ["tests/login.js"]},
                 }}
        backend = {"id": "example/backend#22", "repository": "example/backend",
                   "blockers": [], "workspaceReady": True,
                   "ownership": {"implementation": ["api/login.py"], "quality": []}}
        frontend = {"id": "example/frontend#22", "repository": "example/frontend",
                    "blockers": [], "workspaceReady": True,
                    "ownership": {"implementation": ["tests/login.js"], "quality": []}}
        independent = {"id": "example/frontend#24", "repository": "example/frontend",
                       "blockers": [], "workspaceReady": True,
                       "ownership": {"implementation": ["api/login.py"], "quality": []}}
        tickets = [cross, backend, frontend, independent]
        first = self.schedule(tickets)
        self.assertEqual(first["dispatch"], [cross["id"], independent["id"]])
        self.assertEqual(first["waiting"], {backend["id"]: "ownership-conflict",
                                            frontend["id"]: "ownership-conflict"})
        after = self.schedule(tickets, completed=[cross["id"]])
        self.assertEqual(after["dispatch"], [backend["id"], frontend["id"], independent["id"]])
        ambiguous = copy.deepcopy(cross)
        ambiguous.update(repository="example/backend",
                         ownership={"implementation": ["other.py"], "quality": []})
        self.schedule([ambiguous], accepted=False)


class MultiRepoStateAcceptance(unittest.TestCase):
    def test_permission_guard_registry_is_validated_without_replacing_existing_gate_authority(self):
        model = json.loads((ROOT / "skills/ai-workflow/references/state-machine.json").read_text())
        operations = model["homePermissionPolicy"]["operations"]
        self.assertTrue({row["operation"] for row in model["externalOperations"]} <= set(operations))
        self.assertEqual(operations["read-repository"], {"action": "read", "target": "content"})
        self.assertEqual(operations["test-repository"], {"action": "test", "target": "content"})
        self.assertEqual(operations["create-parent-specification-issue"], {"action": "read", "target": "tracker"})
        self.assertEqual(operations["write-run-checkpoint"], {"action": "write", "target": "checkpoint"})
        self.assertEqual(operations["push-feature-branch"], {"action": "push", "target": "content"})
        authority = {row["operation"]: row["authorizedBy"] for row in model["externalOperations"]}
        for operation, gate in (("create-parent-specification-issue", "specification"),
                                ("create-ticket-sub-issues", "ticket-breakdown"),
                                ("create-or-switch-feature-worktree", "workspace"),
                                ("write-run-checkpoint", "feature-request-and-workspace"),
                                ("write-repository", "approved-work-scope"),
                                ("synchronize-ticket-worktree", "ticket-workspace-authority"),
                                ("commit-ticket", "ticket-commit-authority"),
                                ("integrate-ticket-fast-forward", "ticket-integration-authority"),
                                ("create-pull-request", "delivery"),
                                ("push-feature-branch", "delivery")):
            self.assertEqual(authority[operation], gate)
        validator = ROOT / "scripts/validate_state_machine.py"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state-machine.json"
            for mutation in (
                lambda m: None,
                lambda m: m.pop("homePermissionPolicy"),
                lambda m: m["homePermissionPolicy"]["operations"].pop("synchronize-ticket-worktree"),
                lambda m: m["homePermissionPolicy"]["operations"]["commit-ticket"].update(action="write"),
                lambda m: m["homePermissionPolicy"]["operations"]["create-parent-specification-issue"].update(target="content"),
                lambda m: m["homePermissionPolicy"]["operations"]["write-run-checkpoint"].update(target="content"),
            ):
                draft = copy.deepcopy(model)
                mutation(draft)
                path.write_text(json.dumps(draft))
                result = subprocess.run([sys.executable, str(validator), str(path)],
                                        capture_output=True, text=True)
                self.assertNotIn("Traceback", result.stderr)
                self.assertEqual(result.returncode == 0, draft == model, result.stdout + result.stderr)

    def test_project_policy_mapping_is_evidence_only_and_keeps_the_preflight_gate(self):
        model = json.loads((ROOT / "skills/ai-workflow/references/state-machine.json").read_text())
        self.assertEqual(model["projectPolicy"], {
            "helper": "../setup-matt-pocock-skills/scripts/discover_project_policy.py",
            "selectionField": "projectPolicies",
            "source": "agents-with-legacy-contract-compatibility",
            "authorization": "evidence-only",
        })
        self.assertIn({"from": "contract", "event": "contract-established", "to": "workspace",
                       "gate": None, "automatic": True}, model["transitions"])
        validator = ROOT / "scripts/validate_state_machine.py"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state-machine.json"
            for key, value in (
                (None, None),
                ("authorization", "approval-authority"),
                ("helper", "../setup-matt-pocock-skills/scripts/resolve_project.py"),
                ("selectionField", "unverifiedPolicy"),
                ("source", "legacy-contract-required"),
            ):
                with self.subTest(key=key):
                    draft = copy.deepcopy(model)
                    if key is not None:
                        draft["projectPolicy"][key] = value
                    path.write_text(json.dumps(draft))
                    result = subprocess.run([sys.executable, str(validator), str(path)],
                                            capture_output=True, text=True)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertEqual(result.returncode == 0, key is None,
                                     result.stdout + result.stderr)

    def test_exact_multi_repo_policy_rejects_scope_and_authority_drift(self):
        model = json.loads((ROOT / "skills/ai-workflow/references/state-machine.json").read_text())
        policy = model["multiRepositoryPolicy"]
        self.assertEqual(policy["issueIdentity"], "qualified-owner-repository-number")
        self.assertEqual(policy["selection"], "explicit-authorized-home-paths-or-standalone")
        self.assertEqual(policy["issueRouting"], "single-scope-target-otherwise-deepest-common-home")
        self.assertEqual(policy["fastScope"], "one-writable-repository")
        validator = ROOT / "scripts/validate_state_machine.py"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state-machine.json"
            for key, replacement in (
                (None, None),
                ("session", "one-session-per-repository"),
                ("issueRouting", "always-home"),
                ("issueIdentity", "issue-number"),
                ("workspace", "unqualified-baseline"),
                ("acceptance", "any-affected-repository-evidence"),
                ("fastScope", "multiple-writable-repositories"),
            ):
                with self.subTest(key=key):
                    draft = copy.deepcopy(model)
                    if key is not None:
                        draft["multiRepositoryPolicy"][key] = replacement
                    path.write_text(json.dumps(draft))
                    result = subprocess.run([sys.executable, str(validator), str(path)],
                                            capture_output=True, text=True)
                    self.assertNotIn("Traceback", result.stderr)
                    self.assertEqual(result.returncode == 0, key is None,
                                     result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
