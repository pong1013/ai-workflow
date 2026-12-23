"""Validate both workflow routes and the new engineering Skill's provenance."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "skills/ai-workflow/references/state-machine.json"
FAST_MODEL = ROOT / "skills/fast-workflow/references/state-machine.json"
VALIDATOR = ROOT / "scripts/validate_state_machine.py"
NEW_PIN = "0cf239c83ccd814b53e8d526dd7bef0e9a49aca3"


class ImplementSpecAcceptance(unittest.TestCase):
    def assert_model_valid(self, model, *, accepted):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.json"
            path.write_text(json.dumps(model))
            result = subprocess.run(
                [sys.executable, str(VALIDATOR), str(path)],
                capture_output=True,
                text=True,
            )
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode, 0 if accepted else 1, result.stderr)

    def test_full_uses_implement_spec_and_direct_tdd_while_fast_uses_implement(self):
        model = json.loads(MODEL.read_text())
        self.assertEqual(model["stageSkills"]["ticket-work"], ["implement-spec", "tdd"])
        self.assertEqual(model["stageSkills"]["ticket-quality"], ["tdd"])
        self.assertEqual(model["stageSkills"]["feature-review"], ["code-review"])
        self.assertEqual(
            json.loads(FAST_MODEL.read_text())["stageSkills"]["implementation"],
            ["implement", "tdd"],
        )
        self.assert_model_valid(model, accepted=True)

        for mapping in (["implement", "tdd"], ["implement-spec", "implement", "tdd"],
                        ["implement-spec"]):
            with self.subTest(mapping=mapping):
                model["stageSkills"]["ticket-work"] = mapping
                self.assert_model_valid(model, accepted=False)

    def test_full_work_cannot_gain_commit_or_delivery_authority(self):
        original = MODEL.read_text()
        for operation in ("stage-ticket", "commit-ticket", "push-feature-branch",
                          "create-pull-request", "create-ticket-sub-issues"):
            with self.subTest(operation=operation):
                model = json.loads(original)
                effect = next(
                    item for item in model["externalOperations"]
                    if item["operation"] == operation
                )
                effect["state"] = "ticket-work"
                effect["authorizedBy"] = "approved-work-scope"
                self.assert_model_valid(model, accepted=False)

    def test_new_skill_cites_pinned_source_and_has_explicit_only_metadata(self):
        skill = ROOT / "skills/implement-spec"
        metadata = yaml.safe_load((skill / "agents/openai.yaml").read_text())
        self.assertIs(metadata["policy"]["allow_implicit_invocation"], False)
        self.assertIn(NEW_PIN, (skill / "UPSTREAM.md").read_text())
        self.assertIn(NEW_PIN, (ROOT / "UPSTREAM.md").read_text())
        self.assertIn("Copyright (c) 2026 Matt Pocock", (skill / "LICENSE").read_text())
        self.assertIn("implement-spec", (ROOT / "THIRD_PARTY_NOTICES.md").read_text())


if __name__ == "__main__":
    unittest.main()
