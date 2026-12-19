"""Validate multi-repository selection, artifact routing and scheduling on disposable repos."""

import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SETUP = ROOT / "skills/setup-matt-pocock-skills/scripts/configure_repository.py"
RESOLVER = ROOT / "skills/ai-workflow/scripts/resolve_feature.py"
SCHEDULER = ROOT / "skills/ai-workflow/scripts/schedule_tickets.py"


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
            "--home-project", "alias-api", "../backend", "example/backend",
        )

    def cli(self, script, *args, accepted=True):
        result = subprocess.run([sys.executable, str(script), *map(str, args)],
                                capture_output=True, text=True)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode == 0, accepted, result.stdout + result.stderr)
        return result.stdout

    def configure(self, name, *options):
        root = self.folder / name
        subprocess.run(["git", "init", "-q", root], check=True)
        subprocess.run(["git", "-C", root, "remote", "add", "origin",
                        f"git@github.com:example/{name}.git"], check=True)
        arguments = (root, "--github-repository", f"example/{name}",
                     "--contract-file", ROOT / ".agents/project-contract.md",
                     "--instruction-file", "AGENTS.md", *options)
        preview = self.cli(SETUP, *arguments)
        token = next(line.split(": ", 1)[1] for line in preview.splitlines()
                     if line.startswith("Setup plan token: "))
        self.cli(SETUP, *arguments, "--apply", "--confirmed",
                 "--workspace-confirmed", "--contract-confirmed", "--plan-token", token)
        return root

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
                        ("--target", "api", "--target", "alias-api"),
                        ("--target", "unknown")):
            self.resolve(self.home, *options, accepted=False)
        self.resolve(self.home, accepted=False)
        self.resolve(self.backend, "--target", "web", accepted=False)
        self.resolve(self.backend, "--include-home", accepted=False)
        subprocess.run(["git", "-C", self.frontend, "config", "remote.origin.pushurl",
                        "git@github.com:other/fork.git"], check=True)
        self.resolve(self.home, "--target", "api", "--target", "web", accepted=False)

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
    def test_exact_multi_repo_policy_rejects_scope_and_authority_drift(self):
        model = json.loads((ROOT / "skills/ai-workflow/references/state-machine.json").read_text())
        policy = model["multiRepositoryPolicy"]
        self.assertEqual(policy["issueIdentity"], "qualified-owner-repository-number")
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
