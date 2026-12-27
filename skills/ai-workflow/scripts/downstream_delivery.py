"""Resolve one observed step per approved downstream migration. No remote calls."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True

from draft_delivery import sha
from downstream_plan import (PRODUCT, REPAIR_ASSETS, SetupError, content_hash, digest, git, migration,
                             read_target, require, required_text, unique_keys)
from home_migration import authorized, check
from permission_guard import check_home_self
from setup_permissions import atomic_write


def validate_pull(row, live):
    """Check the original PR for both normal delivery and rollback read-back."""
    pull = live["pullRequest"]
    require(type(pull["number"]) is int and pull["number"] > 0
            and pull["repository"] == pull["headRepository"] == row["repository"]
            and pull["draft"] is False
            and all(pull[k] == row[k] for k in ("title", "body", "base", "branch", "method")),
            "PR identity, metadata or merge method changed")
    if pull["state"] == "MERGED":
        require(live["branchTip"] in (None, sha(pull, "tip"))
                and sha(pull, "mergeCommit") != row["tip"] and pull["resultVerified"] is True
                and pull["checks"] in ("passed", "not-configured")
                and pull["reviews"] in ("approved", "not-required"), "unverified merge")


def guard_operation(launch, row, permission, domain=None, tool=None):
    home = Path(launch["root"])
    key = row["selector"]
    if key == ".":
        require(not row["route"] and row["root"] == launch["root"]
                and row["repository"] == launch["repository"], "invalid launch target")
        authorized(home, launch, key, "read")
        check_home_self(home, {"reasons": []}, domain, tool, None, False)
    else:
        guard = check(home, key, permission, domain, tool, require_setup=False)
        require(not guard["operationBlocked"] and guard["route"] == row["route"], "permission denied")


def advance(launch, row, live, pin, apply):
    name, key = row["repository"], row["selector"]
    home = Path(launch["root"])
    current = authorized(home, launch, key, "read")
    require(name == current["repository"] != PRODUCT and (key == "." or current["permissionLevel"] == "Full")
            and current["route"] == row["route"] and current["root"] == row["root"], "route drift")
    root = Path(current["root"])

    def result(action, permission, *argv, domain=None, tool=None, **fields):
        guard_operation(launch, row, permission, domain, tool)
        return dict(repository=name, action=action, argv=list(argv), **fields)

    base, tip, branch = row["base"], row["tip"], row["branch"]
    require(live["complete"] is True and live["repository"] == name, "missing remote evidence")
    dependencies = row["dependencies"]
    homes = [Path(hop["home"]["root"]) for hop in current["route"]]
    require(migration.run_snapshot(root, homes, dependencies["review"], name) == dependencies,
            "Run dependencies changed")
    head = git(root, "rev-parse", "HEAD").decode().strip()
    local = git(root, "symbolic-ref", "--short", "HEAD").decode().strip()
    pull = live["pullRequest"]
    if pull is not None:
        validate_pull(row, live)
    returned = local == base and pull and pull["state"] == "MERGED"
    rollback = live.get("rollback")
    if rollback is not None:
        require(returned and type(rollback["originalPR"]) is int
                and rollback["state"] == "MERGED" and rollback["approved"] is True
                and rollback["verified"] is True and required_text(rollback, "evidence")
                and name == rollback["repository"]
                and base == rollback["base"]
                and type(rollback["number"]) is int and rollback["number"] > 0
                and rollback["number"] != pull["number"] == rollback["originalPR"]
                and sha(pull, "mergeCommit") == rollback["originalCommit"]
                and head == live["baseTip"] == sha(rollback, "mergeCommit")
                and not git(root, "status", "--porcelain", "--untracked-files=all"),
                "unverified rollback PR")
        git(root, "merge-base", "--is-ancestor", pull["mergeCommit"], head)
        candidate = sha(pull, "tip")
        require(git(root, "rev-list", "--parents", "-n", "1", candidate).decode().split() == [candidate, tip]
                and not git(root, "diff", "--name-only", candidate, pull["mergeCommit"])
                and git(root, "log", "-1", "--format=%B", candidate).decode().strip() == row["title"],
                "original delivery drift")
        for change in row["changes"]:
            path = change["path"]
            actual = git(root, "show", candidate + ":" + path) if git(root, "ls-tree", candidate, "--", path) else None
            require(content_hash(actual) == change["afterHash"], "unverified delivered settings")
        require(head != pull["mergeCommit"]
                and not git(root, "diff", "--name-only", tip, head, "--", *[c["path"] for c in row["changes"]]),
                "original settings not restored")
        return result("retained", "read", rollbackPR=rollback["number"], mergeCommit=head)
    if returned:
        require(head == live["baseTip"] and not git(root, "status", "--porcelain", "--untracked-files=all"),
                "local base drift")
        git(root, "merge-base", "--is-ancestor", sha(pull, "mergeCommit"), head)
        head = sha(pull, "tip")
    elif local == base:
        if (head == tip == live["baseTip"] and live["branchTip"] is None and pull is None
                and git(root, "for-each-ref", "--format=%(objectname)", "refs/heads/" + branch).decode().strip() == tip
                and not git(root, "status", "--porcelain", "--untracked-files=all")):
            return result("retained", "read")
        require(head == tip == live["baseTip"] and live["branchTip"] is None and live["pullRequest"] is None
                and not git(root, "status", "--porcelain", "--untracked-files=all")
                and not git(root, "for-each-ref", "--format=%(refname)", "refs/heads/" + branch),
                "unexpected branch, PR or changes before migration")
        return result("create-branch", "branch", "git", "switch", "-c", branch, tip, tool="git")
    require(returned or local == branch, "unexpected checkout")
    paths = {item["path"]: item for item in row["changes"]}
    require(len(paths) == len(row["changes"]) and paths and paths.keys() <= {
        str(path) for path in (*REPAIR_ASSETS, migration.TRACKER, migration.AGENTS, migration.CONTRACT_PATH)
    }, "invalid paths")
    committed = head != tip
    if committed:
        require(git(root, "rev-list", "--parents", "-n", "1", head).decode().split() == [head, tip]
                and not git(root, "status", "--porcelain", "--untracked-files=all"),
                "unexpected commit or dirty checkout")
    else:
        require(live["baseTip"] == tip and live["branchTip"] is None and live["pullRequest"] is None,
                "unexpected remote before commit")
    endpoint = [head] if returned else []
    changed = set(git(root, "diff", "--no-renames", "--name-only", "-z", tip, *endpoint).decode().split("\0")[:-1])
    changed.update(git(root, "ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")[:-1])
    require(changed <= paths.keys(), "unrelated changes")
    modes = {}
    for entry in git(root, "ls-tree", "-z", tip, "--", *paths).split(b"\0"):
        if entry:
            metadata, path = entry.decode().split("\t")
            modes[path] = metadata.split()[0]
    expected = {key for key, item in paths.items() if item["beforeHash"] != item["afterHash"]}
    pending = []
    for path, item in paths.items():
        after = None if item["content"] is None else item["content"].encode()
        require(content_hash(after) == item["afterHash"]
                and (after is None) == (path == str(migration.CONTRACT_PATH)), "invalid migration content")
        actual = content_hash(read_target(root, Path(path)))
        if actual is not None:
            mode = "100755" if (root / path).stat().st_mode & 0o111 else "100644"
            require(mode == modes.get(path, "100644"), "mode drift")
        if actual != item["afterHash"]:
            require(not committed and actual == item["beforeHash"], "content drift")
            pending.append((path, after))
    if pending:
        require(live["verification"] is None and not git(root, "diff", "--cached", "--name-only"),
                "unexpected prior stage or verification")
        step = result("apply", "write", paths=[name for name, _ in pending])
        if not apply:
            return step
        for path, after in pending:
            require(content_hash(read_target(root, Path(path))) == paths[path]["beforeHash"], "write drift")
            if after is None:
                (root / path).unlink()
            else:
                atomic_write(root / path, after)
        return advance(launch, row, live, pin, False)

    require(changed == expected, "missing or extra changes")
    migration.validate_setup(root, row["remote"])
    require(migration.discover(root)["completeVerification"] == row["verification"], "verification drift")
    verification = live["verification"]
    if verification is None:
        return result("verify", "test", command=row["verification"])
    require(verification["planHash"] == pin and verification["repository"] == name
            and verification["command"] == row["verification"] and verification["outcome"] == "pass"
            and verification["reviewed"] is True and required_text(verification, "evidence"),
            "missing verification or review")
    if not committed and not git(root, "diff", "--cached", "--name-only"):
        return result("stage", "commit", "git", "add", "--", *paths, tool="git")
    if not returned:
        staged = git(root, "diff", "--cached", "--no-renames", "--name-only", "-z", tip)
        require(set(staged.decode().split("\0")[:-1]) == expected, "incomplete staged scope")
    for path, item in paths.items():
        if item["content"] is not None:
            mode = git(root, "ls-files", "--stage", "--", path).decode().split(" ")[0]
            require(mode == modes.get(path, "100644")
                    and content_hash(git(root, "show", ":" + path)) == item["afterHash"], "index drift")
    if not committed:
        require(not git(root, "diff", "--name-only") and
                not git(root, "ls-files", "--others", "--exclude-standard"), "partial stage")
        return result("commit", "commit", "git", "commit", "-m", row["title"], tool="git")
    if returned:
        for path, item in paths.items():
            if item["content"] is not None:
                require(content_hash(git(root, "show", head + ":" + path)) == item["afterHash"],
                        "unexpected delivered content")
    require(git(root, "log", "-1", "--format=%B", head).decode().strip() == row["title"], "commit drift")
    if live["branchTip"] is None and live["pullRequest"] is None:
        require(live["baseTip"] == tip, "base changed")
        return result("push", "push", "git", "push", "--", row["remote"], f"{head}:refs/heads/{branch}",
                      domain="github.com", tool="git")
    def remote(action, *argv, **fields):
        return result(action, "pr", *argv, domain="api.github.com", tool="gh", **fields)

    if pull is None:
        require(live["baseTip"] == tip and live["branchTip"] == head, "unexpected remote ref")
        return remote("create-pr", "gh", "pr", "create", "--repo", name, "--base", base,
                      "--head", branch, "--title", row["title"], "--body", row["body"])
    number = pull["number"]
    require(pull["tip"] == head, "PR head changed")
    if pull["state"] == "MERGED":
        require(sha(live, "baseTip") != tip
                and (live["baseTip"] == pull["mergeCommit"] or pull.get("onBase") is True),
                "unverified merge base")
        merged = pull["mergeCommit"]
        health = live.get("postMerge")
        if health is not None:
            require(health["commit"] == merged and required_text(health, "evidence")
                    and health["outcome"] in ("passed", "failed"), "ambiguous post-merge result")
            if health["outcome"] == "failed":
                return remote("rollback-pr", originalPR=f"{name}#{number}", mergeCommit=merged,
                              restoreFrom=tip, base=base, baseTip=live["baseTip"],
                              paths=sorted(expected), approvalRequired=True)
        return remote("complete", number=number, mergeCommit=merged)
    require(live["baseTip"] == tip and live["branchTip"] == head and pull["state"] == "OPEN"
            and pull.get("mergeCommit") is None and type(pull["mergeable"]) is bool,
            "unexpected PR state or ref")
    require(pull["checks"] in ("passed", "not-configured", "pending", "failed")
            and pull["reviews"] in ("approved", "not-required", "pending"),
            "failed or unknown checks or reviews")
    if pull["checks"] == "failed":
        run = live["failedRun"]
        require(run["repository"] == name and run["tip"] == head and type(run["number"]) is int
                and run["number"] == number and type(run["id"]) is int and run["id"] > 0,
                "failed check does not match this PR")
        return remote("failed-checks", run=run["id"], evidence=required_text(run, "evidence"))
    if "pending" in (pull["checks"], pull["reviews"]) or not pull["mergeable"]:
        return remote("wait-for-checks")
    require(row["method"] in ("merge", "rebase", "squash"), "invalid merge method")
    return remote("merge", "gh", "pr", "merge", str(number), "--repo", name,
                  "--" + row["method"], "--match-head-commit", head)



def evaluate(approved, observations, pin, apply=None):
    batch = approved["batch"]
    require(approved["action"] == "approved" and required_text(approved, "reference")
            and approved["planHash"] == pin == digest(batch)
            and batch["activation"]["action"] == "activation-verified", "unapproved or stale batch")
    rows = batch["repositories"]
    keys = {row["selector"] for row in rows}
    require(rows and len(rows) == len(keys) == len({row["repository"].casefold() for row in rows})
            and (apply is None or apply in keys), "invalid downstream targets")
    results = {}
    for row in rows:
        key = row["selector"]
        if any(results[dependency]["action"] != "complete" for dependency in row["requires"]):
            results[key] = dict(repository=row["repository"], action="paused", reason="prerequisites")
            continue
        try:
            results[key] = advance(batch["launch"], row, observations[key], pin, key == apply)
        except (SetupError, KeyError, TypeError, AttributeError, OSError, RuntimeError, ValueError) as error:
            results[key] = dict(repository=row["repository"], action="blocked", reason=str(error))
    return dict(planHash=pin, repositories=results,
                complete=all(item["action"] == "complete" for item in results.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("approved", type=Path)
    parser.add_argument("observations", type=Path)
    parser.add_argument("--plan-hash", required=True)
    parser.add_argument("--apply-files")
    args = parser.parse_args()
    os.environ["GIT_OPTIONAL_LOCKS"] = "0"
    try:
        inputs = [json.loads(path.read_bytes(), object_pairs_hook=unique_keys)
                  for path in (args.approved, args.observations)]
        print(json.dumps(evaluate(*inputs, args.plan_hash, args.apply_files), sort_keys=True))
    except (KeyError, AttributeError, TypeError, ValueError, OSError) as error:
        raise SystemExit(f"Invalid downstream delivery: {error}") from None
