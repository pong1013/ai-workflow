"""Run approved downstream jobs against temporary Git repositories and PR observations."""
import json
from pathlib import Path
import subprocess
import unittest

import downstream_plan_acceptance as planning

HELPER = Path("skills/ai-workflow/scripts/downstream_delivery.py")


class Delivery(unittest.TestCase):
    configure = planning.BatchPlan.configure
    cli = planning.BatchPlan.cli
    grant = planning.BatchPlan.grant
    snapshot = planning.BatchPlan.snapshot
    preview = planning.BatchPlan.preview
    commit = planning.BatchPlan.commit

    def setUp(self):
        planning.BatchPlan.setUp(self)
        self.grant(self.launch, "--network-domain", "github.com", "--network-domain", "api.github.com",
                   "--tool", "gh", "Allow", "--tool", "git", "Allow")
        self.pin = self.preview()["planHash"]
        self.batch = self.preview(dict(planHash=self.pin, reference="approved"))
        self.row, = self.batch["batch"]["repositories"]
        self.live = dict(repository="example/api", baseTip=self.row["tip"], branchTip=None,
                         pullRequest=None, verification=None, complete=True)

    def invoke(self, *options, valid=True):
        approved = self.folder / "batch.json"
        approved.write_text(json.dumps(self.batch))
        live = self.folder / "live.json"
        live.write_text(json.dumps({"api": self.live}))
        output = self.cli(self.product.source / HELPER, approved, live, "--plan-hash", self.pin,
                          *options, accepted=valid)
        return json.loads(output)["repositories"]["api"] if valid else None

    def test_launch_home_needs_own_approval_and_live_permissions(self):
        (self.launch / planning.REPAIR).unlink()
        self.commit(self.launch)
        self.assertIn(".", self.preview()["blocked"])
        self.selection["."] = self.selection["api"].copy()
        preview = self.preview()
        row, child = preview["batch"]["repositories"]
        self.assertEqual((row["selector"], child["selector"]), (".", "api"))
        self.assertEqual(row["route"], [])
        self.assertEqual([change["path"] for change in row["changes"]], [str(planning.REPAIR)])
        pin = preview["planHash"]
        approved = self.folder / "root-batch.json"
        approved.write_text(json.dumps(self.preview(dict(planHash=pin, reference="both"))))
        live = self.folder / "root-live.json"
        live.write_text(json.dumps({"api": self.live, ".": dict(self.live, repository="example/root",
                                                               baseTip=row["tip"])}))

        def step(*options):
            result = self.cli(self.product.source / HELPER, approved, live, "--plan-hash", pin, *options)
            return json.loads(result)["repositories"]["."]

        self.assertEqual(step()["action"], "create-branch")
        runtime = self.launch / ".agents/setup/home-permissions-runtime.json"
        original = runtime.read_bytes()
        runtime.unlink()
        self.assertEqual(step()["action"], "blocked")
        runtime.write_bytes(original)
        subprocess.run(step()["argv"], cwd=self.launch, check=True, capture_output=True)
        self.assertEqual(step("--apply-files", ".")["action"], "verify")
        self.assertEqual((self.launch / planning.REPAIR).read_bytes(), (planning.ROOT / planning.REPAIR).read_bytes())

    def test_local_branch_content_and_verification(self):
        def execute(argv):
            subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=a@example.invalid",
                            "-c", "commit.gpgsign=false", *argv[1:]], cwd=self.api, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

        execute(self.invoke()["argv"])
        self.assertEqual(self.invoke()["action"], "apply")
        self.assertEqual(self.invoke("--apply-files", "api")["action"], "verify")
        for change in self.row["changes"]:
            self.assertEqual((self.api / change["path"]).read_text(), change["content"])
        self.live["verification"] = dict(planHash=self.pin, repository=self.row["repository"],
                                         command=self.row["verification"], outcome="pass",
                                         evidence="fixture test log", reviewed=True)
        (self.api / planning.ACTION).chmod(0o755)
        self.assertEqual(self.invoke()["action"], "blocked")
        (self.api / planning.ACTION).chmod(0o644)
        execute(self.invoke()["argv"])
        execute(self.invoke()["argv"])
        self.assertEqual(self.invoke()["action"], "push")
        head = subprocess.check_output(["git", "-C", self.api, "rev-parse", "HEAD"], text=True).strip()
        self.live["branchTip"] = head
        self.assertEqual(self.invoke()["action"], "create-pr")
        pull = dict(repository="example/api", headRepository="example/api", base="main",
                    branch=self.row["branch"], tip=head, number=71, state="OPEN", draft=False,
                    title=self.row["title"], body=self.row["body"], checks="pending",
                    reviews="not-required", mergeable=True, method="squash")
        self.live["pullRequest"] = pull
        self.assertEqual(self.invoke()["action"], "wait-for-checks")
        pull["checks"] = "passed"
        self.assertEqual(self.invoke()["argv"][-2:], ["--match-head-commit", head])
        pull["headRepository"] = "other/api"
        self.assertEqual(self.invoke()["action"], "blocked")
        pull.update(headRepository="example/api", state="MERGED", mergeCommit="a" * 40,
                    resultVerified=True)
        self.assertEqual(self.invoke()["action"], "blocked")
        self.live.update(branchTip=None, baseTip="a" * 40)
        self.assertEqual(self.invoke()["action"], "complete")
        (self.api / planning.REPAIR).write_text("custom")
        self.assertEqual(self.invoke("--apply-files", "api")["action"], "blocked")
        self.assertEqual((self.api / planning.REPAIR).read_text(), "custom")

    def test_start_requires_exact_grant_and_clean_base(self):
        first = self.invoke()
        self.assertEqual(first["action"], "create-branch", first)
        self.assertEqual(first["argv"][-1], self.row["tip"])
        (self.api / "unrelated").write_text("not mine")
        self.assertEqual(self.invoke()["action"], "blocked")
        self.row["method"] = "merge"
        self.invoke(valid=False)


if __name__ == "__main__":
    unittest.main()
