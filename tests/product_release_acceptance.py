"""Drive the Final PR Gate and post-merge release CLI using read-only observations."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
from feature_delivery_acceptance import HELPER, MODEL, VALIDATOR, accept, instance, ready, repository_scope

PRODUCT = "pong1013/ai-workflow"
RELEASE = HELPER.with_name("product_release.py")
PLAN = dict(version="0.4.0", changelog="New delivery controls.",
            featureTree="c" * 40, preparedTree="d" * 40)


def product_gate(repo=PRODUCT):
    data = instance()
    scope = repository_scope(repo)
    scope["delivery"]["plan"]["productRelease"] = PLAN.copy()
    data["repositories"] = [scope]
    data["selectedRepositories"] = [repo]
    data["integration"]["revisions"] = [{k: scope[k] for k in data["integration"]["revisions"][0]}]
    accept(data)
    ready(scope)
    return data


class ProductRelease(unittest.TestCase):
    def invoke(self, data, cli=HELPER, valid=True):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "observation.json"
            path.write_text(json.dumps(data))
            result = subprocess.run([sys.executable, "-B", cli, path], capture_output=True, text=True)
            self.assertNotIn("Traceback", result.stderr)
            self.assertEqual(result.returncode == 0, valid, result.stderr + result.stdout)
            if valid:
                return json.loads(result.stdout)

    def approve(self, mode="manual"):
        data = product_gate()
        digest = self.invoke(data)["decisionHashes"][mode]
        data["decision"] = dict(mode=mode, reference="approved release and PR", batchHash=digest)
        return data

    def test_explicit_product_plan_is_bound_to_ready_batch(self):
        data = self.approve()
        self.assertEqual(self.invoke(data).get("releaseGrant"), dict(
            **PLAN, repository=PRODUCT, featureNumber=17, featureTip="b" * 40,
            batchHash=data["decision"]["batchHash"]))
        self.assertIsNone(self.invoke(product_gate()).get("releaseGrant"))
        self.assertIsNone(self.invoke(self.approve("defer")).get("releaseGrant"))
        self.invoke(product_gate("example/service"), valid=False)
        for key in PLAN:
            changed = copy.deepcopy(data)
            changed["repositories"][0]["delivery"]["plan"]["productRelease"][key] = PLAN[key][:-1] + "1"
            self.assertIsNone(self.invoke(changed).get("releaseGrant"))

    def test_missing_product_release_policy_blocks_activation(self):
        model = json.loads(MODEL.read_text())
        model.pop("productReleasePolicy", None)
        self.invoke(model, VALIDATOR, valid=False)

    def merged_feature(self):
        return dict(gate=self.approve(), feature=dict(repository=PRODUCT, number=17,
                    state="MERGED", tip="b"*40, base="main", mergeCommit="e"*40,
                    tree=PLAN["featureTree"]), releasePR=None, evidence=None,
                    publication=None, release=None)

    def merged_release(self):
        data = self.merged_feature()
        data["releasePR"] = dict(repository=PRODUCT, headRepository=PRODUCT, number=18,
            author="github-actions[bot]", branch="changeset-release/main", base="main",
            title="Release AI Workflow", tip="f"*40, tree=PLAN["preparedTree"],
            baseCommit="e"*40, state="MERGED", mergeCommit="1"*40, mergedTree=PLAN["preparedTree"],
            draft=False, checks="passed", reviews="approved", generatedFilesVerified=True,
            maintainerMerge=True)
        return data

    def test_auto_mode_requires_the_same_verified_merge_receipt(self):
        data = self.merged_feature()
        data["gate"] = self.approve("auto")
        delivery = data["gate"]["repositories"][0]["delivery"]
        remote = delivery["remote"]
        remote["merge"] = dict(repository=PRODUCT, number=17, tip="b"*40, checks="passed",
                               reviews="approved", mergeable=True, withinScope=True,
                               policy=delivery["plan"]["mergePolicy"])
        self.invoke(data, RELEASE, False)
        remote["pullRequest"]["state"] = "MERGED"
        remote["merge"].update(mergeCommit="a"*40, resultVerified=True,
                               batchHash=data["gate"]["decision"]["batchHash"])
        self.invoke(data, RELEASE, False)
        remote["merge"]["mergeCommit"] = data["feature"]["mergeCommit"]
        self.assertEqual(self.invoke(data, RELEASE)["action"], "wait-for-release-pr")

    def test_wait_for_verified_merge_then_advance_only_generated_pr(self):
        data = self.merged_feature()
        self.assertEqual(self.invoke(data, RELEASE)["action"], "wait-for-release-pr")
        data["feature"]["state"] = "OPEN"
        self.invoke(data, RELEASE, False)
        data = self.merged_release()
        pr = data["releasePR"]
        for key in ("mergedTree", "mergeCommit", "maintainerMerge"):
            del pr[key]
        pr.update(state="OPEN", draft=True)
        self.assertEqual(self.invoke(data, RELEASE)["action"], "mark-release-ready")
        pr.update(draft=False, checks="pending")
        self.assertEqual(self.invoke(data, RELEASE)["action"], "wait-for-release-checks")
        pr.update(checks="passed")
        result = self.invoke(data, RELEASE)
        self.assertEqual((result["action"], result["number"], result["tip"]),
                         ("merge-release-pr", 18, "f"*40))
        for key in ("base", "tree", "headRepository", "author", "branch", "baseCommit", "title"):
            changed = copy.deepcopy(data)
            changed["releasePR"][key] += "x"
            self.invoke(changed, RELEASE, False)

    def test_publication_requires_exact_fresh_candidate_and_stable_readback(self):
        data = self.merged_release()
        self.assertEqual(self.invoke(data, RELEASE)["action"], "verify-release")
        data["evidence"] = dict(commit="1"*40, freshVerification=True, reviewed=True,
                                commentId=None, evidenceHash="sha256:"+"7"*64)
        self.assertEqual(self.invoke(data, RELEASE)["action"], "post-release-evidence")
        data["evidence"]["commentId"] = 456
        self.assertEqual(self.invoke(data, RELEASE)["action"], "wait-for-publication")
        data["publication"] = dict(commit="1"*40, repository=PRODUCT, number=18, commentId=456,
                                   evidenceHash=data["evidence"]["evidenceHash"],
                                   status="success", workflow=".github/workflows/release.yml")
        self.assertEqual(self.invoke(data, RELEASE)["action"], "read-release")
        data["release"] = dict(repository=PRODUCT, commit="1"*40, tag="v0.4.0", releaseId=123,
                               stable=True, changelog=PLAN["changelog"])
        self.assertEqual(self.invoke(data, RELEASE)["action"], "release-verified")
        for section, key, wrong in (
            ("feature", "number", 999), ("feature", "tip", "0"*40),
            ("feature", "tree", "1"*40), ("releasePR", "mergedTree", "a"*40),
            ("releasePR", "maintainerMerge", False), ("releasePR", "checks", "failed"),
            ("evidence", "freshVerification", False), ("evidence", "commit", "2"*40),
            ("publication", "number", 18.0), ("publication", "status", "failure"), ("publication", "commentId", 123),
            ("release", "stable", False), ("release", "commit", "2"*40),
            ("release", "tag", "v0.4.1"), ("release", "changelog", "changed")):
            changed = copy.deepcopy(data)
            changed[section][key] = wrong
            self.invoke(changed, RELEASE, False)
        data["gate"]["decision"]["batchHash"] = "stale"
        self.invoke(data, RELEASE, False)


if __name__ == "__main__":
    unittest.main()
