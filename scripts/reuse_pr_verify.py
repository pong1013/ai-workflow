"""Find a passing Ubuntu Verify job for the exact tree landed by a main push."""
from __future__ import annotations

import os
from pathlib import Path

from changeset_release import DraftError, git
from publish_release import REPOSITORY, SHA, api, attempt_jobs, positive_id


def verified_pr_run(commit: str, base: str, tree: str) -> int | None:
    prs = api(f"/commits/{commit}/pulls?per_page=100")
    matches = [
        pr for pr in prs
        if pr["merge_commit_sha"] == commit and pr["state"] == "closed" and pr["merged_at"]
        and pr["base"]["ref"] == "main" and pr["base"]["sha"] == base
        and pr["base"]["repo"]["full_name"] == pr["head"]["repo"]["full_name"] == REPOSITORY
    ]
    if len(matches) != 1:
        return None
    pr = matches[0]
    number = positive_id(pr["number"])
    head = pr["head"]["sha"]
    if not SHA.fullmatch(head):
        return None
    runs = api(f"/actions/workflows/verify.yml/runs?event=pull_request&head_sha={head}&per_page=100")["workflow_runs"]
    matching_runs = [
        run for run in runs if run["path"] == ".github/workflows/verify.yml"
        and run["event"] == "pull_request" and run["head_sha"] == head
        and run["head_branch"] == pr["head"]["ref"]
        and run["repository"]["full_name"] == run["head_repository"]["full_name"] == REPOSITORY
    ]
    if not matching_runs:
        return None
    run = max(matching_runs, key=lambda run: positive_id(run["run_number"]))
    if run["status"] != "completed" or run["conclusion"] != "success":
        return None
    jobs = [job for job in attempt_jobs(run) if job["name"] == "verify (ubuntu-latest)"]
    if len(jobs) != 1 or jobs[0]["conclusion"] != "success":
        return None
    steps = {step["name"]: step["conclusion"] for step in jobs[0]["steps"]}
    if steps.get("Run make verify") != "success" or steps.get("Publish verified PR tree") != "success":
        return None
    run_id = positive_id(run["id"])
    attempt = positive_id(run["run_attempt"])
    name = f"ubuntu-verify-pr-{number}-base-{base}-tree-{tree}-attempt-{attempt}"
    result = api(f"/actions/runs/{run_id}/artifacts?name={name}")
    artifacts = result["artifacts"]
    if result["total_count"] == len(artifacts) == 1 and artifacts[0]["name"] == name and artifacts[0]["expired"] is False:
        return run_id
    return None


def main() -> None:
    try:
        root = Path.cwd()
        commit, base, tree = git(root, "rev-parse", "HEAD", "HEAD^1", "HEAD^{tree}").decode().splitlines()
        if not all(SHA.fullmatch(value) for value in (commit, base, tree)):
            raise DraftError("invalid checkout identity")
        run_id = None
        if commit == os.environ.get("GITHUB_SHA") and base == os.environ.get("PUSH_BEFORE"):
            run_id = verified_pr_run(commit, base, tree)
        if run_id is None:
            print("No matching PR verification; running Ubuntu make verify.")
            return
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
            summary.write(f"Ubuntu reused [PR Verify run {run_id}](https://github.com/{REPOSITORY}/actions/runs/{run_id}) "
                          f"for tree `{tree}` on main.\n")
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
            output.write("reused=true\n")
    except (DraftError, OSError, ValueError, KeyError, TypeError, AttributeError):
        print("Could not verify prior PR evidence; running Ubuntu make verify.")


if __name__ == "__main__":
    main()
