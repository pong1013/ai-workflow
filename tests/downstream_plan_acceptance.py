"""Exercise verified release-to-Home batch previews through the public CLI."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

import multi_repository_acceptance as fixtures
import product_activation_acceptance as activation
from home_inventory_acceptance import ACTION, REPAIR, ROOT

HELPER = Path("skills/ai-workflow/scripts/downstream_plan.py")


class BatchPlan(unittest.TestCase):
    cli = fixtures.MultiRepositoryAcceptance.cli
    configure = fixtures.MultiRepositoryAcceptance.configure
    grant = fixtures.MultiRepositoryAcceptance.grant
    snapshot = fixtures.MultiRepositoryAcceptance.snapshot

    def setUp(self):
        class Product(activation.ProductActivation):
            def revision(self, version):
                if version == "0.3.0":
                    (self.source / REPAIR).write_text("# retained helper\n")
                    super().revision("0.2.0")
                    paths = ("--source", self.source, "--codex-home", self.home)
                    plan = self.cli(activation.INSTALL, *paths)
                    self.cli(activation.INSTALL, *paths, "--apply", "--plan-hash", plan["planHash"])
                    self.older = self.cli(activation.BIND, "start", "--codex-home", self.home,
                                          "--controller", "ai-workflow")["workflowVersion"]
                    (self.source / REPAIR).write_text("# old trusted helper\n")
                if version == "0.4.0":
                    shutil.copyfile(ROOT / REPAIR, self.source / REPAIR)
                    (self.source / ACTION).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT / ACTION, self.source / ACTION)
                return super().revision(version)
        self.product = Product()
        self.addCleanup(self.product.doCleanups)
        self.product.setUp()
        self.folder = self.product.home.parent
        self.product.activate("--apply", "--plan-hash", self.product.activate()["planHash"])
        fixtures.MultiRepositoryAcceptance.profile_for_guard(self)
        self.api = self.configure("api", native_policy=True)
        self.launch = self.configure("root", "--home-project", "api", "../api", "example/api", native_policy=True)
        for path in (ACTION, REPAIR):
            (self.launch / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, self.launch / path)
        self.grant(self.launch, "--permission", "api", "Full")
        self.selection = {"api": dict(branch="update/workflow", base="main", method="squash",
                                      dependencyReview="reviewed linked checkouts and Home")}
        self.commit(self.api)

    def commit(self, root):
        for args in (("add", "."), ("-c", "user.name=Fixture", "-c", "user.email=a@example.invalid",
                                    "-c", "commit.gpgsign=false", "commit", "-qm", "fixture"),
                     ("branch", "-M", "main")):
            subprocess.run(["git", "-C", root, *args], check=True)

    def preview(self, approval=None, valid=True):
        selection = self.folder / "selection.json"
        selection.write_text(json.dumps(self.selection))
        options = []
        if approval:
            path = self.folder / "approval.json"
            path.write_text(json.dumps(approval))
            options = ["--approval", path]
        before = self.snapshot()
        output = self.cli(self.product.source / HELPER, self.launch,
                          "--observation", self.product.observation, "--codex-home", self.product.home,
                          "--selection", selection, *options, accepted=valid)
        self.assertEqual(before, self.snapshot())
        return json.loads(output) if valid else None

    def test_exact_plan_and_one_approval(self):
        result = self.preview()
        self.assertEqual(result["action"], "approval-required")
        repo, = result["batch"]["repositories"]
        self.assertEqual(repo["repository"], "example/api")
        self.assertEqual([change["path"] for change in repo["changes"]], [str(ACTION), str(REPAIR)])
        self.assertIn("+name: Audit merged issue scope", repo["changes"][0]["diff"])
        approval = dict(reference="approve batch", planHash=result["planHash"])
        self.assertEqual(self.preview(approval)["action"], "approved")
        self.selection["api"]["method"] = "rebase"
        self.preview(approval, valid=False)

    def test_upgrade_known_assets_and_tracker_without_touching_custom_rules(self):
        tracker = self.api / "docs/agents/issue-tracker.md"
        old = ("- A pull request may contain closing references for the parent and tickets; "
               "they take effect only after merge. `$ai-workflow` never merges or directly closes them.")
        line = next(x for x in (ROOT / "docs/agents/issue-tracker.md").read_text().splitlines() if x.startswith("- Legacy draft"))
        tracker.write_text(tracker.read_text() + "\n## AI Workflow conventions\n" + old + "\nCustom policy.\n")
        (self.api / REPAIR).parent.mkdir(parents=True)
        (self.api / REPAIR).write_text("# old trusted helper\n")
        self.commit(self.api)
        repo, = self.preview()["batch"]["repositories"]
        rows = {x["path"]: x for x in repo["changes"]}
        self.assertEqual(rows[str(REPAIR)]["content"], (ROOT / REPAIR).read_text())
        self.assertEqual(rows["docs/agents/issue-tracker.md"]["content"],
                         tracker.read_text().replace(old, line))
        (self.api / REPAIR).write_text("custom content")
        self.commit(self.api)
        result = self.preview()
        self.assertEqual(result["action"], "no-pr")
        self.assertIn("api", result["blocked"])

    def test_verified_older_pin_supersedes_global_previous(self):
        pins = self.product.home / "workflow-versions/repository-bindings.json"
        pins.write_text(json.dumps({"example/api": self.product.older}))
        asset = self.api / REPAIR
        asset.parent.mkdir(parents=True)
        asset.write_text("# retained helper\n")
        self.commit(self.api)
        result = self.preview()
        self.assertFalse(result["blocked"])
        row, = result["batch"]["repositories"]
        self.assertEqual(row["previousVersion"], self.product.older)
        self.assertEqual(row["previousVersion"]["version"], "0.2.0")
        self.assertEqual(result["batch"]["activation"]["previous"]["version"], "0.3.0")
        self.assertEqual(result["batch"]["activation"]["active"]["version"], "0.4.0")
        self.assertEqual(next(x["content"] for x in row["changes"] if x["path"] == str(REPAIR)),
                         (ROOT / REPAIR).read_text())
        asset.write_text("# old trusted helper\n")
        self.commit(self.api)
        self.assertIn("api", self.preview()["blocked"])

    def test_legacy_contract_requires_reviewed_drafts_and_preserves_rules(self):
        self.api = self.configure("legacy")
        self.launch = self.configure("other", "--home-project", "api", "../legacy", "example/legacy", native_policy=True)
        for path in (ACTION, REPAIR):
            (self.launch / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, self.launch / path)
        self.grant(self.launch, "--permission", "api", "Full")
        (self.api / "Makefile").write_text("verify:\n\t@true\n")
        self.commit(self.api)
        self.assertIn("api", self.preview()["blocked"])
        contract = ".agents/project-contract.md"
        agents = self.folder / "reviewed.md"
        review = self.folder / "dispositions.json"
        lines = (self.api / contract).read_text().splitlines()
        records = {f"{contract}:{n}": dict(original=line, target="AGENTS.md", excerpt=line,
                                           reason="Retain policy")
                   for n, line in enumerate(lines, 1) if line.startswith("- ") and line != "- Status: complete"}
        agents.write_text((self.api / "AGENTS.md").read_text() + "\nFor focused tests run `tests/run.sh`.\n" +
                          "\n".join(row["excerpt"] for row in records.values()) + "\n")
        review.write_text(json.dumps(records))
        self.selection["api"].update(agentsFile=str(agents), reviewFile=str(review))
        result = self.preview()
        self.assertFalse(result["blocked"], result["blocked"])
        repo, = result["batch"]["repositories"]
        rows = {x["path"]: x for x in repo["changes"]}
        self.assertIsNone(rows[contract]["content"])
        self.assertEqual(rows["AGENTS.md"]["content"], agents.read_text())
        self.assertEqual(repo["verification"], "make verify")

    def test_skills_only_and_changed_source(self):
        for path in (ACTION, REPAIR):
            (self.api / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, self.api / path)
        self.commit(self.api)
        self.selection.clear()
        result = self.preview()
        self.assertEqual(result["action"], "no-pr")
        self.assertIsNone(result["planHash"])
        self.assertEqual(result["groups"]["compatible"], [".", "api"])
        (self.product.source / ACTION).write_text("changed after release")
        self.preview(valid=False)

    def test_model_requires_batch_planner(self):
        model = json.loads((ROOT / "skills/ai-workflow/references/state-machine.json").read_bytes())
        model.pop("downstreamPlanPolicy", None)
        changed = self.folder / "changed.json"
        changed.write_text(json.dumps(model))
        self.cli(ROOT / "scripts/validate_state_machine.py", changed, accepted=False)

    def test_unrecognized_operations_cannot_be_silently_ignored(self):
        self.selection["api"]["pushForce"] = True
        self.assertIn("api", self.preview()["blocked"])


if __name__ == "__main__":
    unittest.main()
