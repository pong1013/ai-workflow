"""Exercise the published Fast stage mapping and the retained evidence CLI."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
MODEL = Path("fast-workflow/references/state-machine.json")


class FastVerification(unittest.TestCase):
    def test_join_and_resume_request_one_complete_check(self):
        model = json.loads((ROOT / "skills" / MODEL).read_text())
        policy = model["verificationPolicy"]
        self.assertEqual(policy["workers"], "focused-only")
        self.assertEqual(policy["completeOwner"], "controller")
        self.assertEqual(policy["completeStage"], "verification")
        stages = model["states"]
        self.assertLess(stages.index("parallel-work"), stages.index(policy["completeStage"]))
        self.assertLess(stages.index(policy["completeStage"]), stages.index("review"))

        helper = ROOT / "skills/fast-workflow" / policy["helper"]
        current = {
            "runId": "fast-73", "repository": "example/project", "scope": "fast",
            "command": "make verify", "inputsHash": "sha256:" + "a" * 64,
            "environmentHash": "sha256:" + "b" * 64,
        }
        with tempfile.TemporaryDirectory() as directory:
            snapshot = Path(directory) / "snapshot.json"

            def action(evidence):
                snapshot.write_text(json.dumps(dict(
                    current=current, evidence=evidence, trusted=evidence is not None,
                    release=False, changesetOnly=False,
                )))
                output = subprocess.check_output([sys.executable, "-B", str(helper), str(snapshot)])
                return json.loads(output)["action"]

            # Neither worker's focused pass can satisfy the joined verification stage.
            focused = dict(current, complete=False, outcome="pass")
            self.assertEqual(action(focused), "full")
            complete = dict(current, complete=True, outcome="pass")
            self.assertEqual(action(complete), "reuse")  # handoff
            self.assertEqual(action(json.loads(snapshot.read_text())["evidence"]), "reuse")  # resume
            current["inputsHash"] = "sha256:" + "c" * 64
            self.assertEqual(action(complete), "full")

    def test_staged_install_rejects_duplicate_execution_and_helper_substitution(self):
        with tempfile.TemporaryDirectory() as directory:
            skills = shutil.copytree(ROOT / "skills", Path(directory) / "skills")
            mapping = skills / MODEL
            original = mapping.read_text()

            def validate(expected):
                result = subprocess.run(
                    [sys.executable, "-B", str(ROOT / "scripts/validate_fast_workflow.py"), str(skills)],
                    text=True, capture_output=True,
                )
                self.assertEqual(result.returncode, expected, result.stderr)
                self.assertNotIn("Traceback", result.stderr)

            validate(0)
            for field, value in (("workers", "focused-and-complete"), ("completeOwner", "implementation"),
                                 ("completeStage", "parallel-work"), ("helper", "scripts/resolve_fast.py")):
                with self.subTest(field=field):
                    changed = json.loads(original)
                    changed["verificationPolicy"][field] = value
                    mapping.write_text(json.dumps(changed))
                    validate(1)


if __name__ == "__main__":
    unittest.main()
