#!/usr/bin/env python3
"""Resolve one approved repository pointer without changing either checkout."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True

from configure_repository import (
    REMOTE_NAME, SetupError, ensure_safe_target, navigation,
)
from validate_setup import REMOTE_NAME as CONFIGURED_REMOTE, TRACKER_REPOSITORY, TRACKER


def identity(root: Path) -> str:
    checkout = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
        capture_output=True, text=True,
    )
    if checkout.returncode or Path(checkout.stdout.rstrip("\n")).resolve() != root:
        raise SetupError("expected an exact Git worktree root")
    for name in ("AGENTS.md", "CLAUDE.md", "docs/agents/issue-tracker.md",
                 "docs/agents/domain.md", ".gitignore", ".agents/project-contract.md"):
        ensure_safe_target(root, root / name)
    config = (root / "docs/agents/issue-tracker.md").read_text(encoding="utf-8")
    repos = TRACKER_REPOSITORY.findall(config)
    remotes = CONFIGURED_REMOTE.findall(config)
    if TRACKER.findall(config) != ["GitHub"] or len(repos) != 1 or len(remotes) != 1:
        raise SetupError("expected one unambiguous GitHub tracker and remote")
    remote = remotes[0]
    if not REMOTE_NAME.fullmatch(remote) or remote.startswith("-"):
        raise SetupError("invalid configured remote name")
    check = subprocess.run(
        [sys.executable, "-B", str(Path(__file__).with_name("validate_setup.py")),
         str(root), "--require-contract", "--require-github", "--remote-name", remote],
        capture_output=True, text=True,
    )
    if check.returncode:
        raise SetupError(f"invalid setup or remote mismatch at {root}: {check.stdout.strip()}")
    return repos[0]


def resolve(root: Path, alias: str | None) -> dict[str, str]:
    root = root.resolve(strict=True)
    source = identity(root)
    agents = root / "AGENTS.md"
    pointers = navigation(agents.read_text(encoding="utf-8")) if agents.exists() else {}
    if not pointers:
        if alias is not None:
            raise SetupError("standalone repository has no target pointers")
        return {"mode": "standalone", "root": str(root), "repository": source}
    if not alias or alias not in pointers:
        raise SetupError("Home Repo requires one known --target alias")
    path, expected = pointers[alias]
    target = (root / Path(path).expanduser()).resolve(strict=True)
    if target == root or expected.casefold() == source.casefold():
        raise SetupError("Home Repo cannot point to itself")
    if identity(target).casefold() != expected.casefold():
        raise SetupError("target repository does not match the Home Repo pointer")
    return {"mode": "home", "root": str(target), "repository": expected}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--target", action="append", default=[])
    args = parser.parse_args()
    try:
        if len(args.target) > 1:
            raise SetupError("Fast or standalone resolution requires at most one --target selector")
        print(json.dumps(resolve(args.root, args.target[0] if args.target else None)))
    except (SetupError, OSError, ValueError, RuntimeError) as exc:
        raise SystemExit(f"Project resolution failed: {exc}") from exc
