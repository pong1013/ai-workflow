"""Watch the isolated main macOS workflow and cancel it if it remains queued."""
from datetime import datetime, timezone
import os
from pathlib import Path
import time

from changeset_release import DraftError
from publish_release import REPOSITORY, SHA, api, attempt_jobs, main_push_run, positive_id, require


QUEUE_SECONDS = 180
POLL_SECONDS = 5


def queued(job: dict) -> bool:
    return (job["status"] == "queued" and not job.get("runner_id") and
            not job.get("runner_name") and job["steps"] == [])


def queue_age(job: dict) -> float:
    created = datetime.fromisoformat(job["created_at"].replace("Z", "+00:00"))
    return (datetime.now(timezone.utc) - created).total_seconds()


def watch(commit: str) -> str:
    discovery_deadline = time.monotonic() + QUEUE_SECONDS
    cancellation = None
    while True:
        interval = POLL_SECONDS
        run = main_push_run("verify-macos.yml", commit)
        if run is None:
            require(time.monotonic() < discovery_deadline, "macOS workflow did not appear")
        else:
            jobs = attempt_jobs(run)
            if not jobs:
                require(run["status"] != "completed" and time.monotonic() < discovery_deadline,
                        "macOS job did not appear")
            else:
                require(len(jobs) == 1 and jobs[0]["name"] == "verify (macos-latest)",
                        "expected an isolated macOS workflow")
                job = jobs[0]
                identity = (run["id"], run["run_attempt"], job["id"])
                link = f"https://github.com/{REPOSITORY}/actions/runs/{positive_id(run['id'])}"
                if run["status"] == "completed":
                    if (run["conclusion"] == job["conclusion"] == "cancelled" and cancellation == identity and
                            not job.get("runner_id") and not job.get("runner_name") and job["steps"] == []):
                        return f"macOS skipped after three minutes in the runner queue. [Run]({link})"
                    require(run["conclusion"] == job["conclusion"] == "success",
                            f"macOS verification did not pass. {link}")
                    return f"macOS make verify passed. [Run]({link})"
                if cancellation != identity and queued(job) and queue_age(job) >= QUEUE_SECONDS:
                    # Re-read the job just before cancellation in case a runner picked it up.
                    current = api(f"/actions/jobs/{positive_id(job['id'])}")
                    if (current["id"], current["run_id"], current["run_attempt"], current["head_sha"]) == (
                            job["id"], run["id"], run["run_attempt"], commit) and queued(current):
                        api(f"/actions/runs/{positive_id(run['id'])}/cancel", method="POST")
                        cancellation = identity
                if job["status"] == "in_progress":
                    interval = 15
        time.sleep(interval)


def main() -> None:
    try:
        commit = os.environ["GITHUB_SHA"]
        require(os.environ.get("GITHUB_REPOSITORY") == REPOSITORY and
                os.environ.get("GITHUB_EVENT_NAME") == "push" and
                os.environ.get("GITHUB_REF") == "refs/heads/main" and SHA.fullmatch(commit),
                "macOS queue monitoring requires a product main push")
        result = watch(commit)
        print(result)
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
            summary.write(result + "\n")
    except (DraftError, OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"macOS verification stopped: {error}") from None


if __name__ == "__main__":
    main()
