"""Drive same-session activation with a disposable tagged source and USER home."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
import product_release_acceptance as release

ROOT = Path(__file__).resolve().parents[1]
ACTIVATE = release.RELEASE.with_name("product_activation.py")
INSTALL = ROOT / "scripts/install_workflow.py"
BIND = ACTIVATE.with_name("run_version.py")


class ProductActivation(unittest.TestCase):
    def cli(self, *args, valid=True):
        result = subprocess.run([sys.executable, "-B", *args], text=True, capture_output=True)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode == 0, valid, result.stdout + result.stderr)
        if valid:
            return json.loads(result.stdout)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", self.source, *args], text=True).strip()

    def revision(self, version):
        path = self.source / ".codex-plugin/plugin.json"
        path.write_text(json.dumps(dict(json.loads(path.read_bytes()), version=version)))
        self.git("add", ".")
        self.git("-c", "user.email=local@example.invalid", "-c", "user.name=Fixture",
                 "-c", "commit.gpgsign=false", "commit", "-qm", version)
        return self.git("rev-parse", "HEAD")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.home = root / "home"
        self.source = root / "source"
        self.observation = root / "observation.json"
        self.home.mkdir()
        for name in ("skills", ".codex-plugin"):
            shutil.copytree(ROOT / name, self.source / name, ignore=shutil.ignore_patterns("__pycache__"))
        self.git("init", "-q")
        self.git("remote", "add", "origin", "https://github.com/pong1013/ai-workflow.git")
        self.revision("0.3.0")
        self.paths = ["--source", self.source, "--codex-home", self.home]
        plan = self.cli(INSTALL, *self.paths)
        self.cli(INSTALL, *self.paths, "--apply", "--plan-hash", plan["planHash"])
        self.binding = self.cli(BIND, "start", "--controller", "ai-workflow", "--codex-home", self.home)
        (self.source / "CHANGELOG.md").write_text("# AI Workflow\n\n## 0.4.0\n\nNew delivery controls.\n")
        commit = self.revision("0.4.0")
        self.git("tag", "v0.4.0")
        tree = self.git("rev-parse", "HEAD^{tree}")
        self.data = release.ProductRelease().merged_release()
        self.plan = self.data["gate"]["repositories"][0]["delivery"]["plan"]["productRelease"]
        self.plan.update(preparedTree=tree, localActivation=dict(
            codexHome=str(self.home), previous=self.binding["workflowVersion"]))
        self.data["releasePR"].update(mergeCommit=commit, mergedTree=tree, tree=tree)
        self.data["evidence"] = dict(commit=commit, freshVerification=True, reviewed=True,
                                     commentId=456, evidenceHash="sha256:" + "7"*64)
        self.data["publication"] = dict(commit=commit, repository=release.PRODUCT, number=18,
                                       commentId=456, evidenceHash=self.data["evidence"]["evidenceHash"],
                                       status="success", workflow=".github/workflows/release.yml")
        self.data["release"] = dict(repository=release.PRODUCT, commit=commit, tag="v0.4.0",
                                   releaseId=123, stable=True, changelog=self.plan["changelog"])
        gate = self.data["gate"]
        gate.pop("decision")
        gate["decision"] = dict(mode="manual", reference="approve exact release and activation",
                                batchHash=release.ProductRelease().invoke(gate)["decisionHashes"]["manual"])

    def activate(self, *args, valid=True):
        self.observation.write_text(json.dumps(self.data))
        return self.cli(ACTIVATE, self.observation, *self.paths, *args, valid=valid)

    def test_activate_once_and_resolve_original_run(self):
        preview = self.activate()
        self.assertEqual(preview["action"], "activate")
        result = self.activate("--apply", "--plan-hash", preview["planHash"])
        self.assertEqual(result["action"], "activation-verified")
        self.assertEqual(result["active"]["version"], "0.4.0")
        self.assertEqual(self.activate(), result)
        binding = {k: self.binding[k] for k in ("workflowVersion", "controller")}
        original = self.cli(BIND, "resolve", "--controller", "ai-workflow", "--codex-home",
                            self.home, "--binding-json", json.dumps(binding))
        self.assertEqual(original["workflowVersion"], self.binding["workflowVersion"])


    def test_reject_stale_grant_or_local_changes_before_update(self):
        preview = self.activate()
        apply = ("--apply", "--plan-hash", preview["planHash"])
        self.activate("--apply", "--plan-hash", "stale", valid=False)
        self.data["release"]["releaseId"] += 1
        self.activate(*apply, valid=False)
        self.data["release"]["releaseId"] -= 1
        local = self.plan.pop("localActivation")
        self.activate(*apply, valid=False)
        self.plan["localActivation"] = local
        self.git("tag", "-f", "v0.4.0", "HEAD~")
        self.activate(*apply, valid=False)
        self.git("tag", "-f", "v0.4.0", "HEAD")
        self.git("remote", "set-url", "origin", "https://github.com/example/other.git")
        self.activate(*apply, valid=False)
        self.git("remote", "set-url", "origin", "https://github.com/pong1013/ai-workflow.git")
        custom = self.home / "skills/ai-workflow/SKILL.md"
        custom.write_text("local customization")
        self.activate(*apply, valid=False)
        self.assertEqual(custom.read_text(), "local customization")

    def test_activation_selects_product_even_when_another_scope_is_first(self):
        gate = self.data["gate"]
        other = release.repository_scope("example/no-change", changed=False)
        gate["repositories"].insert(0, other)
        gate["selectedRepositories"].insert(0, other["repository"])
        gate["integration"]["revisions"].insert(
            0, {key: other[key] for key in gate["integration"]["revisions"][0]})
        release.accept(gate)
        decision = gate.pop("decision")
        decision["batchHash"] = release.ProductRelease().invoke(gate)["decisionHashes"]["manual"]
        gate["decision"] = decision
        self.assertEqual(self.activate()["action"], "activate")

    def test_registered_activation_helper_is_required(self):
        model = json.loads(release.MODEL.read_bytes())
        model.pop("productActivationPolicy", None)
        release.ProductRelease().invoke(model, release.VALIDATOR, valid=False)


if __name__ == "__main__":
    unittest.main()
