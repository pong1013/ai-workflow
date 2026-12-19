#!/usr/bin/env python3
"""Plan isolated ticket worktrees and local fast-forwards using read-only Git evidence."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess


class WorkspaceError(Exception):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise WorkspaceError(message)


def git(root: Path, *args: str) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
        check=False,
    )
    if result.returncode:
        raise WorkspaceError(f"Git evidence unavailable for {' '.join(args)}")
    return result.stdout


def git_text(root: Path, *args: str) -> str:
    return git(root, *args).decode().rstrip("\n")


def absolute_path(value: object) -> Path:
    require(isinstance(value, str) and bool(value), "workspace path must be a string")
    path = Path(value)
    require(path.is_absolute() and str(path) == value and path.resolve() == path,
            "workspace path must be absolute, canonical and disallow symlink aliases")
    return path


def overlaps(first: Path, second: Path) -> bool:
    # Conservatively treat case variants as aliases, including on case-sensitive hosts.
    left = tuple(part.casefold() for part in first.parts)
    right = tuple(part.casefold() for part in second.parts)
    return left[:len(right)] == right or right[:len(left)] == left


def local_branch(root: Path, value: object) -> str:
    require(isinstance(value, str) and bool(value) and not value.startswith("-"),
            "invalid local branch")
    require(git_text(root, "check-ref-format", "--branch", value) == value,
            "branch must preserve its exact approved name")
    return value


def exact_commit(root: Path, value: object) -> str:
    require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value) is not None,
            "expected full commit object ID")
    require(git_text(root, "rev-parse", "--verify", f"{value}^{{commit}}") == value,
            "expected commit must identify an existing commit")
    return value


def checkout(root: Path, branch: str, head: str, *, clean: bool = True) -> Path:
    require(git_text(root, "rev-parse", "--show-toplevel") == str(root),
            "workspace must be the exact top-level checkout")
    require(git_text(root, "symbolic-ref", "--quiet", "HEAD") == f"refs/heads/{branch}",
            "checked-out branch differs from approval")
    require(git_text(root, "rev-parse", "--verify", "HEAD") == head,
            "checkout HEAD has drifted")
    # A clean status is insufficient when index flags deliberately hide edits.
    tracked = git(root, "ls-files", "-v", "-z").split(b"\0")
    require(not any(record.startswith(b"S ") or record[:1].islower()
                    for record in tracked if record),
            "skip-worktree or assume-unchanged index entries hide workspace evidence")
    if clean:
        require(not git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all",
                        "--ignore-submodules=none"), "workspace must be clean")
    require(not git(root, "ls-files", "--unmerged", "-z"), "unresolved index")
    for state in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-apply", "rebase-merge", "sequencer"):
        state_path = Path(git_text(root, "rev-parse", "--git-path", state))
        if not state_path.is_absolute():
            state_path = root / state_path
        require(not state_path.exists(), "unfinished Git operation")
    common_dir = Path(git_text(root, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    return common_dir.resolve(strict=True)


def registered_worktrees(root: Path) -> list[Path]:
    records = git(root, "worktree", "list", "--porcelain", "-z").split(b"\0")
    return [Path(os.fsdecode(record[9:])).resolve() for record in records
            if record.startswith(b"worktree ")]


def string_list(snapshot: dict, key: str) -> list[str]:
    values = snapshot.get(key)
    require(isinstance(values, list) and all(isinstance(value, str) and value for value in values),
            f"{key} must be a list of nonempty strings")
    require(len(set(values)) == len(values), f"{key} must contain unique values")
    return values


def plan(snapshot: dict) -> dict:
    require(isinstance(snapshot, dict), "workspace snapshot must be an object")
    required = {
        "repositoryRoot", "integrationBranch", "ticketRoot", "ticketBranch",
        "protectedBranches", "integrationHead", "ticketBase", "ticketHead", "phase",
        "approvedOperations", "verifiedCommit",
    }
    require(set(snapshot) == required, "workspace snapshot fields differ from the expected schema")
    root = absolute_path(snapshot["repositoryRoot"])
    ticket_root = absolute_path(snapshot["ticketRoot"])
    require(not overlaps(root, ticket_root), "ticket workspace must be isolated from integration")
    phase = snapshot["phase"]
    require(phase in ("prepare", "ready", "integrate"), "invalid workspace planning phase")
    branch = local_branch(root, snapshot["integrationBranch"])
    ticket_branch = local_branch(root, snapshot["ticketBranch"])
    require(branch.casefold() != ticket_branch.casefold(), "ticket and integration branches must differ")
    protected = string_list(snapshot, "protectedBranches")
    require(bool(protected), "protected branch evidence is required")
    for name in protected:
        local_branch(root, name)
    for target in git_text(root, "for-each-ref", "--format=%(symref)", "refs/remotes").splitlines():
        if target.startswith("refs/remotes/"):
            # Remote HEAD points to refs/remotes/<remote>/<branch>. A slash in remote
            # names makes this ambiguous, so retain all possible branch suffixes.
            components = target.removeprefix("refs/remotes/").split("/")
            protected.extend("/".join(components[i:]) for i in range(1, len(components)))
    forbidden = {name.casefold() for name in protected}
    require(branch.casefold() not in forbidden and ticket_branch.casefold() not in forbidden,
            "protected branch cannot be used for integration or a ticket")
    operations = string_list(snapshot, "approvedOperations")
    require(set(operations) <= {"create-ticket-worktree", "integrate-ticket-fast-forward"},
            "unrecognized approved operation")
    require("create-ticket-worktree" in operations, "ticket workspace approval evidence is required")
    integration_head = exact_commit(root, snapshot["integrationHead"])
    base = exact_commit(root, snapshot["ticketBase"])
    ticket_head = exact_commit(root, snapshot["ticketHead"])
    common = checkout(root, branch, integration_head)
    worktrees = registered_worktrees(root)
    require(root in worktrees, "integration checkout missing from Git worktrees")
    require(all(worktree == ticket_root or not overlaps(worktree, ticket_root)
                for worktree in worktrees), "ticket workspace overlaps another Git worktree")

    argv = None
    if phase == "prepare":
        require(snapshot["verifiedCommit"] is None, "no verified commit exists before creation")
        require(base == integration_head == ticket_head, "new ticket must start at integration HEAD")
        require(not ticket_root.exists() and ticket_root not in worktrees,
                "ticket workspace already exists or is registered")
        local_refs = git_text(root, "for-each-ref", "--format=%(refname:lstrip=2)", "refs/heads").splitlines()
        require(all(ref.casefold() != ticket_branch.casefold() for ref in local_refs),
                "ticket branch already exists")
        argv = ["git", "-C", str(root), "worktree", "add", "-b", ticket_branch,
                str(ticket_root), integration_head]
    else:
        require(ticket_root in worktrees, "ticket workspace is not registered in the repository")
        require(checkout(ticket_root, ticket_branch, ticket_head) == common,
                "ticket workspace belongs to a different repository")
        if phase == "ready":
            require(snapshot["verifiedCommit"] is None and ticket_head == base == integration_head,
                    "worker dispatch requires a clean ticket base at the current integration tip")
        else:
            require("integrate-ticket-fast-forward" in operations,
                    "local integration approval evidence is required")
            require(snapshot["verifiedCommit"] == ticket_head,
                    "ticket HEAD differs from the accepted commit")
            require(base == integration_head, "ticket base is stale; synchronize and reverify")
            require(git_text(root, "rev-list", "--parents", "-n", "1", ticket_head).split()
                    == [ticket_head, integration_head],
                    "integration requires one accepted ticket commit on the current integration tip")
            argv = ["git", "-C", str(root), "merge", "--ff-only", "--no-overwrite-ignore", ticket_head]

    return {"phase": phase, "argv": argv, "integrationHead": integration_head, "ticketHead": ticket_head}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    try:
        result = plan(json.loads(args.snapshot.read_text()))
        print(json.dumps(result, indent=2))
    except (WorkspaceError, OSError, UnicodeError, ValueError, TypeError) as error:
        parser.exit(1, f"ticket workspace planning failed: {error}\n")


if __name__ == "__main__":
    main()
