"""Acceptance tests for maintainer-owned product Changeset proposals."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/changeset_release.py"


class ChangesetAcceptance(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.scratch = Path(self.temp.name)
        self.product = self.scratch / "ai-workflow"
        self.product.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "user.name", "Fixture")
        self.git("remote", "add", "origin", "https://github.com/pong1013/ai-workflow.git")
        self.write_json("package.json", {"name": "ai-workflow", "version": "0.2.0", "private": True})
        self.write_json(".codex-plugin/plugin.json", {"name": "ai-workflow", "version": "0.2.0"})
        self.write_json(".changeset/config.json", {"commit": False, "access": "restricted", "baseBranch": "main", "privatePackages": {"version": True, "tag": False}})
        self.write("CHANGELOG.md", "# Changelog\n\n## 0.2.0\n\nExisting release.\n")
        self.write("skills/ai-workflow/SKILL.md", "Old workflow instructions.\n")
        self.git("add", ".")
        self.git("commit", "-qm", "Fixture baseline")
        self.base = self.git("rev-parse", "HEAD")
        self.write("skills/ai-workflow/SKILL.md", "Improved setup notification.\n")
        self.draft = self.scratch / "reviewed-draft.json"

    def write(self, relative, content):
        path = self.product / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def write_json(self, relative, data):
        self.write(relative, json.dumps(data, indent=2) + "\n")

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.product), *args], text=True
        ).strip()

    def reviewed_draft(self, **overrides):
        data = {
            "name": "gentle-tiger",
            "feature": True,
            "breaking": False,
            "summary": "Adds setup notifications visible to Workflow users.",
            "compatibility": "Existing settings remain supported.",
            "migration": "None required.",
            "actions": "No action needed.",
        }
        data.update(overrides)
        self.draft.write_text(json.dumps(data), encoding="utf-8")

    def call(self, *args, expected=True):
        proc = subprocess.run(
            ["python3", "-B", str(SCRIPT), str(self.product), "--base", self.base,
             "--draft-file", str(self.draft), *args],
            capture_output=True, text=True,
        )
        if expected:
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            return json.loads(proc.stdout)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return proc

    def snapshot(self):
        files = {
            p.relative_to(self.product).as_posix(): p.read_bytes()
            for p in self.product.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(self.product).parts
        }
        return files, self.git("status", "--porcelain"), self.git("show-ref"), self.git("remote", "-v")

    def test_product_drafting_precedes_integrated_review(self):
        controller = (ROOT / "skills/ai-workflow/SKILL.md").read_text()
        draft = controller.index("(references/release-management.md)")
        self.assertLess(draft, controller.index("enter `configuration-reconciliation`"))
        self.assertIn("scripts/changeset_release.py", controller[:draft + 500])

    def test_preview_recommends_minor_without_writing_or_releasing(self):
        self.reviewed_draft()
        before = self.snapshot()
        result = self.call()
        self.assertEqual(result["recommendation"], "minor")
        self.assertIn("Adds setup notifications visible to Workflow users.", result["changeset"])
        self.assertIn("Existing settings remain supported.", result["changeset"])
        self.assertIn("None required.", result["changeset"])
        self.assertIn("No action needed.", result["changeset"])
        self.assertEqual(before, self.snapshot())


    def test_product_uses_pinned_changesets_for_its_private_package(self):
        package = json.loads((ROOT / "package.json").read_text())
        plugin = json.loads((ROOT / ".codex-plugin/plugin.json").read_text())
        config = json.loads((ROOT / ".changeset/config.json").read_text())
        lock = json.loads((ROOT / "package-lock.json").read_text())
        self.assertEqual((package["name"], package["version"]), ("ai-workflow", plugin["version"]))
        self.assertTrue(package["private"])
        pin = package["devDependencies"]["@changesets/cli"]
        self.assertRegex(pin, r"^\d+\.\d+\.\d+$")
        self.assertEqual(lock["packages"][""]["devDependencies"]["@changesets/cli"], pin)
        self.assertEqual(lock["packages"]["node_modules/@changesets/cli"]["version"], pin)
        self.assertFalse(config["commit"])
        self.assertTrue(config["privatePackages"]["version"])
        self.assertFalse(config["privatePackages"]["tag"])
        self.assertTrue((ROOT / "CHANGELOG.md").is_file())

    def test_patch_major_recommendation_and_maintainer_override(self):
        before = self.snapshot()
        for flags, expected in [
            ({"feature": False}, "patch"),
            ({"feature": False, "breaking": True}, "major"),
            ({"feature": True, "breaking": True}, "major"),
            ({"feature": True, "bump": "patch"}, "minor"),
        ]:
            with self.subTest(flags=flags):
                self.reviewed_draft(**flags)
                plan = self.call()
                self.assertEqual(plan["recommendation"], expected)
                chosen = flags.get("bump", expected)
                self.assertEqual(plan["bump"], chosen)
                self.assertTrue(plan["changeset"].startswith(f'---\n"ai-workflow": {chosen}\n---\n'))
                if flags.get("breaking"):
                    self.assertIn("## Breaking Changes\n\nYes", plan["changeset"])
                self.assertEqual(before, self.snapshot())

    def test_apply_only_approved_draft_and_multiple_features_accumulate(self):
        before, _, refs, remote = self.snapshot()
        for name, summary in [("gentle-tiger", "Feature one."), ("swift-otter", "Feature two.")]:
            self.reviewed_draft(name=name, summary=summary)
            plan = self.call()
            self.call("--apply", expected=False)
            self.call("--apply", "--plan-hash", "wrong-token", expected=False)
            self.assertFalse((self.product / plan["path"]).exists())
            result = self.call("--apply", "--plan-hash", plan["planHash"])
            self.assertEqual(result["status"], "applied")
            self.assertEqual((self.product / plan["path"]).read_text(), plan["changeset"])
        after, _, after_refs, after_remote = self.snapshot()
        self.assertEqual(set(after) - set(before), {".changeset/gentle-tiger.md", ".changeset/swift-otter.md"})
        self.assertEqual({name: after[name] for name in before}, before)
        self.assertEqual(refs, after_refs)
        self.assertEqual(remote, after_remote)

    def test_draft_or_feature_diff_drift_rejected_without_any_write(self):
        self.reviewed_draft()
        original_plan = self.call()
        self.reviewed_draft(summary="A new unreviewed description.")
        before = self.snapshot()
        self.call("--apply", "--plan-hash", original_plan["planHash"], expected=False)
        self.assertEqual(before, self.snapshot())
        self.reviewed_draft()
        self.write("skills/ai-workflow/SKILL.md", "A different unreviewed implementation.\n")
        before = self.snapshot()
        self.call("--apply", "--plan-hash", original_plan["planHash"], expected=False)
        self.assertEqual(before, self.snapshot())

    def test_existing_draft_cannot_be_overwritten(self):
        self.reviewed_draft()
        plan = self.call()
        self.call("--apply", "--plan-hash", plan["planHash"])
        self.reviewed_draft(summary="Replacement content.")
        before = self.snapshot()
        self.call(expected=False)
        self.assertEqual(before, self.snapshot())

    def test_nonproduct_and_inconsistent_metadata_rejected_without_changes(self):
        self.reviewed_draft()
        self.git("remote", "set-url", "origin", "https://github.com/example/service.git")
        before = self.snapshot()
        self.call(expected=False)
        self.assertEqual(before, self.snapshot())
        self.git("remote", "set-url", "origin", "https://github.com/pong1013/ai-workflow.git")
        self.write_json("package.json", {"name": "ai-workflow", "version": "0.9.0", "private": True})
        before = self.snapshot()
        self.call(expected=False)
        self.assertEqual(before, self.snapshot())

    def test_incomplete_reviewable_text_and_empty_feature_diff_rejected(self):
        self.reviewed_draft(migration="")
        before = self.snapshot()
        self.call(expected=False)
        self.assertEqual(before, self.snapshot())
        self.reviewed_draft()
        self.write("skills/ai-workflow/SKILL.md", "Old workflow instructions.\n")
        before = self.snapshot()
        self.call(expected=False)
        self.assertEqual(before, self.snapshot())


if __name__ == "__main__":
    unittest.main()
