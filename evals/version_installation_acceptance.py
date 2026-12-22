#!/usr/bin/env python3
"""Exercise the version bootstrap in disposable, commit-pinned installations."""
from __future__ import annotations

import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "scripts/install_workflow.py"
OLD_SKILLS = (
    "ai-workflow", "code-review", "domain-modeling", "fast-workflow",
    "grill-with-docs", "grilling", "implement", "implement-spec",
    "setup-home-repo-permissions", "setup-matt-pocock-skills", "tdd",
    "to-spec", "to-tickets",
)
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}


def command(*args, cwd=None, success=True):
    result = subprocess.run(args, cwd=cwd, env=ENV, capture_output=True, text=True)
    if success and result.returncode != 0:
        raise AssertionError(result.stdout + result.stderr)
    if not success and result.returncode == 0:
        raise AssertionError("Expected failure: " + result.stdout)
    return result


def snapshot(root):
    if not root.exists():
        return None
    entries = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            entries[relative] = ("link", os.readlink(path))
        elif path.is_dir():
            entries[relative] = ("directory",)
        elif path.is_file():
            entries[relative] = (
                "file", stat.S_IMODE(path.stat().st_mode),
                hashlib.sha256(path.read_bytes()).hexdigest(),
            )
    return entries


def fixture_commit(path):
    command("git", "init", "-q", str(path))
    command("git", "add", "-A", cwd=path)
    command("git", "-c", "user.name=Disposable Fixture",
            "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgSign=false",
            "commit", "-qm", "fixture release", cwd=path)
    return command("git", "rev-parse", "HEAD", cwd=path).stdout.strip()


def unpack_head(destination):
    destination.mkdir()
    archive = subprocess.run(
        ["git", "-C", str(ROOT), "archive", "HEAD"],
        capture_output=True, check=True,
    )
    subprocess.run(["tar", "-xf", "-", "-C", str(destination)],
                   input=archive.stdout, check=True)


def overlay_skill_candidate(destination):
    """Include exact candidate Skill changes in a managed release fixture."""
    candidates = set(command(
        "git", "-C", str(ROOT), "diff", "--name-only", "HEAD", "--", "skills"
    ).stdout.splitlines())
    candidates.update(command(
        "git", "-C", str(ROOT), "ls-files", "--others", "--exclude-standard",
        "--", "skills"
    ).stdout.splitlines())
    for relative in sorted(candidates):
        source, target = ROOT / relative, destination / relative
        if source.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        elif target.is_file():
            target.unlink()


