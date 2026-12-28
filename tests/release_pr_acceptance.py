"""Acceptance of product-only Release PR automation and preparation."""
import json
import os
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from changeset_release import DraftError
import publish_release
import reuse_pr_verify


class VerificationAcceptance(unittest.TestCase):
    def test_verification_workflows_route_pr_main_and_release(self):
        def workflow(name):
            return yaml.load((ROOT / ".github/workflows" / name).read_text(), Loader=yaml.BaseLoader)

        verify = workflow("verify.yml")
        self.assertEqual(set(verify["on"]), {"push", "pull_request"})
        self.assertEqual(verify["on"]["push"], {"branches": ["main"]})
        self.assertEqual(verify["permissions"], {"contents": "read"})
        concurrency = verify["concurrency"]
        self.assertIn("github.event.pull_request.number || github.run_id", concurrency["group"])
        self.assertEqual(concurrency["cancel-in-progress"], "${{ github.event_name == 'pull_request' }}")
        self.assertEqual(set(verify["jobs"]), {"verify", "watch-macos"})
        job = verify["jobs"]["verify"]
        self.assertEqual(job["name"], "verify (ubuntu-latest)")
        self.assertEqual(job["runs-on"], "ubuntu-latest")
        monitor = verify["jobs"]["watch-macos"]
        self.assertEqual(monitor["if"], "github.event_name == 'push' && github.repository == 'pong1013/ai-workflow'")
        self.assertEqual(monitor["permissions"], {"actions": "write", "contents": "read"})
        mac = workflow("verify-macos.yml")
        self.assertEqual(mac["on"], {"push": {"branches": ["main"]}})
        self.assertEqual(set(mac["jobs"]), {"verify"})
        self.assertEqual(mac["jobs"]["verify"]["runs-on"], "macos-latest")
        self.assertIn("make verify", [step.get("run") for step in mac["jobs"]["verify"]["steps"]])
        steps = job["steps"]
        scope = next(step for step in steps if step.get("id") == "scope")
        self.assertEqual(scope["if"], "github.event_name == 'pull_request'")
        self.assertIn("scripts/ci_scope.py", scope["run"])
        self.assertIn("mode=preview", scope["run"])
        self.assertEqual([step.get("if") for step in steps if step.get("run") == "make verify"],
                         ["steps.scope.outputs.mode != 'preview' && steps.prior.outputs.reused != 'true'"])
        reuse = next(step for step in steps if step.get("id") == "prior")
        self.assertEqual(reuse["if"], "github.event_name == 'push' && github.repository == 'pong1013/ai-workflow'")
        proof = next(step for step in steps if step.get("id") == "pr-tree")
        self.assertIn("steps.scope.outputs.mode != 'preview'", proof["if"])
        self.assertEqual(steps[-1]["if"], "steps.pr-tree.outcome == 'success'")
        self.assertEqual(steps[-1]["name"], "Publish verified PR tree")
        self.assertEqual([step.get("if") for step in steps if "npm run release:prepare" in step.get("run", "")],
                         ["steps.scope.outputs.mode == 'preview'"])
        lifecycle = next(step for step in steps if "workflow_lifecycle_e2e.py" in step.get("run", ""))
        self.assertEqual(lifecycle["if"], "github.event_name == 'pull_request' && "
                         "github.head_ref == 'changeset-release/main' && "
                         "github.event.pull_request.head.repo.full_name == github.repository")
        self.assertEqual(lifecycle["run"], "python3 -B evals/workflow_lifecycle_e2e.py --candidate-ref HEAD")
        self.assertIn("changeset-release/main' && '0'", steps[0]["with"]["fetch-depth"])
        self.assertNotIn("env", lifecycle)
        release = workflow("release.yml")["jobs"]["verify"]
        self.assertEqual(release["runs-on"], "ubuntu-latest")
        self.assertFalse(any(step.get("run") == "make verify" for step in release["steps"]))

    def test_reuses_only_full_pr_verification_for_the_merged_base_and_tree(self):
        commit, base, head, tree = (digit * 40 for digit in "abcd")
        repo = {"full_name": publish_release.REPOSITORY}
        pr = dict(number=42, merge_commit_sha=commit, state="closed", merged_at="timestamp",
                  base=dict(ref="main", sha=base, repo=repo), head=dict(ref="feature", sha=head, repo=repo))
        run = dict(id=7, run_number=8, run_attempt=2, path=".github/workflows/verify.yml", event="pull_request",
                   head_sha=head, head_branch="feature", repository=repo, head_repository=repo,
                   status="completed", conclusion="success")
        steps = [dict(name=name, conclusion="success")
                 for name in ("Run make verify", "Publish verified PR tree")]
        job = dict(run_id=7, run_attempt=2, head_sha=head, name="verify (ubuntu-latest)",
                   conclusion="success", steps=steps)
        name = f"ubuntu-verify-pr-42-base-{base}-tree-{tree}-attempt-2"
        artifact = dict(name=name, expired=False)

        def response(path):
            if path == f"/commits/{commit}/pulls?per_page=100":
                return [pr]
            if path == f"/actions/workflows/verify.yml/runs?event=pull_request&head_sha={head}&per_page=100":
                return dict(workflow_runs=[run])
            if path == "/actions/runs/7/attempts/2/jobs?per_page=100":
                return dict(total_count=1, jobs=[job])
            if path == f"/actions/runs/7/artifacts?name={name}":
                return dict(total_count=1, artifacts=[artifact])
            if path.startswith("/actions/runs/7/artifacts?name="):
                return dict(total_count=0, artifacts=[])
            self.fail(f"Unexpected API request: {path}")

        with patch.object(reuse_pr_verify, "api", side_effect=response), \
                patch.object(publish_release, "api", side_effect=response):
            self.assertEqual(reuse_pr_verify.verified_pr_run(commit, base, tree), 7)
            self.assertIsNone(reuse_pr_verify.verified_pr_run(commit, base, "e" * 40))
            for item, change in ((pr["base"], dict(sha="e" * 40)), (pr, dict(merged_at=None)),
                                 (run, dict(conclusion="failure")), (run, dict(head_branch="other")),
                                 (steps[0], dict(conclusion="skipped")), (steps[1], dict(conclusion="failure")),
                                 (artifact, dict(expired=True)), (artifact, dict(name=name.replace("attempt-2", "attempt-1")))):
                with self.subTest(change=change), patch.dict(item, change):
                    self.assertIsNone(reuse_pr_verify.verified_pr_run(commit, base, tree))

    def test_main_only_skips_for_a_matching_single_merge_with_available_evidence(self):
        commit, base, tree = (digit * 40 for digit in "abc")
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp, "output")
            summary = Path(tmp, "summary")
            env = dict(GITHUB_SHA=commit, PUSH_BEFORE=base, GITHUB_OUTPUT=str(output), GITHUB_STEP_SUMMARY=str(summary))
            with patch.dict(os.environ, env), \
                    patch.object(reuse_pr_verify, "git", return_value=f"{commit}\n{base}\n{tree}\n".encode()), \
                    patch.object(reuse_pr_verify, "verified_pr_run", side_effect=[DraftError("unavailable"), 7]) as lookup:
                with patch.dict(os.environ, PUSH_BEFORE="e" * 40):
                    reuse_pr_verify.main()
                    lookup.assert_not_called()
                reuse_pr_verify.main()
                self.assertFalse(output.exists())
                reuse_pr_verify.main()
                self.assertEqual(output.read_text(), "reused=true\n")
                self.assertIn("actions/runs/7", summary.read_text())

    def test_only_changeset_notes_use_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

            def commit():
                git("add", "-A")
                git("commit", "-qm", "fixture")
                return git("rev-parse", "HEAD")

            def scope(base, head):
                return subprocess.check_output(
                    [sys.executable, str(ROOT / "scripts/ci_scope.py"), base, head],
                    cwd=root, text=True, stderr=subprocess.PIPE).strip()

            git("init", "-q", "-b", "main")
            git("config", "user.name", "Fixture")
            git("config", "user.email", "fixture@example.invalid")
            notes = root / ".changeset"
            notes.mkdir()
            code = root / "code.py"
            code.write_text("pass")
            base = commit()
            note = notes / "first-note.md"
            note.write_text("summary")
            added = commit()
            self.assertEqual(scope(base, added), "preview")
            self.assertEqual(scope(added, added), "full")
            self.assertEqual(scope("0" * 40, added), "full")
            note.write_text("revised")
            edited = commit()
            self.assertEqual(scope(added, edited), "preview")
            code.write_text("pass # changed")
            mixed = commit()
            self.assertEqual(scope(base, mixed), "full")
            for name in ("config.json", "README.md"):
                (notes / name).write_text("metadata")
                metadata = commit()
                self.assertEqual(scope(mixed, metadata), "full")
                mixed = metadata
            before = git("rev-parse", "HEAD")
            code.rename(notes / "second.md")
            renamed = commit()
            self.assertEqual(scope(before, renamed), "full")
            note.unlink()
            deleted = commit()
            self.assertEqual(scope(renamed, deleted), "full")
            note.symlink_to("second.md")
            self.assertEqual(scope(deleted, commit()), "full")


