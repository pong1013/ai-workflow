#!/usr/bin/env python3
"""Exercise version binding through both controllers using disposable managed installs."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
from version_installation_acceptance import (
    command, fixture_commit, overlay_skill_candidate, snapshot, unpack_head,
)

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "scripts/install_workflow.py"
RUN_VERSION = ROOT / "skills/ai-workflow/scripts/run_version.py"
CONTROLLERS = ("ai-workflow", "fast-workflow")


class RunVersionAcceptance(unittest.TestCase):
    @classmethod
    def release(cls, destination, version, marker):
        unpack_head(destination)
        overlay_skill_candidate(destination)
        manifest = destination / ".codex-plugin/plugin.json"
        metadata = json.loads(manifest.read_text())
        metadata["version"] = version
        manifest.write_text(json.dumps(metadata, indent=2) + "\n")
        method = destination / "skills/tdd/SKILL.md"
        method.write_text(method.read_text() + "\n" + marker + "\n")
        return fixture_commit(destination)

    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="workflow-run-release-fixtures-")
        cls.addClassCleanup(scratch.cleanup)
        cls.root = Path(scratch.name)
        cls.previous = cls.root / "previous"
        cls.previous_ref = cls.release(cls.previous, "0.3.0", "Earlier method fixture.")
        cls.updated = cls.root / "updated"
        cls.updated_ref = cls.release(cls.updated, "0.4.0", "Current method fixture.")
        cls.unsupported = cls.root / "unsupported-history"
        unpack_head(cls.unsupported)
        overlay_skill_candidate(cls.unsupported)
        for controller in CONTROLLERS:
            model = cls.unsupported / "skills" / controller / "references/state-machine.json"
            content = json.loads(model.read_text())
            content.pop("runVersionPolicy", None)
            model.write_text(json.dumps(content, indent=2) + "\n")
        cls.unsupported_ref = fixture_commit(cls.unsupported)

    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="workflow-run-home-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.home = self.root / "codex"
        self.home.mkdir()
        self.checkpoint = self.root / "checkpoint.json"

    def install(self, source):
        base = (sys.executable, "-B", str(INSTALLER), "--codex-home", str(self.home),
                "--source", str(source))
        preview = json.loads(command(*base).stdout)
        self.assertEqual(preview["status"], "ready")
        applied = json.loads(command(*base, "--apply", "--plan-hash",
                                     preview["planHash"]).stdout)
        self.assertEqual(applied["status"], "activated")
        return {key: applied[key] for key in ("version", "sourceCommit", "packageId")}

    def run_version(self, mode, controller, *, checkpoint=None, binding=None, success=True, script=RUN_VERSION):
        arguments = [sys.executable, "-B", str(script), mode, "--codex-home",
                     str(self.home), "--controller", controller]
        if checkpoint is not None:
            arguments.extend(["--checkpoint", str(checkpoint)])
        if binding is not None:
            arguments.extend(["--binding-json", json.dumps(binding)])
        result = command(*arguments, success=success)
        return json.loads(result.stdout) if success else result

    def assert_selection(self, output, controller, pin, source):
        self.assertEqual(output["workflowVersion"], pin)
        self.assertEqual(output["controller"], controller)
        package = self.home / "workflow-versions/versions" / pin["packageId"]
        self.assertEqual(Path(output["packageRoot"]), package)
        self.assertEqual(Path(output["skillsRoot"]), package / "skills")
        self.assertEqual(Path(output["controllerSkill"]), package / "skills" / controller / "SKILL.md")
        self.assertEqual(snapshot(package / "skills"), snapshot(source / "skills"))

    def test_both_controllers_start_from_current_complete_retained_package(self):
        pin = self.install(self.previous)
        self.assertEqual(pin["version"], "0.3.0")
        self.assertEqual(pin["sourceCommit"], self.previous_ref)
        before = snapshot(self.root)
        for controller in CONTROLLERS:
            with self.subTest(controller=controller):
                output = self.run_version("start", controller)
                self.assert_selection(output, controller, pin, self.previous)
        self.assertEqual(snapshot(self.root), before, "Run binding must be read-only")


    def write_checkpoint(self, controller, pin=None, state="paused"):
        data = {
            "controller": controller,
            "state": state,
            "repository": "example/project",
            "branch": "feature/approved",
            "worktree": "/example/old",
            "approvalReferences": {"workspace": "historical-only"},
        }
        if pin is not None:
            data["workflowVersion"] = pin
        self.checkpoint.write_text(json.dumps(data))
        return data

    def test_old_active_and_paused_runs_keep_old_complete_version_after_update(self):
        previous = self.install(self.previous)
        updated = self.install(self.updated)
        self.assertEqual(updated["version"], "0.4.0")
        self.assertEqual(updated["sourceCommit"], self.updated_ref)
        self.assertNotEqual(previous["packageId"], updated["packageId"])
        for controller in CONTROLLERS:
            for state in ("ticket-work", "paused"):
                with self.subTest(controller=controller, state=state):
                    self.write_checkpoint(controller, previous, state)
                    before = snapshot(self.root)
                    output = self.run_version("resolve", controller, checkpoint=self.checkpoint)
                    self.assert_selection(output, controller, previous, self.previous)
                    self.assertEqual(snapshot(self.root), before)
            self.assert_selection(self.run_version("start", controller), controller,
                                  updated, self.updated)

    def test_pre_checkpoint_active_run_preserves_original_binding_without_writes(self):
        previous = self.install(self.previous)
        selections = {
            controller: self.run_version("start", controller)
            for controller in CONTROLLERS
        }
        self.install(self.updated)
        before = snapshot(self.root)
        for controller, binding in selections.items():
            with self.subTest(controller=controller):
                output = self.run_version(
                    "resolve", controller, binding=binding,
                    script=Path(binding["packageRoot"]) / "skills/ai-workflow/scripts/run_version.py",
                )
                self.assert_selection(output, controller, previous, self.previous)
        self.assertEqual(snapshot(self.root), before)
        self.assertFalse(self.checkpoint.exists())

    def test_missing_or_unknown_historical_version_never_falls_back_to_current(self):
        current = self.install(self.updated)
        unknown = dict(current, packageId="f" * 64)
        for pin in (None, {}, unknown, dict(current, version="0.1.0"),
                    dict(current, sourceCommit="0" * 40)):
            with self.subTest(pin=pin):
                self.write_checkpoint("ai-workflow", pin)
                before = snapshot(self.root)
                failed = self.run_version("resolve", "ai-workflow",
                                          checkpoint=self.checkpoint, success=False)
                self.assertIn("blocked", failed.stderr)
                self.assertEqual(snapshot(self.root), before)

    def test_mismatched_controller_checkpoint_cannot_rebind_historical_run(self):
        current = self.install(self.updated)
        self.write_checkpoint("ai-workflow", current)
        before = snapshot(self.root)
        self.run_version("resolve", "fast-workflow", checkpoint=self.checkpoint,
                         success=False)
        self.assertEqual(snapshot(self.root), before)

    def test_historical_pin_never_repairs_missing_or_tampered_retained_resources(self):
        previous = self.install(self.previous)
        self.install(self.updated)
        self.write_checkpoint("fast-workflow", previous)
        package = self.home / "workflow-versions/versions" / previous["packageId"]
        for relative in ("skills/ai-workflow/references/harness.md",
                         "skills/tdd/SKILL.md",
                         "skills/fast-workflow/references/state-machine.json",
                         "skills/ai-workflow/scripts/run_version.py"):
            with self.subTest(resource=relative):
                path = package / relative
                data = path.read_bytes()
                try:
                    if relative.endswith("SKILL.md"):
                        path.write_bytes(data + b"\nTampered resource.\n")
                    else:
                        path.unlink()
                    before = snapshot(self.root)
                    self.run_version("resolve", "fast-workflow",
                                     checkpoint=self.checkpoint, success=False)
                    self.assertEqual(snapshot(self.root), before)
                finally:
                    path.write_bytes(data)

    def test_version_binding_does_not_restore_historical_approval(self):
        previous = self.install(self.previous)
        self.install(self.updated)
        self.write_checkpoint("ai-workflow", previous)
        before = snapshot(self.root)
        output = self.run_version("resolve", "ai-workflow", checkpoint=self.checkpoint)
        self.assert_selection(output, "ai-workflow", previous, self.previous)
        serialized = json.dumps(output)
        self.assertNotIn("historical-only", serialized)
        self.assertNotIn("/example/old", serialized)
        self.assertNotIn("feature/approved", serialized)
        self.assertNotIn("approvalReferences", output)
        self.assertEqual(snapshot(self.root), before)

    def test_new_run_rejects_unmanaged_or_drifted_current_installation(self):
        before = snapshot(self.root)
        self.run_version("start", "fast-workflow", success=False)
        self.assertEqual(snapshot(self.root), before)
        self.install(self.updated)
        live = self.home / "skills/tdd/SKILL.md"
        live.write_text("Locally customized method.")
        before = snapshot(self.root)
        self.run_version("start", "fast-workflow", success=False)
        self.assertEqual(snapshot(self.root), before)

    def test_retained_package_without_version_protocol_cannot_resume(self):
        old = self.install(self.unsupported)
        self.install(self.updated)
        self.write_checkpoint("fast-workflow", old)
        before = snapshot(self.root)
        self.run_version("resolve", "fast-workflow", checkpoint=self.checkpoint,
                         success=False)
        self.assertEqual(snapshot(self.root), before)

if __name__ == "__main__":
    unittest.main(verbosity=2)