class VersionInstallationAcceptance(unittest.TestCase):
    @classmethod
    def release_fixture(cls, destination, version, marker, *, legacy=False):
        unpack_head(destination)
        if legacy:
            for path in (destination / "skills").iterdir():
                if path.name not in OLD_SKILLS:
                    shutil.rmtree(path)
            # A flat legacy install has no version manager available to it.
            for relative in ("skills/ai-workflow/scripts/workflow_version.py",
                             "skills/ai-workflow/references/version-lifecycle.md"):
                (destination / relative).unlink(missing_ok=True)
        else:
            overlay_skill_candidate(destination)
            for relative in ("scripts/install_workflow.py", "README.md"):
                candidate = ROOT / relative
                if candidate.is_file():
                    target = destination / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(candidate, target)
        manifest = destination / ".codex-plugin/plugin.json"
        contents = json.loads(manifest.read_text())
        contents["version"] = version
        manifest.write_text(json.dumps(contents, indent=2) + "\n")
        version_marker = destination / "skills/tdd/SKILL.md"
        version_marker.write_text(version_marker.read_text() + "\n" + marker + "\n")
        return fixture_commit(destination)

    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="workflow-version-acceptance-")
        cls.addClassCleanup(scratch.cleanup)
        cls.root = Path(scratch.name)
        cls.old = cls.root / "legacy"
        cls.old_ref = cls.release_fixture(cls.old, "0.2.0", "Flat legacy fixture.", legacy=True)
        cls.previous = cls.root / "previous"
        cls.previous_ref = cls.release_fixture(cls.previous, "0.3.0", "Previously managed fixture.")
        cls.new = cls.root / "new"
        cls.new_ref = cls.release_fixture(cls.new, "0.4.0", "New managed fixture.")

    def setUp(self):
        home = tempfile.TemporaryDirectory(prefix="workflow-test-home-")
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        self.skills = self.home / "skills"
        self.current = self.home / "workflow-versions/current.json"
        self.unrelated = self.skills / "my-custom-skill"
        self.unrelated.mkdir(parents=True)
        (self.unrelated / "SKILL.md").write_text("User-owned skill\n")
        self.custom_bytes = snapshot(self.unrelated)

    def installer(self, *args, success=True):
        result = command(sys.executable, "-B", str(INSTALLER), "--codex-home",
                         str(self.home), *map(str, args), success=success)
        if success:
            return json.loads(result.stdout)
        return result

    def preview(self, source=None, legacy=None):
        args = ["--source", source or self.new]
        if legacy is not None:
            args.extend(["--legacy-source", legacy])
        return self.installer(*args)

    def apply(self, preview, source=None, legacy=None, success=True):
        args = ["--source", source or self.new, "--apply", "--plan-hash", preview["planHash"]]
        if legacy is not None:
            args.extend(["--legacy-source", legacy])
        return self.installer(*args, success=success)

    def assert_activated(self, source, version, commit):
        expected_skills = {p.name for p in (source / "skills").iterdir()}
        self.assertEqual(set(p.name for p in self.skills.iterdir()),
                         expected_skills | {self.unrelated.name})
        for name in expected_skills:
            self.assertEqual(snapshot(source / "skills" / name),
                             snapshot(self.skills / name), name)
        self.assertEqual(snapshot(self.unrelated), self.custom_bytes)
        self.assertTrue(self.current.is_file())
        reported = self.installer("--status")
        self.assertEqual(reported["status"], "active")
        self.assertEqual(reported["version"], version)
        self.assertEqual(reported["sourceCommit"], commit)

    def install_legacy(self):
        for name in OLD_SKILLS:
            shutil.copytree(self.old / "skills" / name, self.skills / name)

    def test_fresh_install_requires_exact_preview_and_activates_one_complete_version(self):
        before = snapshot(self.home)
        preview = self.preview()
        self.assertEqual(snapshot(self.home), before, "Preview must be read-only")
        self.assertEqual(preview["status"], "ready")
        self.assertEqual(preview["incoming"]["version"], "0.4.0")
        self.assertEqual(preview["incoming"]["sourceCommit"], self.new_ref)
        applied = self.apply(preview)
        self.assertEqual(applied["status"], "activated")
        self.assertEqual(applied["version"], "0.4.0")
        self.assertEqual(applied["sourceCommit"], self.new_ref)
        self.assertTrue(applied["restartRequired"])
        self.assert_activated(self.new, "0.4.0", self.new_ref)

    def test_unmanaged_commit_install_can_be_adopted_with_verified_backup(self):
        self.install_legacy()
        before = snapshot(self.home)
        self.assertEqual(self.installer("--status")["status"], "unmanaged")
        refused = self.installer("--source", self.new, success=False)
        self.assertEqual(json.loads(refused.stdout)["status"], "blocked")
        self.assertEqual(snapshot(self.home), before)

        preview = self.preview(legacy=self.old)
        self.assertEqual(preview["status"], "ready")
        self.assertEqual(preview["previous"]["sourceCommit"], self.old_ref)
        self.assertEqual(snapshot(self.home), before)
        applied = self.apply(preview, legacy=self.old)
        self.assert_activated(self.new, "0.4.0", self.new_ref)
        backup = Path(applied["backup"])
        self.assertTrue(backup.resolve().is_relative_to(self.home.resolve()))
        for name in OLD_SKILLS:
            self.assertEqual(snapshot(backup / name),
                             snapshot(self.old / "skills" / name), name)
        self.assertFalse((backup / self.unrelated.name).exists())

    def test_customized_workflow_collision_cannot_be_overwritten(self):
        self.install_legacy()
        (self.skills / "tdd/SKILL.md").write_text("Custom workflow contents")
        before = snapshot(self.home)
        refused = self.installer("--source", self.new, "--legacy-source",
                                 self.old, success=False)
        self.assertEqual(json.loads(refused.stdout)["status"], "blocked")
        self.assertIn("tdd", refused.stdout)
        self.assertEqual(snapshot(self.home), before)

    def test_approved_preview_cannot_apply_after_installed_inventory_changes(self):
        preview = self.preview()
        (self.skills / "tdd").mkdir()
        (self.skills / "tdd/SKILL.md").write_text("Concurrent user change")
        before = snapshot(self.home)
        self.apply(preview, success=False)
        self.assertEqual(snapshot(self.home), before)

    def test_incomplete_commit_rejected_before_existing_installation_changes(self):
        self.install_legacy()
        for missing in ("skills/ai-workflow/references/harness.md",
                        "skills/setup-home-repo-permissions/scripts/runtime_permissions.py",
                        "skills/setup-matt-pocock-skills/scripts/discover_project_policy.py",
                        "skills/ai-workflow/agents/openai.yaml"):
            with self.subTest(missing=missing):
                incomplete = self.root / ("incomplete-" + Path(missing).stem)
                unpack_head(incomplete)
                overlay_skill_candidate(incomplete)
                (incomplete / missing).unlink()
                fixture_commit(incomplete)
                before = snapshot(self.home)
                refused = self.installer("--source", incomplete, "--legacy-source",
                                         self.old, success=False)
                self.assertIn(Path(missing).name, refused.stderr)
                self.assertEqual(snapshot(self.home), before)

    def test_invalid_release_version_is_rejected_before_any_existing_skill_changes(self):
        self.install_legacy()
        invalid = self.root / "invalid-version"
        unpack_head(invalid)
        manifest = invalid / ".codex-plugin/plugin.json"
        contents = json.loads(manifest.read_text())
        contents["version"] = "not-a-version"
        manifest.write_text(json.dumps(contents) + "\n")
        fixture_commit(invalid)
        before = snapshot(self.home)
        self.installer("--source", invalid, "--legacy-source", self.old, success=False)
        self.assertEqual(snapshot(self.home), before)

    def test_failed_backup_restores_every_preexisting_skill_without_activation(self):
        self.install_legacy()
        before = snapshot(self.skills)
        sys.path.insert(0, str(ROOT / "skills/ai-workflow/scripts"))
        self.addCleanup(sys.path.remove, str(ROOT / "skills/ai-workflow/scripts"))
        module = importlib.import_module("workflow_version")
        preview = self.preview(legacy=self.old)
        replace = os.replace
        triggered = False

        def fail_second_backup(source, target):
            nonlocal triggered
            if "backups" in Path(target).parts and Path(source).name == "code-review":
                triggered = True
                raise OSError("fixture disk rejected backup")
            return replace(source, target)

        with mock.patch.object(module.os, "replace", side_effect=fail_second_backup):
            with self.assertRaisesRegex(module.InstallationError, "prior Workflow restored"):
                module.apply_install(self.new, self.home, preview["planHash"], self.old)
        self.assertTrue(triggered, "Failure must occur during backup of an existing Skill")
        self.assertEqual(snapshot(self.skills), before)
        self.assertFalse(self.current.exists())
        self.assertEqual(self.installer("--status")["status"], "unmanaged")

    def test_managed_upgrade_restores_current_version_on_promotion_or_verification_failure(self):
        self.apply(self.preview(self.previous), self.previous)
        before = snapshot(self.skills)
        previous_manifest = self.current.read_bytes()
        sys.path.insert(0, str(ROOT / "skills/ai-workflow/scripts"))
        self.addCleanup(sys.path.remove, str(ROOT / "skills/ai-workflow/scripts"))
        module = importlib.import_module("workflow_version")
        replace = os.replace
        destination = (self.skills / "code-review").resolve()

        for failure in ("promotion", "verification"):
            with self.subTest(failure=failure):
                preview = self.preview()
                triggered = False

                def fault(source, target):
                    nonlocal triggered
                    if not triggered and Path(target).resolve() == destination:
                        triggered = True
                        if failure == "promotion":
                            raise OSError("fixture disk rejected skill promotion")
                        replace(source, target)
                        (Path(target) / "SKILL.md").write_text("Corrupted after promotion")
                        return
                    return replace(source, target)

                with mock.patch.object(module.os, "replace", side_effect=fault):
                    with self.assertRaisesRegex(module.InstallationError, "prior Workflow restored"):
                        module.apply_install(self.new, self.home, preview["planHash"])
                self.assertTrue(triggered)
                self.assertEqual(snapshot(self.skills), before)
                self.assertEqual(self.current.read_bytes(), previous_manifest)
                self.assert_activated(self.previous, "0.3.0", self.previous_ref)

    def test_managed_version_upgrade_preserves_prior_backup_and_is_idempotent(self):
        self.apply(self.preview(self.previous), self.previous)
        previous_manifest = self.current.read_bytes()
        applied = self.apply(self.preview())
        self.assert_activated(self.new, "0.4.0", self.new_ref)
        backup = Path(applied["backup"])
        self.assertEqual(json.loads((backup / "current.json").read_text()),
                         json.loads(previous_manifest))
        for name in self.installer("--status")["skills"]:
            self.assertEqual(snapshot(backup / name),
                             snapshot(self.previous / "skills" / name), name)
        before = snapshot(self.home)
        same = self.apply(self.preview())
        self.assertFalse(same["restartRequired"])
        self.assertEqual(snapshot(self.home), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
