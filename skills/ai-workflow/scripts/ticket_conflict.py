#!/usr/bin/env python3
"""Diagnose a stale ticket candidate without modifying either checkout."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys

sys.dont_write_bytecode = True
from ticket_workspace import (
    WorkspaceError, absolute_path, checkout, exact_commit, git, git_text,
    local_branch, overlaps, registered_worktrees, require, string_list,
)


def relative_path(value: object) -> PurePosixPath:
    require(isinstance(value, str) and bool(value), "path must be a nonempty string")
    path = PurePosixPath(value)
    require(not path.is_absolute() and str(path) == value and
            all(part not in ("..", ".", ".git") for part in path.parts) and bool(path.parts),
            "path must be canonical and repository-relative")
    return path


def path_list(values: bytes) -> set[PurePosixPath]:
    return {relative_path(os.fsdecode(value)) for value in values.split(b"\0") if value}


def covered(path: PurePosixPath, claims: set[PurePosixPath]) -> bool:
    # Ownership requires exact spelling; collision analysis treats case aliases
    # conservatively even when this host has case-sensitive filesystems.
    return any(path.parts[:len(claim.parts)] == claim.parts for claim in claims)


def describe_paths(paths: set[PurePosixPath]) -> list[str]:
    return sorted(map(str, paths))


def occupied(root: Path, path: PurePosixPath) -> bool:
    location = root / path
    return location.exists() or location.is_symlink() or any(
        parent != root and (parent.is_symlink() or (parent.exists() and not parent.is_dir()))
        for parent in location.parents if parent.is_relative_to(root)
    )


def is_ancestor(root: Path, first: str, second: str) -> bool:
    check = subprocess.run(
        ["git", "-C", str(root), "merge-base", "--is-ancestor", first, second],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}, check=False,
    )
    require(check.returncode in (0, 1), "cannot determine Git ancestry")
    return check.returncode == 0


def patch_applies(root: Path, patch: bytes) -> bool:
    if not patch:
        return True
    check = subprocess.run(
        ["git", "-C", str(root), "apply", "--check", "--binary", "--whitespace=nowarn"],
        input=patch, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}, check=False,
    )
    return check.returncode == 0


def plan(snapshot: dict) -> dict:
    require(isinstance(snapshot, dict), "conflict snapshot must be an object")
    required = {
        "repositoryRoot", "integrationBranch", "integrationHead", "ticketRoot",
        "ticketBranch", "ticketBase", "ticketHead", "protectedBranches",
        "ownedPaths", "resolution",
    }
    require(set(snapshot) == required, "conflict snapshot fields differ from the expected schema")
    root = absolute_path(snapshot["repositoryRoot"])
    ticket_root = absolute_path(snapshot["ticketRoot"])
    require(not overlaps(root, ticket_root), "ticket workspace must be distinct")
    branch = local_branch(root, snapshot["integrationBranch"])
    ticket_branch = local_branch(root, snapshot["ticketBranch"])
    require(branch.casefold() != ticket_branch.casefold(), "ticket and integration branches must differ")
    protected = string_list(snapshot, "protectedBranches")
    require(bool(protected), "protected branch evidence is required")
    for name in protected:
        local_branch(root, name)
    for target in git_text(root, "for-each-ref", "--format=%(symref)", "refs/remotes").splitlines():
        if target.startswith("refs/remotes/"):
            components = target.removeprefix("refs/remotes/").split("/")
            protected.extend("/".join(components[i:]) for i in range(1, len(components)))
    forbidden = {name.casefold() for name in protected}
    require(branch.casefold() not in forbidden and ticket_branch.casefold() not in forbidden,
            "protected branch cannot be used for a ticket or integration")
    integration_head = exact_commit(root, snapshot["integrationHead"])
    base = exact_commit(root, snapshot["ticketBase"])
    ticket_head = exact_commit(root, snapshot["ticketHead"])
    common = checkout(root, branch, integration_head)
    registered = registered_worktrees(root)
    require(root in registered and ticket_root in registered, "both worktrees must be registered")
    require(checkout(ticket_root, ticket_branch, ticket_head, clean=False) == common,
            "ticket workspace belongs to a different repository")
    require(not git(ticket_root, "diff", "--cached", "--name-only", "-z"), "staged changes require Exception")
    if ticket_head != base:
        require(git_text(root, "rev-list", "--parents", "-n", "1", ticket_head).split()
                == [ticket_head, base], "unexpected committed ticket ancestry")
        require(not git(ticket_root, "status", "--porcelain=v1", "-z", "--untracked-files=all",
                        "--ignore-submodules=none"), "committed candidate has unexplained pending changes")
    require(is_ancestor(root, base, integration_head), "unexpected integration ancestry")
    if ticket_head != base:
        require(not is_ancestor(root, ticket_head, integration_head),
                "candidate already reachable from integration; recover integration evidence")

    claims = {relative_path(path) for path in string_list(snapshot, "ownedPaths")}
    tracked = path_list(git(ticket_root, "diff", "--name-only", "-z", "--no-renames",
                            "--no-ext-diff", "--ignore-submodules=none", base, "--"))
    untracked = path_list(git(ticket_root, "ls-files", "--others", "--exclude-standard", "-z"))
    changed = tracked | untracked
    require(all(covered(path, claims) for path in changed), "unrelated changes require Exception")
    for checkout_root in (root, ticket_root):
        for entry in git(checkout_root, "ls-files", "--stage", "-z").split(b"\0"):
            if entry.startswith(b"160000 "):
                module = relative_path(os.fsdecode(entry.split(b"\t", 1)[1]))
                require(not any(overlaps(module, path) for path in changed),
                        "changed submodule requires separate evidence")

    incoming = path_list(git(root, "diff", "--name-only", "-z", "--no-renames",
                             "--no-ext-diff", base, integration_head, "--"))
    collision = {path for path in untracked if occupied(root, path)}
    overlapping = {path for path in changed if any(overlaps(path, item) for item in incoming)} | collision
    patch = git(ticket_root, "diff", "--binary", "--full-index", "--no-renames",
                "--no-ext-diff", "--no-textconv", "--ignore-submodules=none", base, "--")
    resolution = snapshot["resolution"]
    if base == integration_head:
        require(resolution is None, "no stale conflict exists")
        classification, action = "current", "continue"
    elif patch_applies(root, patch) and not collision:
        require(resolution is None, "no evidenced conflict requires resolution")
        classification = "stale-compatible"
        action = "synchronize" if ticket_head == base and not overlapping else "replacement"
    else:
        classification = "conflict"
        action = "analyze" if overlapping else "exception"
        if resolution is not None:
            require(isinstance(resolution, dict) and set(resolution) == {"intent", "evidence", "affectedPaths"},
                    "resolution proposal needs intent, evidence and affectedPaths")
            intent = resolution["intent"]
            require(intent in ("compatible", "approved", "undecided"), "unknown conflict intent")
            evidence = string_list(resolution, "evidence")
            affected = {relative_path(path) for path in string_list(resolution, "affectedPaths")}
            if not overlapping or intent == "undecided" or not evidence or not all(
                item.strip() for item in evidence
            ) or not overlapping <= affected <= changed or not all(
                covered(path, claims) for path in affected
            ):
                action = "exception"
            else:
                action = "replacement"
    return {
        "classification": classification, "nextAction": action,
        "integrationHead": integration_head, "ticketHead": ticket_head,
        "changedPaths": describe_paths(changed), "overlappingPaths": describe_paths(overlapping),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(plan(json.loads(args.snapshot.read_text())), indent=2))
    except (WorkspaceError, OSError, UnicodeError, ValueError, TypeError) as error:
        parser.exit(1, f"ticket conflict planning failed: {error}\n")


if __name__ == "__main__":
    main()
