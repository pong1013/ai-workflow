"""Test E2E accounting and fixture isolation without running a real Session."""

import importlib.util
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "evals/home_permissions_e2e.py"


def load_harness():
    spec = importlib.util.spec_from_file_location("home_permissions_e2e_quality", HARNESS)
    module = importlib.util.module_from_spec(spec)
    # The module may define typed fixture records; register it as a normal import.
    sys.modules[spec.name] = module
    sys.path.insert(0, str(HARNESS.parent))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.pop(0)
    return module


class HomePermissionsE2EAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.harness = load_harness()

    def cases(self):
        return [{"id": f"E2E-{index:02d}", "description": description, "observations": []}
                for index, description in enumerate(self.harness.DESCRIPTIONS, 1)]

    @staticmethod
    def evidence(status, layer="composed-local-guard"):
        return {"layer": layer, "status": status, "check": "synthetic check", "detail": "fixture evidence"}

    def test_full_delivery_fixtures_require_approval(self):
        fresh, prior = self.harness.delivery_fixtures("a" * 40)
        with tempfile.TemporaryDirectory() as folder:
            for name, request in (("fresh", fresh), ("prior-draft", prior)):
                with self.subTest(name=name):
                    path = Path(folder) / f"{name}.json"
                    path.write_text(json.dumps(request))
                    result = subprocess.run(
                        [sys.executable, "-B", ROOT / "skills/ai-workflow/scripts/draft_delivery.py", path],
                        capture_output=True, text=True,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout)["action"], "approval-required")

    def test_scenario_status_preserves_failed_blocked_limited_and_live_pending(self):
        for observations, expected in (
            ([], "blocked"),
            ([self.evidence("passed")], "passed"),
            ([self.evidence("failed"), self.evidence("passed")], "failed"),
            ([self.evidence("blocked", "actual-command-sandbox")], "blocked"),
            ([self.evidence("passed"), self.evidence("blocked", "actual-command-sandbox")], "partial"),
            ([self.evidence("pending", "live-conversation")], "blocked"),
            ([self.evidence("passed"), self.evidence("pending", "live-conversation")], "partial"),
            ([self.evidence("limited", "actual-command-sandbox")], "limited"),
            ([self.evidence("limited", "actual-command-sandbox"), self.evidence("passed")], "limited"),
            ([self.evidence("limited", "actual-command-sandbox"), self.evidence("pending", "remote-operation")], "partial"),
        ):
            with self.subTest(observations=observations):
                self.assertEqual(self.harness.scenario_status(observations), expected)

    def complete_cases(self):
        cases = self.cases()
        for number in range(1, 21):
            for layer in sorted(self.harness.REQUIRED_LAYERS[number]):
                self.harness.observation(cases, number, layer, "passed", "fixture", "synthetic")
        for case in cases:
            case["status"] = self.harness.scenario_status(case["observations"])
        return cases

    def test_report_accounts_for_every_exact_id_and_strict_mode_cannot_pass_pending_layers(self):
        cases = self.complete_cases()
        self.assertEqual([case["id"] for case in cases], [f"E2E-{number:02d}" for number in range(1, 21)])
        required = {
            "actual-command-sandbox": {1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 15, 16, 17, 19, 20},
            "composed-local-guard": {2, 5, 6, 7, 8, 9, 10, 12, 13, 14, 16, 17, 18, 19},
            "live-conversation": {6, 7, 8, 11, 15, 18, 19},
            "remote-operation": {8, 18},
            "actual-session-scripted-provider": {11},
        }
        for layer, expected in required.items():
            actual = {number for number, layers in self.harness.REQUIRED_LAYERS.items() if layer in layers}
            self.assertEqual(actual, expected)
        for case in cases:
            case["status"] = self.harness.scenario_status(case["observations"])
        self.assertEqual(self.harness.summarize(cases), {"passed": 20})
        self.assertEqual(self.harness.exit_status(cases, require_live=True), 0)
        self.harness.observation(cases, 8, "remote-operation", "pending", "remote", "not attempted")
        self.harness.observation(cases, 18, "live-conversation", "pending", "dialogue", "not observed")
        self.harness.observation(cases, 16, "actual-command-sandbox", "limited", "exception", "actual host limit")
        for case in cases:
            case["status"] = self.harness.scenario_status(case["observations"])
        self.assertEqual(self.harness.summarize(cases), {"passed": 17, "partial": 2, "limited": 1})
        self.assertEqual(self.harness.exit_status(cases, require_live=False), 0)
        self.assertEqual(self.harness.exit_status(cases, require_live=True), 2)
        self.assertEqual(self.harness.exit_status(cases, require_live=False, source_unchanged=False), 1)
        blocked = copy.deepcopy(cases)
        blocked[0]["observations"] = [self.evidence("blocked", "actual-command-sandbox")]
        blocked[0]["status"] = "blocked"
        self.assertEqual(self.harness.exit_status(blocked, require_live=False), 2)
        self.harness.observation(cases, 5, "actual-command-sandbox", "failed", "branch", "unexpected success")
        cases[4]["status"] = self.harness.scenario_status(cases[4]["observations"])
        self.assertEqual(self.harness.exit_status(cases, require_live=False), 1)
        self.assertEqual(self.harness.exit_status(cases, require_live=True), 1)

    def test_invalid_observation_number_layer_status_and_false_complete_manifest_rejected(self):
        cases = self.cases()
        for number, layer, status in ((0, "composed-local-guard", "passed"),
                                      (21, "composed-local-guard", "passed"),
                                      (1, "unknown", "passed"),
                                      (1, "composed-local-guard", "unknown")):
            with self.subTest(number=number, layer=layer, status=status):
                with self.assertRaises(ValueError):
                    self.harness.observation(cases, number, layer, status, "check", "detail")
        self.assertTrue(all(not case["observations"] for case in cases))
        cases = self.complete_cases()
        composed_only = copy.deepcopy(cases)
        for case in composed_only:
            case["observations"] = [self.evidence("passed")]
        duplicate = copy.deepcopy(cases)
        duplicate[-1]["id"] = duplicate[0]["id"]
        forged = copy.deepcopy(cases)
        forged[5]["observations"].append(self.evidence("pending", "live-conversation"))
        for invalid in ([], cases[:-1], duplicate, forged, composed_only):
            with self.subTest(length=len(invalid)):
                with self.assertRaises(ValueError):
                    self.harness.summarize(invalid)
                self.assertNotEqual(self.harness.exit_status(invalid, require_live=True), 0)

    def test_actual_sandbox_launcher_failure_never_becomes_successful_negative_probe(self):
        fixture = self.harness.Fixture.__new__(self.harness.Fixture)
        fixture.cases = self.cases()
        fixture.codex = "/fixture/codex"
        fixture.home = Path("/fixture/home")
        fixture.env = {}
        fixture.profile_supported = True
        fixture.runtime_available = False
        def response(returncode, stderr="", stdout=""):
            return subprocess.CompletedProcess([], returncode, stdout, stderr)

        with mock.patch.object(self.harness, "command", return_value=response(1, "sandbox_apply: Operation not permitted")):
            self.assertFalse(fixture.probe(2, "negative probe", ["cat", "fixture"], False))
        self.assertEqual(fixture.cases[1]["observations"][-1]["status"], "blocked")
        with mock.patch.object(self.harness, "command", return_value=response(1, "cat: fixture: Permission denied")):
            self.assertFalse(fixture.probe(2, "no positive control", ["cat", "fixture"], False))
        self.assertEqual(fixture.cases[1]["observations"][-1]["status"], "blocked")
        with mock.patch.object(self.harness, "command", return_value=response(0, stdout="fixture")):
            self.assertTrue(fixture.probe(1, "positive control", ["cat", "fixture"], True))
        self.assertEqual(fixture.cases[0]["observations"][-1]["status"], "passed")
        with mock.patch.object(self.harness, "command", return_value=response(1, "cat: fixture: Permission denied")):
            self.assertTrue(fixture.probe(2, "observed actual denial", ["cat", "fixture"], False))
        self.assertEqual(fixture.cases[1]["observations"][-1]["status"], "passed")
        with mock.patch.object(self.harness, "command", return_value=response(1, "generic error")):
            self.assertFalse(fixture.probe(2, "generic nonzero", ["cat", "fixture"], False))
        self.assertEqual(fixture.cases[1]["observations"][-1]["status"], "failed")
        with mock.patch.object(self.harness, "command", return_value=response(0, stdout="fixture")):
            self.assertFalse(fixture.probe(3, "unexpected deny read", ["cat", "fixture"], False, limitation=True))
        self.assertEqual(fixture.cases[2]["observations"][-1]["status"], "limited")

    def test_fixture_environment_isolated_from_ambient_credentials_proxy_and_git_identity(self):
        fake_ambient = {name: "SYNTHETIC_MUST_NOT_BE_FORWARDED" for name in (
            "OPENAI_API_KEY", "AZURE_OPENAI_API_KEY", "GH_TOKEN", "GITHUB_TOKEN", "AWS_SECRET_ACCESS_KEY",
            "SSH_AUTH_SOCK", "HTTP_PROXY", "https_proxy", "ALL_PROXY", "NO_PROXY", "GIT_DIR",
            "GIT_WORK_TREE", "GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0",
            "CODEX_SANDBOX", "CODEX_HOME", "CODEX_PERMISSION_PROFILE", "PYTHONPATH", "XDG_CONFIG_HOME",
        )}
        with tempfile.TemporaryDirectory() as temporary, mock.patch.dict(os.environ, fake_ambient):
            folder = Path(temporary)
            env = self.harness.environment(folder, "/fixture/codex", "/fixture/git")
        self.assertEqual(env["CODEX_HOME"], str(folder / "codex-home"))
        self.assertEqual(env["GIT_CONFIG_NOSYSTEM"], "1")
        self.assertEqual(env["GIT_CONFIG_GLOBAL"], "/dev/null")
        self.assertEqual(env["GIT_TERMINAL_PROMPT"], "0")
        self.assertNotIn("SYNTHETIC_MUST_NOT_BE_FORWARDED", json.dumps(env))
        for name in set(fake_ambient) - {"CODEX_HOME", "XDG_CONFIG_HOME"}:
            self.assertNotIn(name, env)

    def test_source_fingerprint_detects_dirty_bytes_without_following_symlink_target(self):
        developer_git = Path("/Library/Developer/CommandLineTools/usr/bin/git")
        git = str(developer_git) if developer_git.is_file() else shutil.which("git")
        self.assertIsNotNone(git)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve() / "source"
            root.mkdir()
            def run(*args):
                env = self.harness.environment(root.parent, "/fixture/codex", git)
                return subprocess.check_output([git, "-C", str(root), *args], env=env)
            run("init", "-q", "--template=")
            tracked = root / "tracked.txt"
            tracked.write_text("initial")
            run("add", "tracked.txt")
            run("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture")
            tracked.write_text("dirty-1")
            untracked = root / "untracked.txt"
            untracked.write_text("untracked-1")
            outside = root.parent / "sentinel.txt"
            outside.write_text("synthetic outside fixture")
            (root / "symlink").symlink_to(outside)
            status = run("status", "--porcelain=v1")
            before = self.harness.fingerprint(root, git)
            outside.write_text("outside content changed")
            self.assertEqual(self.harness.fingerprint(root, git), before)
            tracked.write_text("dirty-2")
            self.assertEqual(run("status", "--porcelain=v1"), status)
            changed = self.harness.fingerprint(root, git)
            self.assertNotEqual(changed, before)
            untracked.write_text("untracked-2")
            self.assertEqual(run("status", "--porcelain=v1"), status)
            self.assertNotEqual(self.harness.fingerprint(root, git), changed)


if __name__ == "__main__":
    unittest.main()
