#!/usr/bin/env python3
"""Verify and publish the exact merged product Release PR in GitHub Actions."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener

from changeset_release import DraftError, git, json_file, product_metadata, safe_file
from prepare_release_pr import lock_root, version_parts
import release_readiness as readiness

REPOSITORY = "pong1013/ai-workflow"
API = f"https://api.github.com/repos/{REPOSITORY}"
EVIDENCE_HEADER = "AI Workflow release evidence\n"
SHA = re.compile(r"[0-9a-f]{40}")
VERSION_FILES = {"package.json", "package-lock.json", ".codex-plugin/plugin.json", "CHANGELOG.md"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def require(condition: bool, message: str) -> None:
    if not condition:
        raise DraftError(message)


def api(path: str, *, payload: dict | None = None, missing: bool = False):
    request = Request(API + path, data=json.dumps(payload).encode() if payload is not None else None,
                      headers={"Authorization": f"Bearer {os.environ['GH_TOKEN']}",
                               "Accept": "application/vnd.github+json", "Content-Type": "application/json",
                               "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with build_opener(NoRedirect()).open(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as error:
        if missing and error.code == 404 and payload is None:
            return None
        raise DraftError(f"GitHub API request failed ({error.code}) for {path}") from None


def pages(path: str):
    for page in range(1, 32):
        result = api(f"{path}?per_page=100&page={page}")
        require(isinstance(result, list), "unexpected paginated response")
        yield from result
        if len(result) < 100:
            return
    raise DraftError("could not enumerate the complete GitHub result")


def positive_id(value) -> int:
    require(bool(re.fullmatch(r"[1-9][0-9]*", str(value))), "expected a positive GitHub ID")
    return int(value)


def maintainer(user: dict) -> None:
    require(user.get("type") == "User" and isinstance(user.get("login"), str),
            "a human GitHub maintainer is required")
    details = api(f"/collaborators/{quote(user['login'], safe='')}/permission")
    require(details.get("permission") in {"admin", "write"}, "GitHub user lacks repository write permission")


def event_ids() -> tuple[int, int]:
    require(os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("GITHUB_REPOSITORY") == REPOSITORY and
            os.environ.get("GITHUB_REF") == "refs/heads/main" and os.environ.get("GITHUB_SERVER_URL") == "https://github.com" and
            os.environ.get("GITHUB_API_URL") == "https://api.github.com", "stable publication is restricted to the product main workflow")
    event = json_file(Path(os.environ["GITHUB_EVENT_PATH"]))
    require(event["repository"]["full_name"] == REPOSITORY, "unexpected event repository")
    maintainer(event["sender"])
    if os.environ.get("GITHUB_EVENT_NAME") == "issue_comment":
        require("pull_request" in event["issue"] and event["action"] == "created", "expected a PR evidence comment")
        return positive_id(event["issue"]["number"]), positive_id(event["comment"]["id"])
    require(os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch", "unexpected release event")
    return positive_id(event["inputs"]["pull_request"]), positive_id(event["inputs"]["evidence_comment"])


def approved_pr(number: int) -> dict:
    pr = api(f"/pulls/{number}")
    require(pr.get("number") == number and pr.get("state") == "closed" and pr.get("merged") is True and
            pr.get("draft") is False and pr.get("auto_merge") is None and pr.get("title") == "Release AI Workflow" and
            pr["user"].get("login") == "github-actions[bot]" and pr["user"].get("type") == "Bot" and
            pr["head"]["ref"] == "changeset-release/main" and pr["head"]["repo"]["full_name"] == REPOSITORY and
            pr["base"]["ref"] == "main" and pr["base"]["repo"]["full_name"] == REPOSITORY and
            isinstance(pr.get("merge_commit_sha"), str) and SHA.fullmatch(pr["merge_commit_sha"]),
            "expected the generated, human-merged product Release PR into main")
    maintainer(pr["merged_by"])
    require(not any(event.get("event") in {"auto_merge_enabled", "added_to_merge_queue"}
                    for event in pages(f"/issues/{number}/timeline")), "automatic merge history is not accepted for a Release PR")
    changed = set()
    for item in pages(f"/pulls/{number}/files"):
        name = item["filename"]
        status = item["status"]
        require((name in VERSION_FILES and status == "modified") or
                (re.fullmatch(r"\.changeset/[a-z0-9][a-z0-9-]*\.md", name) and status == "removed"),
                "Release PR contains unexpected changes")
        changed.add(name)
    require(VERSION_FILES <= changed and changed - VERSION_FILES and len(changed) == pr["changed_files"],
            "Release PR is missing generated version files or consumed Changesets")
    pr["verified_files"] = changed
    return pr


def verify_merge_files(root: Path, pr: dict) -> None:
    commit = pr["merge_commit_sha"]
    head = pr["head"]["sha"]
    require(SHA.fullmatch(head) is not None, "unexpected PR head commit")
    expected = {filename: "M" if filename in VERSION_FILES else "D" for filename in pr["verified_files"]}
    changes = git(root, "diff", "--name-status", "--no-renames", f"{commit}^1", commit).decode().splitlines()
    actual = {filename: status for status, filename in (line.split("\t", 1) for line in changes)}
    require(actual == expected and len(changes) == len(expected),
            "merged changes differ from the generated Release PR")
    for filename in VERSION_FILES:
        file = api(f"/contents/{filename}?ref={head}")
        require(file.get("type") == "file" and file.get("sha") ==
                git(root, "rev-parse", f"{commit}:{filename}").decode().strip(),
                "merged version metadata or changelog differs from the reviewed Release PR")


def previous_stable(root: Path, candidate: str) -> str | None:
    current = version_parts(json.loads(git(root, "show", f"{candidate}:package.json"))["version"])
    older = []
    for release in pages("/releases"):
        if release["draft"] or release["prerelease"] or not release.get("published_at"):
            continue
        tag = release["tag_name"]
        require(tag.startswith("v"), "unexpected stable tag")
        if version_parts(tag[1:]) < current:
            older.append((version_parts(tag[1:]), tag))
    if not older:
        return None
    baseline = tag_commit(max(older)[1])
    require(baseline is not None, "previous stable tag missing")
    return baseline


def check_capacity(job_id: int, commit: str) -> None:
    job = api(f"/actions/jobs/{job_id}")
    require(job["head_sha"] == commit and job["name"] == "verify (macos-latest)"
            and job["conclusion"] in {"cancelled", "failure"} and job["steps"] == []
            and not job.get("runner_name"), "macOS failure was not an unallocated runner")
    run = api(f"/actions/runs/{job['run_id']}")
    require(run["path"] == ".github/workflows/verify.yml" and run["event"] == "push"
            and run["head_branch"] == "main" and run["head_sha"] == commit,
            "expected the main Verify run for this release")
    annotations = api(f"/check-runs/{job_id}/annotations")
    require(any("job was not acquired by Runner of type hosted" in a["message"]
                for a in annotations), "missing hosted capacity evidence")


def verify_evidence(root: Path, pr: dict, comment_id: int) -> tuple[str, bool]:
    comment = api(f"/issues/comments/{comment_id}")
    require(comment.get("id") == comment_id and comment.get("issue_url") == f"{API}/issues/{pr['number']}" and
            comment.get("created_at", "") >= pr["merged_at"], "evidence must be recorded on the merged Release PR")
    maintainer(comment["user"])
    body = comment["body"].replace("\r\n", "\n")
    require(body.startswith(EVIDENCE_HEADER), "missing structured release verification evidence")
    candidate = pr["merge_commit_sha"]
    baseline = previous_stable(root, candidate)
    affected = readiness.impact(root, baseline, candidate)
    records = readiness.validate(body[len(EVIDENCE_HEADER):], candidate, baseline, affected)
    if "macos" in records:
        check_capacity(records["macos"]["job"], candidate)
    for name, record in records.items():
        print(f"Reviewed {name}: {record['status']}")
    return hashlib.sha256(body.encode()).hexdigest(), "macos" in records


def authorize(root: Path) -> tuple[str, str, bool]:
    product_metadata(root)
    number, comment_id = event_ids()
    pr = approved_pr(number)
    candidate = pr["merge_commit_sha"]
    branch = api("/git/ref/heads/main")
    require(branch.get("ref") == "refs/heads/main" and branch["object"]["type"] == "commit", "could not verify canonical main")
    main = branch["object"]["sha"]
    require(SHA.fullmatch(main) is not None, "invalid canonical main commit")
    git(root, "merge-base", "--is-ancestor", candidate, main)
    verify_merge_files(root, pr)
    evidence_hash, local_mac = verify_evidence(root, pr, comment_id)
    return candidate, evidence_hash, local_mac


def release_metadata(root: Path, commit: str) -> tuple[str, str]:
    require(git(root, "rev-parse", "HEAD").decode().strip() == commit and not git(root, "status", "--porcelain"),
            "release checkout is not the exact clean verified commit")
    package, _, config = product_metadata(root)
    require(config.get("baseBranch") == "main", "unexpected release base branch")
    lock_root(json_file(safe_file(root, "package-lock.json")), package)
    version = package["version"]
    current = version_parts(version)
    old = version_parts(json.loads(git(root, "show", "HEAD^1:package.json"))["version"])
    require(current in {(old[0] + 1, 0, 0), (old[0], old[1] + 1, 0), (old[0], old[1], old[2] + 1)},
            "release must introduce the next stable SemVer version")
    changelog = safe_file(root, "CHANGELOG.md").read_text(encoding="utf-8")
    headings = list(re.finditer(r"^##[ \t]+(.+?)[ \t]*$", changelog, re.MULTILINE))
    matches = [index for index, heading in enumerate(headings) if heading.group(1) == version]
    require(len(matches) == 1, "missing or duplicate version heading in CHANGELOG.md")
    index = matches[0]
    require(all(heading.group(1) == "Unreleased" for heading in headings[:index]), "release changelog is out of order")
    end = headings[index + 1].start() if index + 1 < len(headings) else len(changelog)
    notes = changelog[headings[index].end():end].strip()
    require(bool(notes), "release changelog entry contains no notes")
    return f"v{version}", notes


def tag_commit(tag: str) -> str | None:
    ref = api(f"/git/ref/tags/{tag}", missing=True)
    if ref is None:
        return None
    require(ref.get("ref") == f"refs/tags/{tag}", "GitHub returned a different tag reference")
    obj = ref["object"]
    seen = set()
    while obj.get("type") == "tag":
        sha = obj["sha"]
        require(SHA.fullmatch(sha) is not None and sha not in seen, "invalid nested annotated tag")
        seen.add(sha)
        annotated = api(f"/git/tags/{sha}")
        require(annotated.get("sha") == sha, "annotated tag identity mismatch")
        obj = annotated["object"]
    require(obj.get("type") == "commit" and SHA.fullmatch(obj["sha"]) is not None, "release tag does not resolve to a commit")
    return obj["sha"]


def checked_release(tag: str, notes: str) -> dict | None:
    # List releases too: the by-tag endpoint can omit a draft release.
    matches = [release for release in pages("/releases") if release.get("tag_name") == tag]
    require(len(matches) <= 1, "conflicting GitHub Release records")
    by_tag = api(f"/releases/tags/{tag}", missing=True)
    if not matches:
        require(by_tag is None, "inconsistent GitHub Release lookup")
        return None
    release = matches[0]
    require(by_tag is not None and by_tag.get("id") == release.get("id") and release.get("draft") is False and
            release.get("prerelease") is False and bool(release.get("published_at")) and release.get("name") == tag and
            release.get("body") == notes and release.get("html_url") == f"https://github.com/{REPOSITORY}/releases/tag/{tag}",
            "existing GitHub Release conflicts with the verified candidate")
    return release


def publish(root: Path) -> dict:
    commit, evidence_hash, local_mac = authorize(root)
    require(os.environ.get("VERIFIED_RELEASE_COMMIT") == commit and
            os.environ.get("VERIFIED_EVIDENCE_HASH") == evidence_hash and
            os.environ.get("VERIFIED_MAC_MODE") == ("local" if local_mac else "hosted"),
            "verified candidate or gate evidence changed before publication")
    tag, notes = release_metadata(root, commit)
    existing_tag = tag_commit(tag)
    existing_release = checked_release(tag, notes)
    require(existing_tag in (None, commit) and (existing_release is None or existing_tag == commit),
            "existing release tag conflicts with the verified candidate")
    if existing_release is None:
        for published in pages("/releases"):
            if published.get("draft") is False and published.get("prerelease") is False and published.get("published_at"):
                published_tag = published["tag_name"]
                require(published_tag.startswith("v") and version_parts(published_tag[1:]) < version_parts(tag[1:]),
                        "refusing to publish an older or conflicting stable release")
        if existing_tag is None:
            api("/git/refs", payload={"ref": f"refs/tags/{tag}", "sha": commit})
        require(tag_commit(tag) == commit, "release tag readback does not match the verified candidate")
        api("/releases", payload={"tag_name": tag, "target_commitish": commit, "name": tag, "body": notes,
                                  "draft": False, "prerelease": False, "generate_release_notes": False, "make_latest": "true"})
    release = checked_release(tag, notes)
    require(release is not None and tag_commit(tag) == commit, "published GitHub Release readback failed")
    latest = api("/releases/latest")
    latest_tag = latest.get("tag_name")
    require(latest.get("draft") is False and latest.get("prerelease") is False and
            latest.get("name") == latest_tag and bool(latest.get("published_at")),
            "stable release discovery returned conflicting release metadata")
    if latest.get("id") != release["id"] or latest_tag != tag:
        # An already published historical candidate is still an idempotent
        # success when the official endpoint points to a genuine newer release.
        require(existing_release is not None and latest.get("id") != release["id"] and
                isinstance(latest_tag, str) and latest_tag.startswith("v") and
                version_parts(latest_tag[1:]) > version_parts(tag[1:]),
                "stable release discovery did not return the verified release or a newer stable release")
        newer = checked_release(latest_tag, latest["body"])
        require(newer is not None and newer["id"] == latest.get("id") and tag_commit(latest_tag) is not None,
                "stable release discovery returned a conflicting newer release")
    else:
        require(latest.get("body") == notes, "stable release discovery returned conflicting release metadata")
    return {"tag": tag, "commit": commit, "releaseId": release["id"], "url": release["html_url"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("product_root", type=Path)
    parser.add_argument("operation", choices=("report", "authorize", "publish"))
    args = parser.parse_args()
    try:
        root = args.product_root.resolve()
        if args.operation == "report":
            candidate = git(root, "rev-parse", "HEAD").decode().strip()
            base = previous_stable(root, candidate)
            print(readiness.report(candidate, base, readiness.impact(root, base, candidate)))
        elif args.operation == "authorize":
            commit, evidence_hash, local_mac = authorize(root)
            with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
                output.write("mac_mode=" + ("local" if local_mac else "hosted") + "\n")
                output.write(f"commit={commit}\nevidence_hash={evidence_hash}\n")
            print(f"Authorized release verification for {commit}")
        else:
            print(json.dumps(publish(root)))
    except (DraftError, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise SystemExit(f"Release pipeline stopped: {error}") from None


if __name__ == "__main__":
    main()
