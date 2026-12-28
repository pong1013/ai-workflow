"""Exercise post-release inventory on disposable nested Homes through the CLI."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest

import multi_repository_acceptance as fixtures

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "skills/ai-workflow/scripts/home_migration.py"
ACTION = Path(".github/workflows/issue-repair.yml")
REPAIR = Path("skills/ai-workflow/scripts/issue_repair.py")


class HomeInventory(unittest.TestCase):
    cli = fixtures.MultiRepositoryAcceptance.cli
    configure = fixtures.MultiRepositoryAcceptance.configure
    grant = fixtures.MultiRepositoryAcceptance.grant
    snapshot = fixtures.MultiRepositoryAcceptance.snapshot

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        fixtures.MultiRepositoryAcceptance.profile_for_guard(self)

    def inventory(self, home):
        before = self.snapshot()
        result = json.loads(self.cli(HELPER, home, "--inventory"))
        self.assertEqual(before, self.snapshot())
        return result

    def test_controller_requires_inventory_after_activation(self):
        path = ROOT / "skills/ai-workflow/references/state-machine.json"
        model = json.loads(path.read_text())
        self.assertIn("downstreamInventoryPolicy", model)
        model["downstreamInventoryPolicy"]["trigger"] = "on-push"
        changed = self.folder / "changed.json"
        changed.write_text(json.dumps(model))
        self.cli(ROOT / "scripts/validate_state_machine.py", changed, accepted=False)

    def test_multiple_levels_and_actual_release_differences(self):
        api = self.configure("api", native_policy=True)
        project = self.configure("project", "--home-project", "api", "../api", "example/api")
        self.grant(project, "--permission", "api", "Full")
        home = self.configure("root", "--home-project", "project", "../project", "example/project")
        self.grant(home, "--permission", "project", "Read")
        self.grant(home, "--include-route", "project/api")
        report = self.inventory(home)
        rows = {row["selector"]: row for row in report["repositories"]}
        self.assertEqual(set(rows), {".", "project", "project/api"})
        self.assertEqual(rows["."]["readPermission"]["route"], [])
        self.assertIsNone(rows["."]["permissionLevel"])
        self.assertIn(".", report["groups"]["needs-migration"])
        self.assertIn(".agents/project-contract.md", rows["project"]["differences"])
        self.assertEqual(rows["project/api"]["differences"], [str(ACTION), str(REPAIR)])
        self.assertEqual(report["groups"]["permission"], ["project"])
        for path in (ACTION, REPAIR):
            (api / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, api / path)
        self.assertEqual(self.inventory(home)["groups"]["compatible"], ["project/api"])

    def test_denied_and_unenrolled_children_are_never_probed(self):
        child = self.configure("api", native_policy=True)
        home = self.configure("root", "--home-project", "api", "../api", "example/api",
                              "--home-project", "blocked", "../missing", "example/blocked")
        self.grant(home, "--permission", "api", "Full", "--permission", "blocked", "Deny")
        (self.folder / "missing").symlink_to("missing")
        (home / ".agents/setup/home-permissions-runtime.json").unlink()
        child.rename(self.folder / "unavailable")
        report = self.inventory(home)
        self.assertEqual(report["groups"]["permission"], ["api", "blocked"])
        self.assertTrue(all("root" not in row for row in report["repositories"] if row["selector"] != "."))
        self.cli(HELPER, home, "--inventory", "--apply", accepted=False)

    def test_group_unsafe_and_missing_routes_without_hiding_valid_sibling(self):
        api = self.configure("api", native_policy=True)
        web = self.configure("web", native_policy=True)
        self.configure("valid", native_policy=True)
        home = self.configure("root", "--home-project", "api", "../api", "example/api",
                              "--home-project", "web", "../web", "example/web",
                              "--home-project", "valid", "../valid", "example/valid")
        self.grant(home, "--permission", "api", "Full", "--permission", "web", "Full",
                   "--permission", "valid", "Full")
        (api / "skills").symlink_to(web)
        web.rename(self.folder / "unavailable")
        report = self.inventory(home)
        self.assertEqual(report["groups"]["conflict"], ["api"])
        self.assertEqual(report["groups"]["unknown"], ["web"])
        self.assertEqual(report["groups"]["needs-migration"], [".", "valid"])

    def test_inventory_flags_checkout_symlink_for_explicit_review(self):
        target = self.configure("target", native_policy=True)
        (self.folder / "link").symlink_to(target, target_is_directory=True)
        home = self.configure("root", "--home-project", "api", "../link", "example/target")
        self.grant(home, "--permission", "api", "Full")
        report = self.inventory(home)
        self.assertEqual(report["groups"]["conflict"], ["api"])
        self.assertNotIn("sourceHashes", next(r for r in report["repositories"] if r["selector"] == "api"))

    def test_cycle_is_reported_without_visiting_launch_again(self):
        project = self.configure("project", "--home-project", "back", "../root", "example/root")
        home = self.configure("root", "--home-project", "project", "../project", "example/project")
        self.grant(project, "--permission", "back", "Read")
        self.grant(home, "--permission", "project", "Read")
        report = self.inventory(home)
        self.assertEqual(report["groups"]["conflict"], ["project/back"])


if __name__ == "__main__":
    unittest.main()