class ReleasePrAcceptance(unittest.TestCase):
    def test_release_pr_workflow_is_main_only_and_uses_pinned_changesets(self):
        workflow = ROOT / ".github/workflows/release-pr.yml"
        self.assertTrue(workflow.is_file(), "Release PR workflow is missing")
        definition = yaml.load(workflow.read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(definition["on"]["push"]["branches"], ["main"])
        self.assertNotIn("pull_request_target", definition["on"])
        self.assertNotIn("pull_request", definition["on"])
        jobs = definition["jobs"].values()
        steps = [step for job in jobs for step in job["steps"]]
        action = [step for step in steps if step.get("uses", "").startswith("changesets/action@")]
        self.assertEqual(len(action), 1)
        self.assertRegex(action[0]["uses"], r"^changesets/action@[a-f0-9]{40}$")
        inputs = action[0].get("with", {})
        self.assertNotIn("publish", inputs)
        self.assertEqual(inputs.get("createGithubReleases"), "false")
        self.assertEqual(inputs.get("version"), "npm run release:prepare")
        release_job = next(job for job in jobs if action[0] in job["steps"])
        self.assertEqual(release_job.get("permissions", definition.get("permissions")),
                         {"contents": "write", "pull-requests": "write"})
        self.assertNotIn("write-all", definition.get("permissions", {}))
        self.assertEqual(inputs.get("branch", "main"), "main")
        for step in steps:
            if "uses" in step:
                self.assertRegex(step["uses"], r"^[^@]+@[a-f0-9]{40}$")
            if "run" in step:
                self.assertNotRegex(step["run"], r"(?i)(gh\s+pr\s+merge|gh\s+release\s+create|npm\s+publish|git\s+tag)")
        self.assertIn("npm ci", "\n".join(step.get("run", "") for step in steps))
        concurrency = definition.get("concurrency")
        if not concurrency:
            concurrency = next((job.get("concurrency") for job in jobs if job.get("concurrency")), None)
        self.assertTrue(concurrency, "Release PR branch updates need a shared concurrency group")
        group = concurrency.get("group") if isinstance(concurrency, dict) else concurrency
        self.assertTrue(group)
        self.assertNotRegex(group, r"github\.(sha|run_id|run_number|run_attempt)")
        self.assertIn("pong1013/ai-workflow", release_job.get("if", ""))


class PreparationAcceptance(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.product = Path(temp.name) / "ai-workflow"
        self.product.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "user.name", "Fixture")
        self.git("remote", "add", "origin", "https://github.com/pong1013/ai-workflow.git")
        self.write_json("package.json", {"name": "ai-workflow", "version": "0.2.0", "private": True})
        self.write_json(".codex-plugin/plugin.json", {"name": "ai-workflow", "version": "0.2.0", "description": "Keep plugin attributes"})
        self.write_json("package-lock.json", {
            "name": "ai-workflow", "version": "0.2.0", "lockfileVersion": 3,
            "packages": {
                "": {"name": "ai-workflow", "version": "0.2.0"},
                "node_modules/example": {"version": "1.2.3"},
            },
        })
        self.write_json(".changeset/config.json", {"commit": False, "access": "restricted", "baseBranch": "main", "privatePackages": {"version": True, "tag": False}})
        self.write(".changeset/README.md", "Changeset guide (not a release note).\n")
        self.write("CHANGELOG.md", "# Changelog\n\n## 0.2.0\n\nPrevious release.\n")
        self.write(".gitignore", "/node_modules/\n")
        self.write("skills/ai-workflow/SKILL.md", "Product instructions.\n")
        self.git("add", ".")
        self.git("commit", "-qm", "Disposable product fixture")

    def write(self, relative, content):
        path = self.product / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def write_json(self, relative, data):
        self.write(relative, json.dumps(data, indent=2) + "\n")

    def read_json(self, relative):
        return json.loads((self.product / relative).read_text())

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.product), *args], text=True).strip()

    def snapshot(self):
        files = {
            p.relative_to(self.product).as_posix(): p.read_bytes()
            for p in self.product.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(self.product).parts
        }
        return files, self.git("status", "--porcelain"), self.git("show-ref"), self.git("remote", "-v")

    def pending(self):
        self.write(".changeset/first-change.md",
                   '---\n"ai-workflow": patch\n---\n\nFix outdated settings.\n\n## Migration\n\nRetain existing user instructions.\n')
        self.write(".changeset/second-change.md",
                   '---\n"ai-workflow": minor\n---\n\nAdd release alerts.\n\n## Compatibility\n\nPrevious versions are supported.\n')

    def install_version_fixture(self, *, malformed=False):
        # Simulate the public Changesets CLI contract with controlled output.
        # Actual pinned CLI aggregation is verified separately in a disposable package.
        fixture = r"""#!/usr/bin/env python3
import json
import pathlib
import sys
assert sys.argv[1:] == ["version"], sys.argv
root = pathlib.Path.cwd()
pkg = root / "package.json"
data = json.loads(pkg.read_text())
assert data["version"] == "0.2.0"
pending = [p for p in (root / ".changeset").glob("*.md") if p.name != "README.md"]
assert {p.name for p in pending} == {"first-change.md", "second-change.md"}
data["version"] = "0.3.0"
pkg.write_text(json.dumps(data, indent=2) + "\n")
changelog = root / "CHANGELOG.md"
old = changelog.read_text()
notes = "\n".join(p.read_text().split("---", 2)[-1].strip() for p in sorted(pending))
changelog.write_text("# Changelog\n\n## 0.3.0\n\n" + notes + "\n\n" + old.split("\n", 1)[1])
for p in pending:
    p.unlink()
"""
        if malformed:
            fixture += 'changelog.write_text("# Changelog\\n\\n## 0.2.0\\n")\n'
        self.write("node_modules/.bin/changeset", fixture)
        (self.product / "node_modules/.bin/changeset").chmod(0o755)

    def call(self, expected=True):
        result = subprocess.run(
            ["python3", "-B", str(ROOT / "scripts/prepare_release_pr.py"), str(self.product)],
            capture_output=True, text=True,
        )
        if expected:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return json.loads(result.stdout)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def test_no_pending_changesets_is_read_only_and_idempotent(self):
        before = self.snapshot()
        self.assertEqual(self.call()["status"], "nothing-to-release")
        self.assertEqual(self.call()["status"], "nothing-to-release")
        self.assertEqual(self.snapshot(), before)

    def test_aggregated_changeset_version_synchronizes_product_metadata(self):
        self.pending()
        self.install_version_fixture()
        before = self.snapshot()
        result = self.call()
        self.assertEqual(result["status"], "prepared")
        self.assertEqual((result["previousVersion"], result["version"]), ("0.2.0", "0.3.0"))
        self.assertEqual(self.read_json("package.json")["version"], "0.3.0")
        plugin = self.read_json(".codex-plugin/plugin.json")
        self.assertEqual(plugin["version"], "0.3.0")
        self.assertEqual(plugin["description"], "Keep plugin attributes")
        lock = self.read_json("package-lock.json")
        self.assertEqual(lock["version"], "0.3.0")
        self.assertEqual(lock["packages"][""]["version"], "0.3.0")
        self.assertEqual(lock["packages"]["node_modules/example"], {"version": "1.2.3"})
        notes = (self.product / "CHANGELOG.md").read_text()
        for text in ("## 0.3.0", "Fix outdated settings.", "Add release alerts.",
                     "Retain existing user instructions.", "Previous versions are supported.",
                     "Previous release."):
            self.assertIn(text, notes)
        self.assertFalse((self.product / ".changeset/first-change.md").exists())
        self.assertFalse((self.product / ".changeset/second-change.md").exists())
        after = self.snapshot()
        unchanged = {"node_modules/.bin/changeset", ".changeset/README.md", ".changeset/config.json",
                     "skills/ai-workflow/SKILL.md", ".gitignore"}
        for name in unchanged:
            self.assertEqual(after[0][name], before[0][name], name)
        self.assertEqual(after[2:], before[2:], "Release preparation must not create refs or change remotes")
        self.assertEqual(self.call()["status"], "nothing-to-release")
        self.assertEqual(self.snapshot(), after)

    def test_inconsistent_plugin_or_lock_version_stops_before_versioning(self):
        self.pending()
        self.install_version_fixture()
        for relative, update in [
            (".codex-plugin/plugin.json", lambda d: d.update(version="0.1.0")),
            ("package-lock.json", lambda d: d["packages"][""].update(version="0.1.0")),
        ]:
            with self.subTest(relative=relative):
                original = (self.product / relative).read_bytes()
                data = self.read_json(relative)
                update(data)
                self.write_json(relative, data)
                before = self.snapshot()
                self.call(expected=False)
                self.assertEqual(self.snapshot(), before)
                (self.product / relative).write_bytes(original)

    def test_invalid_version_result_stops_before_plugin_or_lock_updates(self):
        self.pending()
        self.install_version_fixture(malformed=True)
        plugin = (self.product / ".codex-plugin/plugin.json").read_bytes()
        lock = (self.product / "package-lock.json").read_bytes()
        refs = self.git("show-ref")
        self.call(expected=False)
        self.assertEqual(plugin, (self.product / ".codex-plugin/plugin.json").read_bytes())
        self.assertEqual(lock, (self.product / "package-lock.json").read_bytes())
        self.assertEqual(refs, self.git("show-ref"))


