"""Drive the Full Workflow stage contract with instrumented verification commands."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CONTROLLER = ROOT / "skills/ai-workflow"
MODEL = CONTROLLER / "references/state-machine.json"


class FullVerification(unittest.TestCase):
    def test_five_tickets_defer_complete_verification_and_review(self):
        model = json.loads(MODEL.read_text())
        self.assertEqual(model["stageSkills"]["ticket-quality"], ["tdd"])
        self.assertEqual(model["stageSkills"]["feature-review"], ["code-review"])
        policy = model["qualityPolicy"]["verification"]
        self.assertEqual(policy["ticketAcceptance"], "independent-quality")
        self.assertEqual(policy["ticket"], "focused-only")
        self.assertEqual(policy["completeStage"], "feature-review")
        self.assertEqual(policy["reviewStage"], "feature-review")
        transitions = {(edge["from"], edge["event"]): edge["to"] for edge in model["transitions"]}
        helper = CONTROLLER / model["verificationEvidence"]["helper"]

        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            (repo / "Makefile").write_text("focused verify:\n\t@echo $@ >> calls\n")
            current = {
                "runId": "full-74", "repository": "example/project", "scope": "feature",
                "command": "make verify", "inputsHash": "sha256:" + "a" * 64,
                "environmentHash": "sha256:" + "b" * 64,
            }
            evidence = None
            reviews = []
            stage = "ticket-work"

            def advance(event):
                nonlocal stage, evidence
                stage = transitions[stage, event]
                if stage == "ticket-quality":
                    subprocess.run(["make", "focused"], cwd=repo, check=True)
                    evidence = dict(current, outcome="pass", complete=False)
                if stage == policy["completeStage"] or stage == "delivery":
                    request = dict(current=current, evidence=evidence, trusted=True,
                                   release=False, changesetOnly=False)
                    snapshot = repo / "snapshot.json"
                    snapshot.write_text(json.dumps(request))
                    result = subprocess.check_output([sys.executable, "-B", str(helper), str(snapshot)])
                    action = json.loads(result)["action"]
                    if action == "full":
                        subprocess.run(["make", "verify"], cwd=repo, check=True)
                        evidence = dict(current, outcome="pass", complete=True)
                    else:
                        self.assertEqual(action, "reuse")
                if "code-review" in model["stageSkills"].get(stage, []):
                    self.assertTrue(evidence["complete"])
                    reviews.append(stage)

            for index in range(5):
                advance("workers-joined")
                advance("ticket-quality-passed")
                advance("ticket-committed-more-ready" if index < 4 else "ticket-committed-all-done")
            self.assertEqual(stage, "configuration-reconciliation")
            self.assertEqual((repo / "calls").read_text().splitlines(), ["focused"] * 5)
            self.assertEqual(reviews, [])
            advance("configuration-reconciled")
            advance("feature-review-passed")
            self.assertEqual(reviews, ["feature-review"])
            self.assertEqual((repo / "calls").read_text().splitlines(), ["focused"] * 5 + ["verify"])

    def test_validator_rejects_duplicate_or_missing_gates(self):
        validator = ROOT / "scripts/validate_state_machine.py"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "model.json"
            for section, key, value in (
                ("stageSkills", "ticket-quality", ["tdd", "code-review"]),
                ("stageSkills", "feature-review", []),
                ("verification", "ticket", "complete"),
                ("verification", "ticketAcceptance", "self-approved"),
                ("verification", "completeStage", "ticket-quality"),
                ("verification", "reviewStage", "ticket-quality"),
            ):
                with self.subTest(key=key):
                    model = json.loads(MODEL.read_text())
                    target = model if section == "stageSkills" else model["qualityPolicy"]
                    target[section][key] = value
                    path.write_text(json.dumps(model))
                    result = subprocess.run([sys.executable, "-B", str(validator), str(path)],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 1, result.stdout)
                    self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
