"""Release gate tests use local history and simulated, read-only GitHub responses."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import publish_release as release
import release_readiness as policy
import watch_macos
from changeset_release import DraftError

SHA = "a" * 40
URL = "https://example.org/review/42"


class Readiness(unittest.TestCase):
    def setUp(self):
        self.gates = {name: dict(status="passed", evidence=URL)
                      for name in policy.ALWAYS | policy.LIVE}
        self.data = dict(commit=SHA, baseline=None, gates=self.gates)
        self.exc = dict(status="unavailable", evidence=URL, reason="missing upstream tool",
                        mitigation="local checks", acceptRisk=True)

    def validate(self):
        return policy.validate(json.dumps(self.data), SHA, None, policy.LIVE)

    def test_missing_forged_or_failed_evidence_stops(self):
        self.assertNotIn("macos", self.validate())
        for field, bad in (("commit", "b" * 40), ("baseline", SHA), ("gates", {})):
            with self.subTest(field=field), patch.dict(self.data, {field: bad}):
                self.assertRaises(DraftError, self.validate)
        for name, bad in (("official-skills", self.exc), ("official-plugin", dict(self.exc, acceptRisk=1)),
                          ("home", dict(self.exc, status="failed")), ("full", dict(self.exc, reason=" ")),
                          ("fast", dict(self.exc, status="limited", mitigation="")),
                          ("extra", self.exc), ("macos", {"status": "passed", "evidence": URL})):
            with self.subTest(name=name), patch.dict(self.gates, {name: bad}):
                self.assertRaises(DraftError, self.validate)
        for url in ("https://example.org", "http://example.org/x", "https://user:pw@example.org/x"):
            with patch.dict(self.gates["setup"], evidence=url):
                self.assertRaises(DraftError, self.validate)
        text = json.dumps(self.data)
        self.assertRaises(DraftError, policy.validate, '{"commit":"x",' + text[1:], SHA, None, policy.LIVE)

    def test_exceptions_are_explicit_and_preserve_status(self):
        self.gates["official-plugin"] = self.exc
        self.gates["home"] = dict(self.exc, status="limited")
        self.assertNotIn("macos", self.validate())
        mac = self.gates["macos"] = dict(self.exc, job=42, localVerify="passed")
        self.assertEqual(self.validate()["macos"], mac)
        for key in tuple(mac):
            with self.subTest(missing=key), patch.dict(mac):
                del mac[key]
                self.assertRaises(DraftError, self.validate)
        with patch.dict(mac, localVerify="failed"):
            self.assertRaises(DraftError, self.validate)

    def test_only_unallocated_mac_job_for_same_main_candidate(self):
        job = dict(head_sha=SHA, name="verify (macos-latest)", conclusion="cancelled",
                   steps=[], runner_name="", run_id=7)
        run = dict(path=".github/workflows/verify.yml", event="push", head_branch="main", head_sha=SHA)
        notes = [{"message": "The job was not acquired by Runner of type hosted even after multiple attempts"}]
        with patch.object(release, "api", side_effect={
                "/actions/jobs/42": job, "/actions/runs/7": run,
                "/check-runs/42/annotations": notes}.__getitem__):
            release.check_capacity(42, SHA)
            for obj, changed in ((job, dict(steps=[{"name": "make verify"}])),
                                 (job, dict(runner_name="mac")), (job, dict(head_sha="b" * 40)),
                                 (job, dict(name="verify (ubuntu-latest)")), (run, dict(event="pull_request")),
                                 (run, dict(path="other.yml")), (notes[0], dict(message="test failed"))):
                with patch.dict(obj, changed):
                    self.assertRaises(DraftError, release.check_capacity, 42, SHA)

    def test_impact_uses_stable_history_and_includes_deletions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

            def change(name, content):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                if content is None:
                    path.unlink()
                else:
                    path.write_text(content)
                git("add", "-A")
                git("-c", "user.email=test@example.invalid", "-c", "user.name=test", "commit", "-qm", name)
                return git("rev-parse", "HEAD")

            git("init", "-q")
            base = change("package.json", '{"version":"0.2.0"}')
            docs = change("README.md", "docs")
            version = change("package.json", '{"version":"0.3.0"}')
            self.assertEqual(policy.impact(root, None, docs), policy.LIVE)
            self.assertEqual(policy.impact(root, base, version), set())
            fast = change("skills/implement/SKILL.md", "updated")
            self.assertEqual(policy.impact(root, base, fast), {"fast"})
            removed = change("skills/implement/SKILL.md", None)
            self.assertEqual(policy.impact(root, fast, removed), {"fast"})
            deps = change("package.json", '{"version":"0.3.0","dependencies":{"x":"1"}}')
            self.assertEqual(policy.impact(root, removed, deps), policy.LIVE)
            self.assertRaises(DraftError, policy.impact, root, deps, removed)

    def test_previous_stable_skips_draft_prerelease_and_current_tag(self):
        items = [dict(draft=False, prerelease=False, published_at="date", tag_name=tag)
                 for tag in ("v0.1.0", "v0.2.0", "v0.3.0", "v0.2.1", "v0.2.2")]
        items[-1]["draft"] = True
        items[-2]["prerelease"] = True
        with patch.object(release, "git", return_value=b'{"version":"0.3.0"}'), \
                patch.object(release, "pages", return_value=items), \
                patch.object(release, "tag_commit", return_value="b" * 40) as tag:
            self.assertEqual(release.previous_stable(ROOT, SHA), "b" * 40)
            tag.assert_called_once_with("v0.2.0")

    def test_merged_pr_evidence_normalization_and_binding(self):
        pr = dict(number=77, merge_commit_sha=SHA, merged_at="2026-12-23T08:14:19Z")
        comment = dict(id=22, user=dict(type="User", login="maintainer"),
                       issue_url=f"{release.API}/issues/77", created_at=pr["merged_at"],
                       body=release.EVIDENCE_HEADER.replace("\n", "\r\n") + json.dumps(self.data))
        responses = {"/issues/comments/22": comment,
                     "/collaborators/maintainer/permission": {"permission": "write"},
                     "/releases?per_page=100&page=1": []}
        with patch.object(release, "api", side_effect=responses.__getitem__), \
                patch.object(release, "git", return_value=b'{"version":"0.3.0"}'):
            digest, local = release.verify_evidence(ROOT, pr, 22)
            self.assertFalse(local)
            self.assertTrue(digest)
            for bad in (dict(id=23), dict(issue_url=f"{release.API}/issues/78"),
                        dict(created_at="2026-12-20T00:00:00Z"), dict(user={"type": "Bot"}),
                        dict(body=release.EVIDENCE_HEADER + "{}")):
                with patch.dict(comment, bad):
                    self.assertRaises(DraftError, release.verify_evidence, ROOT, pr, 22)
            self.gates["macos"] = dict(self.exc, localVerify="passed", job=42)
            comment["body"] = release.EVIDENCE_HEADER + json.dumps(self.data)
            with patch.object(release, "check_capacity") as capacity:
                updated, local = release.verify_evidence(ROOT, pr, 22)
                capacity.assert_called_once_with(42, SHA)
                self.assertTrue(local)
                self.assertNotEqual(updated, digest)

    def test_publication_rejects_change_after_authorization(self):
        env = {"VERIFIED_RELEASE_COMMIT": SHA, "VERIFIED_EVIDENCE_HASH": "approved"}
        for candidate, digest in (("b" * 40, "approved"), (SHA, "changed")):
            with patch.dict(release.os.environ, env), patch.object(release, "api") as api, \
                    patch.object(release, "authorize", return_value=(candidate, digest)):
                self.assertRaises(DraftError, release.publish, ROOT)
                api.assert_not_called()

    def test_main_verify_binds_results_to_canonical_push_and_reuses_partial_rerun(self):
        repo = {"full_name": release.REPOSITORY}
        run = dict(id=7, path=".github/workflows/verify.yml", event="push", head_branch="main",
                   head_sha=SHA, repository=repo, head_repository=repo, status="completed", conclusion="success")
        ubuntu = dict(name="verify (ubuntu-latest)", run_id=7, run_attempt=1, head_sha=SHA,
                      conclusion="success", steps=[dict(name="Run make verify", conclusion="success")])
        monitor = dict(name="Verify macOS result", run_id=7, run_attempt=2, head_sha=SHA, conclusion="success")
        responses = {
            f"/actions/workflows/verify.yml/runs?branch=main&event=push&head_sha={SHA}&per_page=2":
                dict(total_count=1, workflow_runs=[run]),
            "/actions/runs/7/jobs?filter=all&per_page=100":
                dict(total_count=3, jobs=[monitor, ubuntu, dict(monitor, run_attempt=1, conclusion="failure")]),
        }
        with patch.object(release, "api", side_effect=lambda path, **kwargs: responses[path]):
            release.require_main_verification(SHA, False)
            with patch.dict(ubuntu, steps=[dict(name="Accept verified PR Ubuntu result", conclusion="success")]):
                release.require_main_verification(SHA, False)
            for item, change in ((run, dict(event="pull_request")), (run, dict(status="in_progress")),
                                 (run, dict(head_sha="b" * 40)), (ubuntu, dict(steps=[])),
                                 (ubuntu, dict(conclusion="failure")), (monitor, dict(conclusion="cancelled"))):
                with self.subTest(change=change), patch.dict(item, change):
                    self.assertRaises(DraftError, release.require_main_verification, SHA, False)

    def test_macos_monitor_skips_only_after_three_minutes_unassigned(self):
        job = dict(id=42, run_id=7, run_attempt=1, head_sha=SHA, name="verify (macos-latest)",
                   status="queued", steps=[], runner_id=0, runner_name="")
        run = dict(id=7, run_attempt=1, status="queued")
        cancelled = dict(job, status="completed", conclusion="cancelled")
        with patch.object(watch_macos, "main_push_run", side_effect=[
                    run, run, dict(run, status="completed", conclusion="cancelled")]), \
                patch.object(watch_macos, "attempt_jobs", side_effect=[[job], [job], [cancelled]]), \
                patch.object(watch_macos, "queue_age", side_effect=[179, 180]), \
                patch.object(watch_macos.time, "sleep"), \
                patch.object(watch_macos, "api", side_effect=[job, None]) as api:
            self.assertIn("macOS skipped", watch_macos.watch(SHA))
            self.assertEqual([call.args[0] for call in api.call_args_list],
                             ["/actions/jobs/42", "/actions/runs/7/cancel"])
            self.assertEqual(api.call_args.kwargs, {"method": "POST"})

    def test_macos_monitor_preserves_acquired_runner_and_rejects_external_cancellation(self):
        job = dict(id=42, run_id=7, run_attempt=1, head_sha=SHA, name="verify (macos-latest)",
                   status="queued", steps=[], runner_id=0, runner_name="")
        run = dict(id=7, run_attempt=1, status="queued")
        running = dict(job, status="in_progress", runner_id=1)
        for conclusion in ("success", "failure", "cancelled"):
            with self.subTest(conclusion=conclusion), \
                    patch.object(watch_macos, "main_push_run", side_effect=[
                        run, dict(run, status="completed", conclusion=conclusion)]), \
                    patch.object(watch_macos, "attempt_jobs", side_effect=[
                        [job], [dict(running, status="completed", conclusion=conclusion)]]), \
                    patch.object(watch_macos, "queue_age", return_value=181), \
                    patch.object(watch_macos.time, "sleep"), \
                    patch.object(watch_macos, "api", return_value=running) as api:
                if conclusion == "success":
                    self.assertIn("macOS make verify passed", watch_macos.watch(SHA))
                else:
                    self.assertRaises(DraftError, watch_macos.watch, SHA)
                api.assert_called_once_with("/actions/jobs/42")

    def test_policy_and_candidate_checkouts_are_separate(self):
        wf = yaml.load((ROOT / ".github/workflows/release.yml").read_text(), Loader=yaml.BaseLoader)
        jobs = wf["jobs"]
        self.assertEqual(jobs["authorize"]["steps"][0]["with"]["ref"], "${{ github.sha }}")
        self.assertEqual(jobs["publish"]["needs"], ["authorize", "verify"])
        self.assertNotIn("write", wf["permissions"].values())
        policy_step, candidate_step = jobs["publish"]["steps"][:2]
        self.assertEqual(policy_step["with"]["ref"], "${{ github.sha }}")
        self.assertEqual(policy_step["with"]["path"], "policy")
        self.assertEqual(candidate_step["with"]["path"], "candidate")
        self.assertEqual(candidate_step["with"]["ref"], "${{ needs.authorize.outputs.commit }}")
        self.assertEqual(jobs["verify"]["steps"][0]["with"]["ref"], candidate_step["with"]["ref"])
        self.assertEqual(jobs["publish"]["steps"][-1]["run"],
                         "python3 -B policy/scripts/publish_release.py candidate publish")
        self.assertIn("workflow_lifecycle_e2e.py", jobs["verify"]["steps"][-1]["run"])
        official = next(s["run"] for s in jobs["verify"]["steps"] if "quick_validate.py" in s.get("run", ""))
        self.assertLess(official.index("sha256sum --check"), official.index("python3 -B"))
        self.assertIn("skills/*", official)


if __name__ == "__main__":
    unittest.main()
