"""Merged PR and Resume behavior through the public CLI and a disposable gh boundary."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/ai-workflow/scripts/issue_repair.py"
REPO = "example/service"


class Repair(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        tool = self.home / "gh"
        tool.write_text("""#!/usr/bin/env python3
import sys, json
from pathlib import Path
f = Path("responses.json")
responses = json.loads(f.read_text())
path = sys.argv[2]
if "-X" in sys.argv:
    assert sys.argv[3:] == ["-X", "PATCH", "-f", "state=closed", "-f", "state_reason=completed"]
    with open("writes", "a") as w:
        print(path, file=w)
    responses[path].update(state="closed", state_reason="completed")
    responses[path + "/events?per_page=100"].append({"event": "closed"})
    if path in responses.get("concurrent", {}):
        reason, extra = responses["concurrent"][path]
        responses[path]["state_reason"] = reason
        responses[path + "/events?per_page=100"].extend({"event": e} for e in extra)
    f.write_text(json.dumps(responses))
print(json.dumps(responses[path]))
""")
        tool.chmod(0o755)
        self.grant = dict(mode="manual", batchHash="sha256:" + "1"*64, integrationHash="sha256:" + "2"*64,
                          parent=REPO+"#13", pulls={}, issues={})
        self.api = {}
        self.pull(REPO)
        for n in range(13,20):
            self.issue(REPO, n, [REPO])

    def pull(self, repo):
        self.grant["pulls"][repo] = dict(number=20, tip="a"*40, base="main")
        self.api[f"repos/{repo}"] = dict(full_name=repo, default_branch="main")
        self.api[f"repos/{repo}/pulls/20"] = dict(
            state="closed", number=20, merged=True, merge_commit_sha="b"*40,
            head={"sha":"a"*40, "repo":{"full_name":repo}},
            base={"ref":"main", "repo":{"full_name":repo}},
            body="\n".join(f"Refs {repo}#{n}" for n in range(13,20)))

    def issue(self, repo, n, required):
        self.grant["issues"][f"{repo}#{n}"] = dict(id=n, required=required, covered=True)
        path = f"repos/{repo}/issues/{n}"
        self.api[path] = dict(repository_url=f"https://api.github.com/repos/{repo}", id=n, number=n, state="open")
        self.api[path+"/events?per_page=100"] = []

    def invoke(self, *flags, valid=True, grant=True):
        if grant:
            self.api[f"repos/{REPO}/actions/variables/AI_WORKFLOW_REPAIR_20"] = {"value":json.dumps(self.grant)}
        f = self.home / "responses.json"
        f.write_text(json.dumps(self.api))
        env = {"PATH":str(self.home)+os.pathsep+os.environ["PATH"]}
        if not grant:
            env.update(AI_WORKFLOW_GRANT="", GITHUB_ACTIONS="true")
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), REPO+"#20", *flags],
                                env=env, cwd=self.home, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, valid, result.stdout + result.stderr)
        self.api = json.loads(f.read_text())
        return json.loads(result.stdout) if valid else None

    def writes(self):
        path = self.home / "writes"
        return path.read_text().splitlines() if path.exists() else []

    def test_action_uses_only_trusted_base_and_repository_variable(self):
        workflow = yaml.load((ROOT / ".github/workflows/issue-repair.yml").read_text(), Loader=yaml.BaseLoader)
        self.assertNotIn("pull_request_target", workflow["on"])
        self.assertEqual(workflow["on"]["pull_request"], {"types": ["closed"]})
        job = workflow["jobs"]["audit"]
        self.assertEqual(job["permissions"], {"contents": "read", "issues": "write", "pull-requests": "read"})
        self.assertIn("github.event_name == 'pull_request'", job["if"])
        self.assertIn("pull_request.merged == true", job["if"])
        self.assertIn("github.event.pull_request.head.repo.full_name == github.repository", job["if"])
        self.assertIn("github.event.pull_request.base.ref == github.event.repository.default_branch", job["if"])
        self.assertIn("github.event.pull_request.base.sha != ''", job["if"])
        checkout, run = job["steps"]
        self.assertEqual(checkout["with"]["ref"], "${{ github.event.pull_request.base.sha }}")
        self.assertEqual(checkout["with"]["persist-credentials"], "false")
        self.assertIn("vars[format('AI_WORKFLOW_REPAIR_", run["env"]["AI_WORKFLOW_GRANT"])
        self.assertNotIn("--cross-repo", run["run"])
        self.assertNotIn("${{", run["run"])
        self.assertIn("issue_repair.py", run["run"])

    def test_first_deployment_warns_to_replay_without_repair(self):
        workflow = yaml.load((ROOT / ".github/workflows/issue-repair.yml").read_text(), Loader=yaml.BaseLoader)
        run = workflow["jobs"]["audit"]["steps"][-1]
        env = dict(PATH=str(self.home) + os.pathsep + os.environ["PATH"], GITHUB_REPOSITORY=REPO,
                   PR_NUMBER="20", GITHUB_ACTIONS="true", AI_WORKFLOW_GRANT=json.dumps(self.grant))
        result = subprocess.run(["bash", "-ec", run["run"]], env=env, cwd=self.home,
                                capture_output=True, text=True, check=True)
        self.assertIn("::warning::", result.stdout)
        self.assertIn("Audit skipped", result.stdout)
        self.assertIn("Audit merged issue scope", result.stdout)
        self.assertIn("#20", result.stdout)
        self.assertEqual(self.writes(), [])

    def test_dispatch_audits_merged_pr_read_only_from_default_branch(self):
        workflow = yaml.load((ROOT / ".github/workflows/issue-repair.yml").read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(workflow["on"]["workflow_dispatch"]["inputs"]["pr"]["required"], "true")
        job = workflow["jobs"]["audit-only"]
        self.assertEqual(workflow["permissions"], {"contents": "read", "issues": "read", "pull-requests": "read"})
        self.assertNotIn("permissions", job)
        self.assertIn("github.event_name == 'workflow_dispatch'", job["if"])
        self.assertIn("github.ref == format('refs/heads/{0}', github.event.repository.default_branch)", job["if"])
        checkout, run = job["steps"]
        self.assertEqual(checkout["with"]["ref"], "refs/heads/${{ github.event.repository.default_branch }}")
        self.assertEqual(checkout["with"]["persist-credentials"], "false")
        self.assertEqual(run["env"]["PR_NUMBER"], "${{ inputs.pr }}")
        self.assertEqual(run["env"]["AI_WORKFLOW_GRANT"], "")
        self.assertNotIn("--apply", run["run"])
        self.assertNotIn("${{", run["run"])
        (self.home / "skills").symlink_to(ROOT / "skills")
        (self.home / "responses.json").write_text(json.dumps(self.api))
        env = dict(PATH=str(self.home) + os.pathsep + os.environ["PATH"], GITHUB_REPOSITORY=REPO,
                   PR_NUMBER="20", GITHUB_ACTIONS="true", AI_WORKFLOW_GRANT="")
        result = subprocess.run(["bash", "-ec", run["run"]], env=env, cwd=self.home,
                                capture_output=True, text=True, check=True)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "audit-only")
        self.assertEqual(len(report["issues"]), 7)
        self.assertEqual(self.writes(), [])

    def test_early_refs_only_merge_reports_seven_without_authority(self):
        result = self.invoke("--apply", grant=False)
        self.assertEqual(len(result["issues"]), 7)
        self.assertEqual(self.writes(), [])


    def test_manual_resume_repairs_seven_once_and_parent_last(self):
        self.invoke()
        self.assertEqual(self.writes(), [])
        self.invoke("--apply")
        self.invoke("--apply")
        self.assertEqual(self.writes(), [f"repos/{REPO}/issues/{n}" for n in [14,15,16,17,18,19,13]])


    def test_closed_children_require_complete_history_without_reopening(self):
        for n, history in enumerate([
            ["closed", "reopened", "closed"],
            ["closed"] + ["labeled"] * 99,
            [],
            ["closed"],
        ], start=14):
            path = f"repos/{REPO}/issues/{n}"
            self.api[path].update(state="closed", state_reason="completed")
            self.api[path + "/events?per_page=100"] = [{"event": e} for e in history]
        result = self.invoke("--apply")["issues"]
        for n in (14, 15, 16):
            self.assertEqual(result[f"{REPO}#{n}"], "manual-review")
        self.assertEqual(result[REPO+"#17"], "closed")
        self.assertEqual(result[REPO+"#13"], "pending")
        self.assertEqual(self.writes(), [f"repos/{REPO}/issues/{n}" for n in (18, 19)])

    def test_repair_readback_requires_completed_reason_and_consistent_events(self):
        self.api["concurrent"] = {
            f"repos/{REPO}/issues/14": ("not_planned", []),
            f"repos/{REPO}/issues/15": ("completed", ["reopened", "closed"]),
        }
        result = self.invoke("--apply")["issues"]
        self.assertEqual(result[REPO+"#14"], "manual-review")
        self.assertEqual(result[REPO+"#15"], "manual-review")
        self.assertEqual(result[REPO+"#16"], "repaired")
        self.assertEqual(result[REPO+"#13"], "pending")
        self.assertNotIn(f"repos/{REPO}/issues/13", self.writes())

    def test_ticket_scope_and_cross_tracker_consent(self):
        other = "example/web"
        self.pull(other)
        self.issue(REPO, 13, [REPO, other])
        self.issue(other, 16, [other])
        self.issue("example/home", 17, [REPO, other])
        self.api["repos/example/web/pulls/20"].update(state="open", merged=False)
        self.api[f"repos/{REPO}/issues/15/events?per_page=100"] = [{"event": "reopened"}]
        self.grant["issues"][REPO+"#16"]["covered"] = False
        self.invoke("--apply")
        self.assertEqual(self.writes(), [f"repos/{REPO}/issues/{n}" for n in [14,17,18,19]])
        self.api["repos/example/web/pulls/20"].update(state="closed", merged=True)
        self.api["repos/example/web/issues/16"].update(state="closed", state_reason="completed")
        self.invoke("--apply")
        self.assertNotIn("repos/example/home/issues/17", self.writes())
        self.api["repos/example/web/actions/variables/AI_WORKFLOW_SCOPE_"+"1"*64] = {"value":json.dumps(self.grant)}
        self.api["repos/example/home/actions/variables/AI_WORKFLOW_SCOPE_"+"1"*64] = {"value":json.dumps(self.grant)}
        self.invoke("--apply", "--cross-repo")
        self.assertEqual(self.writes()[-1], "repos/example/home/issues/17")
        self.assertNotIn(f"repos/{REPO}/issues/13", self.writes())

    def test_shared_parent_waits_for_both_prs_and_explicit_tracker_consent(self):
        other = "example/web"
        self.pull(other)
        self.grant["issues"].clear()
        self.grant["parent"] = "example/home#13"
        self.issue("example/home", 13, [REPO, other])
        self.issue(other, 14, [other])
        self.issue(REPO, 15, [REPO])
        for repo in ("example/home", other):
            self.api[f"repos/{repo}/actions/variables/AI_WORKFLOW_SCOPE_"+"1"*64] = {"value":json.dumps(self.grant)}
        pr = self.api["repos/example/web/pulls/20"]
        pr.update(state="open", merged=False)
        self.invoke("--apply", "--cross-repo")
        self.assertEqual(self.writes(), ["repos/example/service/issues/15"])
        pr = self.api["repos/example/web/pulls/20"]
        pr.update(state="closed", merged=True)
        self.invoke("--apply", "--cross-repo")
        self.assertEqual(self.writes()[-2:], ["repos/example/web/issues/14", "repos/example/home/issues/13"])

    def test_unverified_authority_and_changed_head_block_before_writes(self):
        self.grant["mode"] = "defer"
        self.invoke("--apply", valid=False)
        self.grant["mode"] = "auto"
        self.api[f"repos/{REPO}/pulls/20"]["head"]["sha"] = "d"*40
        self.invoke("--apply", valid=False)
        self.assertEqual(self.writes(), [])


if __name__ == "__main__":
    unittest.main()
