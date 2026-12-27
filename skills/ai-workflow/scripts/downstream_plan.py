"""Preview one exact downstream batch after local product activation. Never write."""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True

from draft_delivery import digest, required_text
from feature_delivery import PRODUCT
from home_migration import REPAIR_ASSETS, SKILLS, SetupError, inventory, migration, migration_args, read_target
from product_activation import activate
from product_release import require
from run_version import repository_bindings, retained_package
from workflow_version import STORE, git

SOURCE = SKILLS.parent


def unique_keys(pairs):
    require(len(dict(pairs)) == len(pairs), "duplicate planning input")
    return dict(pairs)


def content_hash(data):
    return None if data is None else "sha256:" + hashlib.sha256(data).hexdigest()


def change(path, before, after):
    name = str(path)
    left, right = [(value or b"").decode().splitlines(keepends=True) for value in (before, after)]
    patch = difflib.unified_diff(left, right, "/dev/null" if before is None else "a/" + name,
                                 "/dev/null" if after is None else "b/" + name)
    return dict(path=name, beforeHash=content_hash(before), afterHash=content_hash(after),
                content=None if after is None else after.decode(), diff="".join(patch))


def repository_plan(row, entry, activation, previous):
    require(isinstance(entry, dict), "invalid selection")
    entry = entry.copy()
    depends = entry.pop("requires", [])
    require(isinstance(depends, list) and all(isinstance(key, str) for key in depends)
            and len(set(depends)) == len(depends), "invalid prerequisites")
    require(not set(entry) - {
        "branch", "base", "method", "dependencyReview", "agentsFile", "trackerFile", "reviewFile"
    } and all(isinstance(value, str) and value.strip() for value in entry.values()), "invalid selection entry")
    root = Path(row["root"])
    route = row["readPermission"]
    branch, base, method = (required_text(entry, key) for key in ("branch", "base", "method"))
    require(method in ("squash", "merge", "rebase") and branch != base, "invalid merge plan")
    for name in (branch, base):
        require(not name.startswith("-") and git(root, "check-ref-format", "--branch", name).decode().strip() == name,
                "invalid branch name")
    require(not git(root, "status", "--porcelain", "--untracked-files=all")
            and git(root, "symbolic-ref", "--short", "HEAD").decode().strip() == base
            and not git(root, "for-each-ref", "--format=%(refname)", "refs/heads/" + branch),
            "expected a clean checkout of the confirmed base and an unused branch")
    policy = migration.discover(root)
    args = migration_args(entry, route)
    dependencies = migration.run_snapshot(root, args.run_root, args.dependency_review, row["repository"])
    changes = []
    tracker = migration.read_text(root / migration.TRACKER)
    updated = migration.migrate_github_tracker(tracker)
    migration_token = None
    if policy["legacyContract"]:
        legacy = migration.build_plan(args)
        require(legacy and legacy["proposed"][migration.TRACKER] == updated,
                "include the exact generated tracker migration in the reviewed draft")
        migration_token = legacy["token"]
        for path in (migration.AGENTS, migration.CONTRACT_PATH):
            after = legacy["proposed"][path]
            changes.append(change(path, read_target(root, path), after.encode() if after is not None else None))
    else:
        require(not (args.agents_file or args.review_file or args.tracker_file),
                "unexpected legacy drafts for a native project policy")
    if updated != tracker:
        changes.append(change(migration.TRACKER, tracker.encode(), updated.encode()))
    for path in REPAIR_ASSETS:
        before = read_target(root, path)
        after = read_target(SOURCE, path)
        require(after and after == git(SOURCE, "show", "HEAD:" + str(path)), "unverified release asset")
        if before != after:
            if before is not None:
                require(git(SOURCE, "show", previous["sourceCommit"] + ":" + str(path)) == before,
                        "custom repair asset needs review")
            changes.append(change(path, before, after))
    require(changes, "no approved changes")
    return dict(selector=row["selector"], repository=row["repository"], root=str(root), route=route["route"],
                remote=policy["git"]["remote"], base=base, branch=branch, method=method,
                tip=git(root, "rev-parse", "HEAD").decode().strip(), changes=changes,
                previousVersion=previous, migrationToken=migration_token, sourceHashes=row["sourceHashes"], dependencies=dependencies,
                verification=policy["completeVerification"],
                title="Update AI Workflow to v" + activation["active"]["version"],
                body="Synchronize reviewed AI Workflow settings and issue repair assets for v"
                     + activation["active"]["version"] + ".",
                requires=depends, operations=["create-branch", "apply", "verify", "commit", "push",
                                            "create-pr", "merge", "retry-up-to-three", "restore-owned",
                                            "save-repository-version"])


def plan(home, observation, codex_home, selection, approval=None):
    activation = activate(observation, SOURCE, codex_home, None)
    require(activation["action"] == "activation-verified", "unverified local activation")
    require(isinstance(selection, dict), "expected selector map")
    pins = repository_bindings(codex_home / STORE)
    report = inventory(home)
    require(set(selection) <= {row["selector"] for row in report["repositories"]}, "unknown selector")
    repositories, blocked = [], {}
    for row in report["repositories"]:
        selector = row["selector"]
        if selector not in report["groups"]["needs-migration"] or row["repository"].casefold() == PRODUCT:
            continue
        try:
            previous = pins.get(row["repository"].casefold(), activation["previous"])
            retained_package(codex_home, previous, "ai-workflow")
            repositories.append(repository_plan(row, selection.get(selector, {}), activation, previous))
        except (SetupError, ValueError, RuntimeError, OSError) as error:
            blocked[selector] = str(error)
    # Bind a topological order. An unavailable prerequisite blocks only its subtree.
    pending, repositories = repositories, []
    done = set()
    while pending:
        ready = [row for row in pending if set(row["requires"]) <= done]
        if not ready:
            for row in pending:
                blocked[row["selector"]] = "missing or cyclic migration prerequisite"
            break
        repositories.extend(ready)
        done.update(row["selector"] for row in ready)
        pending = [row for row in pending if row["selector"] not in done]
    batch = dict(launch=report["launch"], activation=activation, repositories=repositories,
                 codexHome=str(codex_home.resolve(strict=True)))
    result = dict(batch=batch, blocked=blocked, groups=report["groups"],
                  planHash=digest(batch) if repositories else None,
                  action="approval-required" if repositories else "no-pr")
    if approval is not None:
        require(repositories and approval["planHash"] == result["planHash"], "stale downstream batch")
        result.update(action="approved", reference=required_text(approval, "reference"))
    return result


if __name__ == "__main__":
    def load(path):
        return json.loads(path.read_bytes(), object_pairs_hook=unique_keys)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("home", type=Path)
    for name in ("observation", "codex-home", "selection", "approval"):
        parser.add_argument("--" + name, type=Path, required=name != "approval")
    args = parser.parse_args()
    os.environ["GIT_OPTIONAL_LOCKS"] = "0"
    try:
        print(json.dumps(plan(args.home.resolve(strict=True), load(args.observation),
                              args.codex_home, load(args.selection),
                              load(args.approval) if args.approval else None),
                         sort_keys=True, ensure_ascii=False))
    except (SetupError, RuntimeError, ValueError, KeyError, AttributeError, TypeError, OSError) as error:
        raise SystemExit(f"Downstream planning blocked: {error}") from None
