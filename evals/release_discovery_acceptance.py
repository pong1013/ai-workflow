#!/usr/bin/env python3
"""Exercise shared stable-release discovery against disposable installations."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import importlib
import http.client
import json
from pathlib import Path
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.dont_write_bytecode = True
import version_installation_acceptance as installation

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/ai-workflow/scripts"
sys.path.insert(0, str(SCRIPTS))
DAY = 24 * 60 * 60
# A fixed UTC midnight makes notice-day boundaries deterministic.
NOW = 1700006400


def release(tag, *, draft=False, prerelease=False):
    return {
        "tag_name": tag,
        "draft": draft,
        "prerelease": prerelease,
        "html_url": "https://github.com/pong1013/ai-workflow/releases/tag/" + tag,
        "published_at": "2023-11-01T00:00:00Z",
    }


class ReleaseDiscoveryAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="release-discovery-source-")
        cls.addClassCleanup(scratch.cleanup)
        cls.source = Path(scratch.name) / "source"
        installation.unpack_head(cls.source)
        # The global hook must invoke a real, verified installed helper.
        relative = Path("skills/ai-workflow/scripts/release_discovery.py")
        if (ROOT / relative).is_file():
            shutil.copy2(ROOT / relative, cls.source / relative)
        manifest = cls.source / ".codex-plugin/plugin.json"
        contents = json.loads(manifest.read_text())
        contents["version"] = "0.3.0"
        manifest.write_text(json.dumps(contents, indent=2) + "\n")
        installation.fixture_commit(cls.source)

    def setUp(self):
        prefix = ("release-discovery-user's-home-" if self._testMethodName.endswith("_quoted_home")
                  else "release-discovery-home-")
        scratch = tempfile.TemporaryDirectory(prefix=prefix)
        self.addCleanup(scratch.cleanup)
        self.home = Path(scratch.name).resolve()
        # Tests inject a fake fetch; exercise policy semantics without the
        # actual host sandbox marker suppressing that synthetic call.
        environment = mock.patch.dict(os.environ, {"CODEX_SANDBOX_NETWORK_DISABLED": "0"})
        environment.start()
        self.addCleanup(environment.stop)
        self.custom = self.home / "skills/custom/SKILL.md"
        self.custom.parent.mkdir(parents=True)
        self.custom.write_text("User-owned skill\n")
        args = [sys.executable, "-B", str(installation.INSTALLER),
                "--source", str(self.source), "--codex-home", str(self.home)]
        preview = json.loads(installation.command(*args).stdout)
        installation.command(*args, "--apply", "--plan-hash", preview["planHash"])
        self.active = self.installed_snapshot()
        self.discovery = importlib.import_module("release_discovery")

    def installed_snapshot(self):
        store = self.home / "workflow-versions"
        paths = ["versions", "backups"]
        return {
            "skills": installation.snapshot(self.home / "skills"),
            "current": (store / "current.json").read_bytes(),
            **{name: installation.snapshot(store / name) for name in paths},
        }

    def assert_installation_unchanged(self):
        self.assertEqual(self.active, self.installed_snapshot())

    def check(self, fetch, *, now=NOW, manual=False, network_allowed=True):
        return self.discovery.check_release(
            self.home, manual=manual, now=now, fetch=fetch,
            network_allowed=network_allowed,
        )

    def test_detects_current_and_filters_stable_versions(self):
        candidate = [
            release("main"),
            release("v8.0.0", draft=True),
            release("v7.0.0-rc.1", prerelease=True),
            release("v6.0.0-beta.2"),
            release("v0.4.0"),
            release("v0.3.1"),
            release("v0.3.0"),
        ]
        result = self.check(lambda: candidate)
        self.assertEqual(result["currentVersion"], "0.3.0")
        self.assertEqual(result["stableVersion"], "0.4.0")
        self.assertTrue(result["queried"])
        self.assertTrue(result["notified"])
        self.assertTrue(result["message"])
        self.assert_installation_unchanged()

    def test_multiple_sessions_share_daily_cache_and_notice(self):
        attempts = []

        def fetch():
            attempts.append(1)
            return [release("v0.4.0")]

        first = self.check(fetch)
        self.assertTrue(first["notified"])
        second = self.check(fetch, now=NOW + 20)
        self.assertFalse(second["queried"])
        self.assertFalse(second["notified"])
        self.assertFalse(second["message"])
        self.assertEqual(second["stableVersion"], "0.4.0")
        just_before = self.check(fetch, now=NOW + DAY - 1)
        self.assertFalse(just_before["queried"])
        self.assertFalse(just_before["notified"])
        next_day = self.check(fetch, now=NOW + DAY)
        self.assertTrue(next_day["queried"])
        self.assertTrue(next_day["notified"])
        self.assertEqual(len(attempts), 2)
        self.assert_installation_unchanged()

    def test_manual_check_bypasses_cache_but_not_same_version_notice(self):
        attempts = []

        def fetch():
            attempts.append(1)
            return [release("v0.4.0")]

        self.check(fetch)
        manual = self.check(fetch, manual=True, now=NOW + 21)
        self.assertTrue(manual["queried"])
        self.assertFalse(manual["notified"])
        newer = self.check(lambda: [release("v0.5.0")], manual=True, now=NOW + 22)
        self.assertTrue(newer["queried"])
        self.assertTrue(newer["notified"])
        self.assertEqual(newer["stableVersion"], "0.5.0")
        self.assertEqual(attempts, [1, 1])
        self.assert_installation_unchanged()

    def test_current_or_older_stable_release_stays_silent(self):
        for index, tag in enumerate(("v0.3.0", "v0.2.9")):
            with self.subTest(tag=tag):
                result = self.check(lambda: [release(tag)], now=NOW + index * DAY)
                self.assertFalse(result["notified"])
                self.assertFalse(result["message"])
        self.assert_installation_unchanged()

    def test_offline_attempt_is_nonblocking_and_not_repeated_for_day(self):
        attempts = []

        def offline():
            attempts.append(1)
            raise OSError("simulated no network")

        first = self.check(offline)
        self.assertTrue(first["queried"])
        self.assertFalse(first["notified"])
        self.assertEqual(first["currentVersion"], "0.3.0")
        second = self.check(offline, now=NOW + 10)
        self.assertFalse(second["queried"])
        self.assertFalse(second["notified"])
        self.assertEqual(attempts, [1])
        third = self.check(offline, manual=True, now=NOW + 20)
        self.assertTrue(third["queried"])
        self.assertEqual(attempts, [1, 1])
        self.assert_installation_unchanged()

    def test_truncated_http_response_is_advisory_offline_failure(self):
        def truncated():
            raise http.client.IncompleteRead(b"partial", 20)

        result = self.check(truncated)
        self.assertTrue(result["queried"])
        self.assertEqual(result["status"], "offline")
        self.assertFalse(result["notified"])
        self.assertFalse(result["message"])
        self.assert_installation_unchanged()

    def test_network_policy_denial_prevents_auto_and_manual_fetch(self):
        def forbidden():
            self.fail("Denied network fetch invoked")

        for manual in (False, True):
            with self.subTest(manual=manual):
                result = self.check(forbidden, manual=manual, network_allowed=False)
                self.assertFalse(result["queried"])
                self.assertFalse(result["notified"])
                self.assertEqual(result["currentVersion"], "0.3.0")
        with mock.patch.dict(os.environ, {"CODEX_SANDBOX_NETWORK_DISABLED": "1"}):
            result = self.check(forbidden, network_allowed=True)
            self.assertFalse(result["queried"])
        self.assert_installation_unchanged()

    def test_global_hook_setup_preserves_existing_user_and_permission_hooks(self):
        hooks = self.home / "hooks.json"
        user_hook = {"hooks": [{"type": "command", "command": "echo user-hook"}]}
        permissions_hook = {"hooks": [{"type": "command", "command": "echo permission-hook"}]}
        initial = {"hooks": {"SessionStart": [user_hook, permissions_hook]}}
        hooks.write_text(json.dumps(initial, indent=2) + "\n")
        prior = hooks.read_bytes()
        arguments = [
            sys.executable, "-B", str(ROOT / "scripts/setup_workflow_update_check.py"),
            "--codex-home", str(self.home),
        ]
        preview = json.loads(installation.command(*arguments).stdout)
        self.assertEqual(hooks.read_bytes(), prior)
        changed = {**initial, "hooks": {**initial["hooks"], "PostToolUse": [user_hook]}}
        hooks.write_text(json.dumps(changed, indent=2) + "\n")
        changed_bytes = hooks.read_bytes()
        installation.command(*arguments, "--apply", "--plan-hash", preview["planHash"], success=False)
        self.assertEqual(hooks.read_bytes(), changed_bytes)
        preview = json.loads(installation.command(*arguments).stdout)
        installation.command(*arguments, "--apply", "--plan-hash", preview["planHash"])
        actual = json.loads(hooks.read_text())
        self.assertEqual(actual["hooks"]["PostToolUse"], [user_hook])
        entries = actual["hooks"]["SessionStart"]
        self.assertIn(user_hook, entries)
        self.assertIn(permissions_hook, entries)
        commands = [
            item["command"] for group in entries for item in group["hooks"]
            if item.get("type") == "command" and "release_discovery.py" in item["command"]
        ]
        self.assertEqual(len(commands), 1)
        args = shlex.split(commands[0])
        self.assertIn("--session-start", args)
        self.assertNotIn("--allow-network", args)
        self.assertIn(str(self.home), args)
        self.assertIn(str(self.home / "skills/ai-workflow/scripts/release_discovery.py"), args)
        current = hooks.read_bytes()
        preview = json.loads(installation.command(*arguments).stdout)
        installation.command(*arguments, "--apply", "--plan-hash", preview["planHash"])
        self.assertEqual(hooks.read_bytes(), current)
        self.assert_installation_unchanged()

    def test_global_cache_only_replaces_prior_hook_after_interpreter_change(self):
        hooks = self.home / "hooks.json"
        current_helper = self.home / "skills/ai-workflow/scripts/release_discovery.py"
        old_command = " ".join(shlex.quote(part) for part in (
            "/alternate/python3", "-B", str(current_helper), "--session-start",
            "--codex-home", str(self.home), "--allow-network",
        ))
        prior = {"hooks": [{"type": "command", "command": old_command}]}
        unrelated = {"hooks": [{"type": "command", "command": "echo user-hook"}]}
        hooks.write_text(json.dumps({"hooks": {"SessionStart": [prior, unrelated]}}) + "\n")
        before = hooks.read_bytes()
        args = [
            sys.executable, "-B", str(ROOT / "scripts/setup_workflow_update_check.py"),
            "--codex-home", str(self.home),
        ]
        preview = json.loads(installation.command(*args).stdout)
        self.assertFalse(preview["allowNetwork"])
        self.assertEqual(hooks.read_bytes(), before)
        installation.command(*args, "--apply", "--plan-hash", preview["planHash"])
        entries = json.loads(hooks.read_text())["hooks"]["SessionStart"]
        self.assertIn(unrelated, entries)
        commands = [item["command"] for group in entries for item in group["hooks"]
                    if "release_discovery.py" in item.get("command", "")]
        self.assertEqual(len(commands), 1)
        self.assertNotIn("--allow-network", shlex.split(commands[0]))

    def test_global_cache_only_replaces_prior_hook_with_quoted_home(self):
        self.test_global_cache_only_replaces_prior_hook_after_interpreter_change()

    def test_home_hook_keeps_permission_diagnostics_and_no_unapproved_network(self):
        project = self.home / "fixture-repos"
        project.mkdir()
        launch = project / "home"
        target = project / "api"
        for path in (launch, target):
            installation.command("git", "init", "-q", str(path))
            installation.command(
                "git", "-C", str(path), "remote", "add", "origin",
                f"https://github.com/example/{path.name}.git",
            )
        (launch / "AGENTS.md").write_text(
            "# Home\n\n## Other Repos\n\n"
            "- api — ../api — https://github.com/example/api.git\n"
        )
        mock_bin = project / "bin"
        mock_bin.mkdir()
        mock_codex = mock_bin / "codex"
        mock_codex.write_text("#!/bin/sh\nprintf '%s\\n' 'codex-cli 0.200.0'\n")
        mock_codex.chmod(0o755)
        env = {**os.environ, "CODEX_HOME": str(self.home),
               "PATH": str(mock_bin) + os.pathsep + os.environ.get("PATH", "")}
        env.pop("CODEX_PERMISSION_PROFILE", None)
        setup = ROOT / "skills/setup-home-repo-permissions/scripts/setup_permissions.py"
        args = [sys.executable, "-B", str(setup), str(launch),
                "--permission", "api", "Read", "--network-domain", "github.com"]

        def command(arguments):
            result = subprocess.run(arguments, cwd=launch, env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return result.stdout

        preview = json.loads(command(args))
        command([*args, "--apply", "--plan-token", preview["planToken"]])
        hook_content = (launch / ".codex/hooks.json").read_bytes()
        hook = ROOT / "skills/setup-home-repo-permissions/scripts/check_permissions.py"
        response = json.loads(command([sys.executable, "-B", str(hook),
                                       str(launch), "--session-start"]))
        self.assertEqual(response["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertIn("Home permissions", response["systemMessage"])
        self.assertIn("permission enforcement", response["hookSpecificOutput"]["additionalContext"])
        self.assertEqual((launch / ".codex/hooks.json").read_bytes(), hook_content)
        # Only github.com is granted, never api.github.com. No remote
        # release fetch should record an attempt under this Home.
        cache = self.home / "workflow-versions/release-cache.json"
        if cache.exists():
            self.assertIsNone(json.loads(cache.read_text())["lastAttempt"])
        # Probe the policy helper alone, never the actual remote fetch.
        probe = ("import sys; from pathlib import Path; "
                 "sys.path.insert(0, sys.argv[1]); "
                 "from check_permissions import home_network_allowed; "
                 "print(home_network_allowed(Path(sys.argv[2])))")
        permission_scripts = str(hook.parent)
        probe_args = [sys.executable, "-B", "-c", probe, permission_scripts, str(launch)]
        self.assertEqual(command(probe_args).strip(), "False")
        permitted = [*args, "--network-domain", "api.github.com"]
        preview = json.loads(command(permitted))
        command([*permitted, "--apply", "--plan-token", preview["planToken"]])
        self.assertEqual(command(probe_args).strip(), "True")
        config = launch / ".codex/config.toml"
        config.write_bytes(config.read_bytes() + b"\n# Independent local config drift\n")
        self.assertEqual(command(probe_args).strip(), "False")
        self.assert_installation_unchanged()

    def test_concurrent_sessions_only_one_fetch_and_one_notice(self):
        barrier = threading.Barrier(4)
        guard = threading.Lock()
        attempts = []

        def fetch():
            with guard:
                attempts.append(1)
            time.sleep(0.1)
            return [release("v0.4.0")]

        def session(_):
            barrier.wait(timeout=5)
            return self.check(fetch)

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(session, range(4)))
        self.assertEqual(attempts, [1])
        self.assertEqual(sum(bool(result["queried"]) for result in results), 1)
        self.assertEqual(sum(bool(result["notified"]) for result in results), 1)
        self.assertTrue(all(result["stableVersion"] == "0.4.0" for result in results))
        self.assert_installation_unchanged()


if __name__ == "__main__":
    unittest.main()
