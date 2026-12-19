"""Exercise the shipped fast-workflow mapping through its public validator."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "scripts/validate_fast_workflow.py"


class FastWorkflowAcceptance(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.skills = shutil.copytree(ROOT / "skills", self.root / "skills")

    def validate(self, root, *, accepted):
        result = subprocess.run(
            [sys.executable, str(VALIDATOR), str(root)], capture_output=True, text=True
        )
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode, 0 if accepted else 1, result.stderr)

    def test_execution_plan_boundaries(self):
        mapping = self.skills / "fast-workflow/references/state-machine.json"
        original = mapping.read_text()
        self.validate(self.root, accepted=True)
        for section, field, value in (
            ("stageSkills", "grill", ["grilling"]),
            ("stageSkills", "implementation", ["tdd"]),
            ("stageSkills", "review", []),
            ("constraints", "writableRepositories", 2),
            ("constraints", "beforeApproval", "workspace"),
            ("constraints", "approval", "implicit"),
            ("constraints", "parallelWorkers", ["implementation"]),
            ("constraints", "commitRequires", ["approved-plan", "verified-diff"]),
            ("constraints", "commitLimit", 2),
            ("effects", "commit", "worker"),
            ("effects", "issues", True),
            ("effects", "push", True),
            ("effects", "pullRequest", True),
            ("retryPolicy", "maximumAutomaticRetries", 4),
            ("retryPolicy", "noProgress", "retry"),
            ("retryPolicy", "counter", "reset-on-resume"),
            ("retryPolicy", "resume", "trust-checkpoint"),
            ("retryPolicy", "helper", "different.py"),
        ):
            with self.subTest(field=field):
                model = json.loads(original)
                model[section][field] = value
                mapping.write_text(json.dumps(model))
                self.validate(self.root, accepted=False)

        model = json.loads(original)
        model["states"].remove("execution-plan-gate")
        mapping.write_text(json.dumps(model))
        self.validate(self.root, accepted=False)

    def test_staged_install_requires_shared_and_transitive_dependencies(self):
        self.validate(self.skills, accepted=True)
        for dependency in (
            "ai-workflow/references/harness.md",
            "ai-workflow/references/preflight.md",
            "ai-workflow/references/checkpoints.md",
            "ai-workflow/scripts/retry_state.py",
            "setup-matt-pocock-skills/scripts/resolve_project.py",
            "domain-modeling/SKILL.md",
            "grilling/SKILL.md",
        ):
            with self.subTest(dependency=dependency):
                path = self.skills / dependency
                missing = path.rename(self.root / "missing")
                try:
                    self.validate(self.skills, accepted=False)
                finally:
                    missing.rename(path)


if __name__ == "__main__":
    unittest.main()
