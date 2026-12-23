"""Exercise the shared verification decision CLI with fresh and resumed snapshots."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


HELPER = Path(__file__).resolve().parents[1] / "skills/ai-workflow/scripts/verification_evidence.py"


def snapshot():
    current = {
        "runId": "workflow-70",
        "repository": "pong1013/ai-workflow",
        "scope": "feature",
        "command": "make verify",
        "inputsHash": "sha256:" + "a" * 64,
        "environmentHash": "sha256:" + "b" * 64,
    }
    return {
        "current": current,
        "evidence": dict(current, outcome="pass", complete=True),
        "trusted": True,
        "release": False,
        "changesetOnly": False,
    }


class EvidenceAcceptance(unittest.TestCase):
    def decision(self, data):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "snapshot.json"
            original = data if isinstance(data, str) else json.dumps(data)
            path.write_text(original)
            result = subprocess.run([sys.executable, "-B", str(HELPER), str(path)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(path.read_text(), original)
            return json.loads(result.stdout)["action"]

    def test_same_run_can_reuse_revalidated_checkpoint_after_restart(self):
        data = snapshot()
        self.assertEqual(self.decision(data), "reuse")
        resumed = json.loads(json.dumps(data))
        self.assertEqual(self.decision(resumed), "reuse")
        resumed["trusted"] = False
        self.assertEqual(self.decision(resumed), "full")

    def test_every_verification_input_is_bound(self):
        for field, value in {
            "runId": "workflow-71",
            "repository": "someone/another-project",
            "scope": "ticket",
            "command": "make test",
            "inputsHash": "sha256:" + "c" * 64,
            "environmentHash": "sha256:" + "d" * 64,
        }.items():
            with self.subTest(field=field):
                data = snapshot()
                data["current"][field] = value
                self.assertEqual(self.decision(data), "full")

    def test_missing_failed_or_partial_results_never_count_as_complete(self):
        for patch in ({"complete": False}, {"complete": 1}, {"outcome": "fail"},
                      {"outcome": "unknown"}, {"unverified": True}):
            with self.subTest(patch=patch):
                data = snapshot()
                data["evidence"].update(patch)
                self.assertEqual(self.decision(data), "full")
        for field in snapshot():
            with self.subTest(missing=field):
                data = snapshot()
                del data[field]
                self.assertEqual(self.decision(data), "full")

    def test_equal_but_malformed_inputs_fail_closed(self):
        for field, value in (("inputsHash", "unknown"), ("environmentHash", None),
                             ("runId", " "), ("command", "")):
            with self.subTest(field=field):
                data = snapshot()
                data["current"][field] = data["evidence"][field] = value
                self.assertEqual(self.decision(data), "full")
        for patch in ({"trusted": 1}, {"changesetOnly": "false"}, {"release": 0}):
            with self.subTest(patch=patch):
                self.assertEqual(self.decision(dict(snapshot(), **patch)), "full")

    def test_ambiguous_or_truncated_snapshot_is_unusable(self):
        valid = json.dumps(snapshot())
        self.assertEqual(self.decision(valid[:-1]), "full")
        self.assertEqual(self.decision('{"trusted": false, ' + valid[1:]), "full")

    def test_changeset_preview_preserves_only_valid_evidence(self):
        data = dict(snapshot(), changesetOnly=True)
        self.assertEqual(self.decision(data), "preview")
        data["evidence"] = None
        self.assertEqual(self.decision(data), "full-and-preview")

    def test_release_always_verifies_fresh(self):
        for notes in (True, False):
            self.assertEqual(self.decision(dict(snapshot(), release=True, changesetOnly=notes)), "full")


if __name__ == "__main__":
    unittest.main()