class PublicationAcceptance(unittest.TestCase):
    candidate = "a" * 40
    tag = "v0.3.0"
    notes = "Release notes."
    evidence_hash = "evidence-hash"

    def release(self, tag, release_id, body):
        return {
            "id": release_id, "tag_name": tag, "name": tag, "body": body,
            "draft": False, "prerelease": False, "published_at": "2026-01-01T00:00:00Z",
            "html_url": f"https://github.com/{publish_release.REPOSITORY}/releases/tag/{tag}",
        }

    def retry(self, latest, *, newer=None, newer_has_tag=True):
        candidate_release = self.release(self.tag, 100, self.notes)
        releases = [candidate_release] + ([newer] if newer else [])
        tags = {self.tag: self.candidate}
        if newer and newer_has_tag:
            tags[newer["tag_name"]] = "b" * 40

        def api(path, *, payload=None, missing=False):
            self.assertIsNone(payload, "an exact existing release must never be rewritten")
            if path == "/releases/latest":
                if latest is None:
                    raise DraftError("latest release is unavailable")
                return latest
            if path.startswith("/releases?"):
                return releases
            if path.startswith("/releases/tags/"):
                return next((r for r in releases if r["tag_name"] == path.rsplit("/", 1)[-1]), None)
            if path.startswith("/git/ref/tags/"):
                tag = path.rsplit("/", 1)[-1]
                if tag in tags:
                    return {"ref": f"refs/tags/{tag}", "object": {"type": "commit", "sha": tags[tag]}}
                return None
            self.fail(f"Unexpected API request: {path}")

        with patch.object(publish_release, "authorize", return_value=(self.candidate, self.evidence_hash)), \
                patch.object(publish_release, "release_metadata", return_value=(self.tag, self.notes)), \
                patch.object(publish_release, "api", side_effect=api), \
                patch.dict(os.environ, {"VERIFIED_RELEASE_COMMIT": self.candidate,
                                        "VERIFIED_EVIDENCE_HASH": self.evidence_hash}):
            return publish_release.publish(ROOT)

    def test_retry_requires_stable_discovery_to_match_candidate(self):
        matching = self.release(self.tag, 100, self.notes)
        self.assertEqual(self.retry(matching)["releaseId"], 100)
        for latest in (None, self.release("v0.2.0", 99, "Older notes."),
                       self.release(self.tag, 99, self.notes),
                       self.release(self.tag, 100, "Conflicting notes."),
                       {**matching, "draft": True}, {**matching, "prerelease": True}):
            with self.subTest(latest=latest):
                with self.assertRaises(DraftError):
                    self.retry(latest)

    def test_retry_accepts_only_verifiable_newer_stable_discovery(self):
        newer = self.release("v0.4.0", 101, "Newer release notes.")
        self.assertEqual(self.retry(newer, newer=newer)["releaseId"], 100)
        for latest, listed, tagged in (
            (newer, None, True), (newer, newer, False),
            ({**newer, "id": 102}, newer, True),
            ({**newer, "prerelease": True}, newer, True),
        ):
            with self.subTest(latest=latest, listed=listed, tagged=tagged):
                with self.assertRaises(DraftError):
                    self.retry(latest, newer=listed, newer_has_tag=tagged)

    def test_merge_must_delete_consumed_changesets(self):
        consumed = ".changeset/example.md"
        files = publish_release.VERSION_FILES | {consumed}
        pr = {"merge_commit_sha": self.candidate, "head": {"sha": "b" * 40}, "verified_files": files}
        statuses = "\n".join(f"M\t{filename}" for filename in sorted(publish_release.VERSION_FILES))
        blob = "c" * 40

        def git_result(*args):
            if args[1] == "diff":
                return f"{statuses}\n{status}\t{consumed}\n".encode() if "--name-status" in args else (
                    "\n".join(sorted(files)) + "\n").encode()
            return blob.encode()

        with patch.object(publish_release, "git", side_effect=git_result), \
                patch.object(publish_release, "api", return_value={"type": "file", "sha": blob}) as api:
            status = "D"
            publish_release.verify_merge_files(ROOT, pr)
            self.assertEqual(api.call_count, len(publish_release.VERSION_FILES))
            api.reset_mock()
            status = "M"
            with self.assertRaisesRegex(DraftError, "merged changes differ"):
                publish_release.verify_merge_files(ROOT, pr)
            api.assert_not_called()


if __name__ == "__main__":
    unittest.main()
