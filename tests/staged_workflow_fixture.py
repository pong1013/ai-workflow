"""Compose staged workflow helpers against isolated Git fixtures.

The fixture drives helper boundaries and performs local Git operations as the
test controller. It does not invoke a Codex session or contact GitHub.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class StagedWorkflowFixture(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.folder = Path(workspace.name).resolve()
        self.skills = shutil.copytree(ROOT / "skills", self.folder / "skills")
        self.setup_scripts = self.skills / "setup-matt-pocock-skills/scripts"
        self.full_scripts = self.skills / "ai-workflow/scripts"
        self.backend = self.project("backend")
        self.frontend = self.project("frontend")
        self.home = self.project(
            "home",
            "--home-project", "api", "../backend", "example/backend",
            "--home-project", "web", "../frontend", "example/frontend",
        )

    def cli(self, script, *args, ok=True):
        proc = subprocess.run([sys.executable, str(script), *map(str, args)],
                              text=True, capture_output=True)
        self.assertEqual(proc.returncode == 0, ok, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        return proc.stdout

    def git(self, folder, *args):
        return subprocess.check_output(
            ["git", "-C", str(folder), *args],
            text=True, stderr=subprocess.PIPE,
        ).strip()

    def project(self, name, *options, native_policy=False):
        root = self.folder / name
        root.mkdir()
        self.git(root, "init", "-q", "-b", "main")
        self.git(root, "config", "user.name", "Fixture")
        self.git(root, "config", "user.email", "fixture@example.invalid")
        self.git(root, "remote", "add", "origin", f"git@github.com:example/{name}.git")
        setup = self.setup_scripts / "configure_repository.py"
        if native_policy:
            draft = self.folder / f"{name}-reviewed.md"
            draft.write_text("# Engineering agreement\n\nBefore handing off, execute make verify.\n")
            (root / "Makefile").write_text("verify:\n\t@true\n")
            policy_args = ("--agents-file", draft)
            approval = ()
        else:
            policy_args = ("--contract-file", ROOT / "tests/fixtures/legacy-project-contract.md")
            approval = ("--workspace-confirmed", "--contract-confirmed")
        args = (root, "--github-repository", f"example/{name}", *policy_args,
                "--instruction-file", "AGENTS.md", *options)
        before = self.git(root, "status", "--porcelain")
        output = self.cli(setup, *args)
        token = next(line.removeprefix("Setup plan token: ")
                     for line in output.splitlines() if line.startswith("Setup plan token: "))
        self.assertEqual(self.git(root, "status", "--porcelain"), before)
        self.cli(setup, *args, "--apply", "--confirmed", *approval, "--plan-token", token)
        self.git(root, "add", ".")
        self.git(root, "commit", "-qm", "initial fixture")
        return root

    def json_cli(self, script, data, *args):
        fixture = self.folder / "helper-input.json"
        fixture.write_text(json.dumps(data))
        return json.loads(self.cli(script, fixture, *args))

    def test_staged_home_setup_routes_to_same_installed_permission_skill(self):
        router = self.setup_scripts / "setup_permissions_handoff.py"
        before = {p: (self.git(p, "show-ref"), self.git(p, "status", "--porcelain"))
                  for p in (self.home, self.backend, self.frontend)}
        route = json.loads(self.cli(router, self.home, "--expect-home"))
        self.assertEqual(route["mode"], "home")
        handoff = route["permissionSetup"]
        expected = self.skills / "setup-home-repo-permissions/scripts/setup_permissions.py"
        self.assertIn(str(expected), handoff["previewArgv"])
        result = subprocess.run(handoff["previewArgv"] + ["--permission", "api", "Read"],
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        preview = json.loads(result.stdout)
        levels = {entry["alias"]: entry["level"] for entry in preview["repositories"]}
        self.assertEqual(levels, {"api": "Read", "web": "Deny"})
        self.assertFalse((self.home / ".agents/permissions.toml").exists())
        self.assertEqual({p: (self.git(p, "show-ref"), self.git(p, "status", "--porcelain"))
                          for p in before}, before)

        result = subprocess.run(handoff["previewArgv"] + ["--permission", "api", "Read",
                                "--apply", "--plan-token", preview["planToken"]],
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.home / ".agents/permissions.toml").is_file())
        self.assertTrue((self.home / ".agents/setup/home-permissions-receipt.json").is_file())
        self.assertEqual(self.git(self.home, "show-ref"), before[self.home][0])
        for project in (self.backend, self.frontend):
            self.assertEqual((self.git(project, "show-ref"), self.git(project, "status", "--porcelain")),
                             before[project])

    def grant_home_permissions(self, *options):
        permission_setup = self.skills / "setup-home-repo-permissions/scripts/setup_permissions.py"
        preview = json.loads(self.cli(permission_setup, self.home, *options))
        self.cli(permission_setup, self.home, *options, "--apply",
                 "--plan-token", preview["planToken"])

    def test_fast_staged_install_resolves_single_target_without_git_writes(self):
        self.cli(ROOT / "scripts/validate_fast_workflow.py", self.skills)
        self.grant_home_permissions("--permission", "api", "Read")
        before = {p: (self.git(p, "show-ref"), self.git(p, "status", "--porcelain"))
                  for p in (self.home, self.backend, self.frontend)}
        result = json.loads(self.cli(self.setup_scripts / "resolve_project.py",
                                     self.home, "--target", "api"))
        self.assertEqual(result["mode"], "home")
        self.assertEqual(result["root"], str(self.backend))
        self.assertEqual(result["repository"], "example/backend")
        self.assertEqual(result["permissionLevel"], "Read")
        self.assertEqual(result["effectiveStatus"], "unverified")
        standalone = json.loads(self.cli(self.setup_scripts / "resolve_project.py", self.backend))
        self.assertEqual(standalone["mode"], "standalone")
        self.cli(self.setup_scripts / "resolve_project.py", self.home,
                 "--target", "api", "--target", "web", ok=False)
        for p, evidence in before.items():
            self.assertEqual((self.git(p, "show-ref"), self.git(p, "status", "--porcelain")), evidence)

    def test_full_staged_new_policy_resolution_schedule_and_verified_local_integration(self):
        self.backend = self.project("native-backend", native_policy=True)
        self.frontend = self.project("native-frontend", native_policy=True)
        self.home = self.project(
            "native-home",
            "--home-project", "api", "../native-backend", "example/native-backend",
            "--home-project", "web", "../native-frontend", "example/native-frontend",
            native_policy=True,
        )
        self.assertFalse(any((root / ".agents/project-contract.md").exists()
                             for root in (self.home, self.backend, self.frontend)))
        self.verify_local_integration("native-")

    def test_full_staged_resolution_schedule_and_verified_local_integration(self):
        self.verify_local_integration("")

    def verify_local_integration(self, prefix):
        model = self.skills / "ai-workflow/references/state-machine.json"
        self.cli(ROOT / "scripts/validate_state_machine.py", model)
        self.grant_home_permissions("--permission", "api", "Full", "--permission", "web", "Full")
        home_status = self.git(self.home, "status", "--porcelain")
        plan = self.folder / "plan.json"
        plan.write_text(json.dumps({
            "specRepositories": [f"example/{prefix}backend", f"example/{prefix}frontend"],
            "specificationIssue": f"example/{prefix}home#10",
            "tickets": [
                {"id": "A", "repositories": [f"example/{prefix}backend"], "blockers": [],
                 "issue": f"example/{prefix}backend#1"},
                {"id": "B", "repositories": [f"example/{prefix}frontend"], "blockers": [],
                 "issue": f"example/{prefix}frontend#1"},
                {"id": "C", "repositories": [f"example/{prefix}backend", f"example/{prefix}frontend"],
                 "blockers": ["A", "B"], "issue": f"example/{prefix}home#11"},
            ],
        }))
        result = json.loads(self.cli(self.full_scripts / "resolve_feature.py", self.home,
                                     "--target", "api", "--target", "web", "--plan", plan))
        self.assertEqual(result["specification"]["issue"], f"example/{prefix}home#10")
        self.assertEqual(set(result["projectPolicies"]), {
            f"example/{prefix}home", f"example/{prefix}backend", f"example/{prefix}frontend",
        })
        for policy in result["projectPolicies"].values():
            self.assertEqual(policy["completeVerification"], "make verify")
            self.assertEqual(policy["legacyContract"], not bool(prefix))
        ticket_ids = [t["issue"] for t in result["tickets"]]
        self.assertEqual(result["tickets"][2]["issueBlockers"], ticket_ids[:2])

        snapshots = []
        ready_tickets = []
        for project, name in zip(result["projects"], (prefix + "backend", prefix + "frontend")):
            root = Path(project["root"])
            self.assertEqual(project["repository"], f"example/{name}")
            base = self.git(root, "rev-parse", "HEAD")
            self.git(root, "switch", "-qc", "feature/integration")
            snapshot = {
                "repositoryRoot": str(root), "integrationBranch": "feature/integration",
                "ticketRoot": str(self.folder / f"ticket-{name}"),
                "ticketBranch": "feature/ticket-1", "protectedBranches": ["main"],
                "integrationHead": base, "ticketBase": base, "ticketHead": base,
                "phase": "prepare", "approvedOperations": ["create-ticket-worktree",
                "integrate-ticket-fast-forward"], "verifiedCommit": None,
            }
            prepared = self.json_cli(self.full_scripts / "ticket_workspace.py", snapshot)
            self.assertFalse(Path(snapshot["ticketRoot"]).exists())
            subprocess.run(prepared["argv"], check=True, capture_output=True)
            snapshot["phase"] = "ready"
            self.assertIsNone(self.json_cli(self.full_scripts / "ticket_workspace.py",
                                           snapshot)["argv"])
            snapshots.append(snapshot)
            ready_tickets.append({
                "id": f"example/{name}#1", "repository": f"example/{name}",
                "blockers": [], "ownership": {"implementation": ["feature.txt"],
                "quality": ["checks.txt"]}, "workspaceReady": True,
            })

        schedule = {"tickets": ready_tickets + [{
            "id": ticket_ids[2], "blockers": ticket_ids[:2],
            "ownershipByRepository": {name: {"implementation": ["feature.txt"], "quality": []}
                                      for name in (f"example/{prefix}backend", f"example/{prefix}frontend")},
            "workspaceReady": False,
        }], "active": [], "completed": [], "availableSlots": 4}
        initial = self.json_cli(self.full_scripts / "schedule_tickets.py", schedule)
        self.assertEqual(initial["dispatch"], ticket_ids[:2])
        self.assertEqual(initial["remainingSlots"], 0)
        self.assertEqual(initial["waiting"], {ticket_ids[2]: "dependencies"})

        for snapshot in snapshots:
            ticket_root = Path(snapshot["ticketRoot"])
            (ticket_root / "feature.txt").write_text("change\n")
            (ticket_root / "checks.txt").write_text("fixture acceptance\n")
            self.git(ticket_root, "add", "feature.txt", "checks.txt")
            self.git(ticket_root, "commit", "-qm", "fixture accepted work")
            tip = self.git(ticket_root, "rev-parse", "HEAD")
            snapshot.update(phase="integrate", ticketHead=tip, verifiedCommit=tip)
            verdict = self.json_cli(self.full_scripts / "ticket_workspace.py", snapshot)
            subprocess.run(verdict["argv"], check=True, capture_output=True)
            repository = Path(snapshot["repositoryRoot"])
            self.assertEqual(self.git(repository, "rev-parse", "HEAD"), tip)
            self.assertEqual(self.git(repository, "rev-parse", "main"), snapshot["ticketBase"])
            self.assertEqual(self.git(repository, "status", "--porcelain"), "")
        schedule["completed"] = ticket_ids[:2]
        schedule["tickets"][2]["workspaceReady"] = True
        self.assertEqual(self.json_cli(self.full_scripts / "schedule_tickets.py",
                                       schedule)["dispatch"], [ticket_ids[2]])
        self.assertEqual(self.git(self.home, "status", "--porcelain"), home_status)


if __name__ == "__main__":
    unittest.main()
