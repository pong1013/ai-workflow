"""Public recovery and version routing checks in an isolated installation."""
import json
import subprocess
import unittest

import downstream_delivery_acceptance as delivery

SCRIPTS = delivery.HELPER.parent


class Recovery(unittest.TestCase):
    configure = delivery.Delivery.configure
    cli = delivery.Delivery.cli
    grant = delivery.Delivery.grant
    snapshot = delivery.Delivery.snapshot
    preview = delivery.Delivery.preview
    commit = delivery.Delivery.commit

    def setUp(self):
        delivery.Delivery.setUp(self)
        self.history = {"planHash": self.pin, "attempts": {"api": []}}

    def recover(self, *args, valid=True):
        paths = []
        for name, value in (("approved", self.batch), ("live", {"api": self.live}), ("history", self.history)):
            path = self.folder / (name + ".json")
            path.write_text(json.dumps(value))
            paths.append(path)
        raw = self.cli(self.product.source / SCRIPTS / "downstream_recovery.py",
                       *paths, "--plan-hash", self.pin, *args, accepted=valid)
        return json.loads(raw)["repositories"]["api"] if valid else None

    def failure(self, i):
        self.history["attempts"]["api"].append(
            dict(attempt=i, outcome="failed", evidence=f"failure-{i}", repairable=True))

    def test_retries_observe_live_step_and_never_reset_on_resume(self):
        for i in range(3):
            self.failure(i)
            result = self.recover()
            self.assertEqual(result["action"], "retry")
            self.assertEqual(result["attempt"], i + 1)
            self.assertEqual(result["step"]["action"], "create-branch")
        self.failure(3)
        self.assertEqual(self.recover()["action"], "retained")
        self.assertEqual(self.recover()["action"], "retained")
        self.failure(4)
        self.recover(valid=False)

    def test_failed_checks_retry_only_the_verified_run_within_budget(self):
        def execute():
            subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=a@example.invalid",
                            "-c", "commit.gpgsign=false", *self.recover()["argv"][1:]], cwd=self.api,
                           check=True, capture_output=True)

        execute()
        delivery.Delivery.invoke(self, "--apply-files", "api")
        self.live["verification"] = dict(planHash=self.pin, repository="example/api",
                                         command=self.row["verification"], outcome="pass",
                                         evidence="test log", reviewed=True)
        execute()
        execute()
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.api, text=True).strip()
        pull = dict(repository="example/api", headRepository="example/api", base="main",
                    branch=self.row["branch"], tip=head, number=71, state="OPEN", draft=False,
                    title=self.row["title"], body=self.row["body"], checks="failed",
                    reviews="approved", mergeable=True, method="squash")
        run = dict(repository="example/api", tip=head, number=71, id=123, evidence="failure-0")
        self.live.update(branchTip=head, pullRequest=pull, failedRun=run)
        self.assertEqual(self.recover()["action"], "failed-checks")
        self.failure(0)
        result = self.recover()
        self.assertEqual(result["action"], "retry")
        self.assertEqual(result["step"]["argv"],
                         ["gh", "run", "rerun", "123", "--repo", "example/api", "--failed"])
        for obj, key, bad in [(pull, "reviews", "changes-requested"), (pull, "draft", True),
                              (run, "tip", "a" * 40), (run, "repository", "other/api"),
                              (run, "number", 72), (run, "evidence", "wrong")]:
            old, obj[key] = obj[key], bad
            self.assertEqual(self.recover()["action"], "blocked")
            obj[key] = old
        pull["checks"] = "passed"
        self.assertEqual(self.recover()["step"]["action"], "merge")
        pull["checks"] = "failed"
        for i in range(1, 4):
            self.failure(i)
            run["evidence"] = f"failure-{i}"
        self.assertEqual(self.recover()["action"], "restore-review")

    def test_repository_version_isolation_for_both_controllers(self):
        self.failure(0)
        self.history["attempts"]["api"][0]["repairable"] = False
        self.recover("--save-bindings", self.product.home)
        for controller in ("ai-workflow", "fast-workflow"):
            command = (self.product.source / SCRIPTS / "run_version.py", "start",
                       "--codex-home", self.product.home, "--controller", controller)
            def start(repo):
                return json.loads(self.cli(*command, "--repository", repo))["workflowVersion"]
            self.assertEqual(start("example/api"), self.product.binding["workflowVersion"])
            self.assertEqual(start("example/other"), self.batch["batch"]["activation"]["active"])
            self.cli(*command, accepted=False)
            self.cli(*command, "--repository", "example/api", "--repository", "example/other",
                     accepted=False)

    def test_no_retry_after_permanent_failure_or_unknown_prerequisite(self):
        self.failure(0)
        self.history["attempts"]["api"][0]["repairable"] = False
        self.failure(1)
        self.recover(valid=False)
        self.selection["api"]["requires"] = ["absent"]
        self.assertFalse(self.preview()["batch"]["repositories"])

    def test_restore_only_the_pinned_target_after_exhausted_verification(self):
        subprocess.run(self.recover()["argv"], cwd=self.api, check=True, capture_output=True)
        self.assertEqual(delivery.Delivery.invoke(self, "--apply-files", "api")["action"], "verify")
        self.live["verification"] = dict(planHash=self.pin, repository=self.row["repository"],
                                          command=self.row["verification"], outcome="fail",
                                          evidence="failed test")
        self.failure(0)
        self.live["verification"]["repository"] = "example/other"
        self.assertEqual(self.recover()["action"], "blocked")
        self.live["verification"]["repository"] = self.row["repository"]
        self.assertEqual(self.recover()["action"], "repair")
        for i in range(1, 4):
            self.failure(i)
        self.assertEqual(self.recover()["action"], "restore")
        self.assertEqual(self.recover("--restore-files", "api")["action"], "return-to-base")
        self.assertEqual(subprocess.check_output(["git", "status", "--porcelain"], cwd=self.api), b"")
        subprocess.run(["git", "switch", "main"], cwd=self.api, check=True, capture_output=True)
        self.live["verification"] = None
        self.assertEqual(self.recover()["action"], "retained")

    def test_readback_on_base_and_traceable_rollback(self):
        def execute(*args):
            return subprocess.check_output(["git", "-c", "user.name=Fixture",
                                            "-c", "user.email=test@example.invalid",
                                            "-c", "commit.gpgsign=false", *args], cwd=self.api,
                                           stderr=subprocess.PIPE, text=True).strip()

        pins = self.product.home / "workflow-versions/repository-bindings.json"
        pins.write_text(json.dumps({"example/api": self.product.older}))
        self.pin = self.preview()["planHash"]
        self.batch = self.preview(dict(planHash=self.pin, reference="approved with older pin"))
        self.history["planHash"] = self.pin
        self.failure(0)
        self.history["attempts"]["api"][0]["repairable"] = False
        self.assertEqual(self.recover("--save-bindings", self.product.home)["action"], "retained")
        self.history["attempts"]["api"].clear()  # Simulate a separate approved remediation.
        execute(*self.recover()["argv"][1:])
        delivery.Delivery.invoke(self, "--apply-files", "api")
        self.live["verification"] = dict(planHash=self.pin, repository=self.row["repository"],
                                         command=self.row["verification"], outcome="pass",
                                         evidence="test log", reviewed=True)
        execute(*self.recover()["argv"][1:])
        execute(*self.recover()["argv"][1:])
        head = execute("rev-parse", "HEAD")
        execute("switch", "main")
        execute("merge", "--ff-only", head)
        self.live.update(baseTip=head, pullRequest=dict(
            repository="example/api", headRepository="example/api", base="main",
            branch=self.row["branch"], tip=head, number=71, state="MERGED", draft=False,
            title=self.row["title"], body=self.row["body"], checks="passed",
            reviews="approved", method="squash", resultVerified=True, mergeCommit=head))
        self.assertEqual(self.recover("--save-bindings", self.product.home)["action"], "complete")
        run = self.cli(self.product.source / SCRIPTS / "run_version.py", "start",
                       "--codex-home", self.product.home, "--controller", "ai-workflow")
        self.assertEqual(json.loads(run)["workflowVersion"], self.batch["batch"]["activation"]["active"])
        self.live["postMerge"] = dict(commit=head, outcome="failed", evidence="deployment")
        result = self.recover()
        self.assertEqual(result["action"], "rollback-pr")
        self.assertEqual(result["originalPR"], "example/api#71")
        self.assertEqual(result["restoreFrom"], self.row["tip"])
        self.assertEqual(execute("rev-parse", "HEAD"), head)
        self.live["pullRequest"]["headRepository"] = "unknown/repo"
        self.assertEqual(self.recover()["action"], "blocked")
        self.live["pullRequest"]["headRepository"] = "example/api"
        execute("revert", "--no-edit", head)
        self.live["baseTip"] = execute("rev-parse", "HEAD")
        self.live["rollback"] = dict(repository="example/api", number=72, base="main",
                                     originalPR=71, originalCommit=head, mergeCommit=self.live["baseTip"],
                                     approved=True, verified=True, state="MERGED", evidence="restore PR 72")
        self.assertEqual(self.recover("--save-bindings", self.product.home)["action"], "retained")
        self.assertEqual(json.loads(pins.read_bytes())["example/api"], self.product.older)
        self.live["rollback"]["originalPR"] = 99
        self.assertEqual(self.recover()["action"], "blocked")


if __name__ == "__main__":
    unittest.main()
