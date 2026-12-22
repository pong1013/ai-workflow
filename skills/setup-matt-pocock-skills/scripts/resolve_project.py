#!/usr/bin/env python3
"""Resolve a standalone checkout or explicit approved path through Home repositories."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode = True

from configure_repository import (
    REMOTE_NAME, SECRET_PATTERNS, SetupError, ensure_safe_target, navigation,
    git_remote_urls, github_repository,
)
from setup_permissions_handoff import require_identity_environment
from validate_setup import REMOTE_NAME as CONFIGURED_REMOTE, TRACKER_REPOSITORY, TRACKER

ALIAS = re.compile(r"[A-Za-z0-9_.-]+")
POLICY_PATH = Path(".agents/permissions.toml")


def identity(root: Path, *, require_setup: bool = True) -> str:
    require_identity_environment()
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
    if not require_setup:
        # Migration can repair obsolete Setup rules, but never a mismatched
        # tracker or conflicting fetch/push destination.
        if {github_repository(url) for url in git_remote_urls(root, remote)} != {repos[0]}:
            raise SetupError("tracker repository does not match the live Git remote")
        return repos[0]
    check = subprocess.run(
        [sys.executable, "-B", str(Path(__file__).with_name("validate_setup.py")),
         str(root), "--require-project-policy", "--require-github", "--remote-name", remote],
        capture_output=True, text=True,
    )
    if check.returncode:
        raise SetupError(f"invalid setup or remote mismatch at {root}: {check.stdout.strip()}")
    return repos[0]


def navigation_for(root: Path) -> dict[str, tuple[str, str]]:
    agents = root / "AGENTS.md"
    ensure_safe_target(root, agents)
    return navigation(agents.read_text(encoding="utf-8")) if agents.exists() else {}


def selector_parts(selector: str) -> list[str]:
    aliases = selector.split("/")
    if any(alias in {"", ".", ".."} or not ALIAS.fullmatch(alias) for alias in aliases):
        raise SetupError("target selector must contain explicit registered aliases separated by /")
    return aliases


def approved_level(home: Path, alias: str, pointers: dict) -> tuple[str, list[Path]]:
    # Use exactly the same canonical policy binding as permission Setup. Do this
    # for the current authorized Home before resolving, inspecting or entering
    # the selected target. Never load a sibling's settings to look for a grant.
    scripts = Path(__file__).resolve().parents[2] / "setup-home-repo-permissions" / "scripts"
    if not (scripts / "setup_permissions.py").is_file():
        raise SetupError("Home permission Skill is missing; install the matching workflow bundle")
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    from setup_permissions import current_level, read_policy, read_target
    records, _ = read_policy(read_target(home, POLICY_PATH))
    path, repository = pointers[alias]
    level = current_level(records.get(alias, {}), repository, path)
    if level == "Deny":
        raise SetupError(f"permission denied for registered alias {alias} in {home.name}; "
                         "confirm a matching decision with $setup-home-repo-permissions")
    denied = []
    for sibling, (raw, expected) in pointers.items():
        if current_level(records.get(sibling, {}), expected, raw) == "Deny":
            try:
                denied.append(lexical_checkout(home, raw))
            except SetupError:
                continue  # A denied malformed pointer is never resolved.
    return level, denied


def lexical_checkout(home: Path, path: str) -> Path:
    # This calculation does not follow symlinks, read Git metadata or probe the
    # target's existence. It is also suitable for comparing pointer declarations.
    if (not path.isprintable() or "://" in path
            or any(pattern.search(path) for pattern in SECRET_PATTERNS)):
        raise SetupError("invalid or credential-like Home pointer path")
    try:
        return Path(os.path.abspath(home / Path(path).expanduser()))
    except RuntimeError:
        raise SetupError("Home pointer contains an unknown user home directory") from None


def reject_ambiguous_pointer(home: Path, pointers: dict, selected: str, lexical: Path) -> None:
    expected = pointers[selected][1].casefold()
    for alias, (raw, repository) in pointers.items():
        if alias == selected:
            continue
        if repository.casefold() == expected:
            raise SetupError("selected Home pointer shares a repository identity with another alias")
        try:
            sibling = lexical_checkout(home, raw)
        except SetupError:
            continue  # An unrelated invalid path cannot authorize or block this selection.
        if sibling == lexical:
            raise SetupError("selected Home pointer shares a checkout path with another alias")


def reject_protected_target(target: Path, protected: set[Path]) -> None:
    if any(path == target or path in target.parents for path in protected):
        raise SetupError("selected target conflicts with a denied registered path or protected metadata")


def resolve_from_home(root: Path, source: str, pointers: dict, selector: str,
                      *, require_setup: bool = True) -> dict:
    """Walk only the explicitly named chain, authorizing each edge in its owner Home."""
    route = []
    visited_roots = {root}
    visited_repositories = {source.casefold()}
    home, home_repository = root, source
    protected_paths: set[Path] = set()
    for alias in selector_parts(selector):
        if alias not in pointers:
            raise SetupError(f"unknown target alias {alias} in selected Home")
        path, expected = pointers[alias]
        level, denied = approved_level(home, alias, pointers)
        from setup_permissions import GLOBAL_SENSITIVE, git_metadata_paths, target_identity
        protected_paths.update(denied)
        protected_paths.update(Path(pattern).expanduser() for pattern in GLOBAL_SENSITIVE)
        protected_paths.update(git_metadata_paths(home, list(protected_paths)))
        if expected.casefold() in visited_repositories:
            raise SetupError("cyclic Home navigation references an ancestor repository")
        lexical = lexical_checkout(home, path)
        reject_protected_target(lexical, protected_paths)
        reject_ambiguous_pointer(home, pointers, alias, lexical)
        target = lexical.resolve(strict=True)
        reject_protected_target(target, protected_paths)
        reject_ambiguous_pointer(home, pointers, alias, target)
        if target in visited_roots:
            raise SetupError("cyclic Home navigation resolves to an ancestor checkout")
        if target in home.parents:
            raise SetupError("Home pointer overlaps its own physical ancestor checkout")
        # Identity metadata is needed to establish that this authorized path still
        # identifies the declared repository. Check it before broader setup/docs
        # validation and never follow Git metadata into a denied sibling or ancestor.
        git_metadata_paths(target, list(protected_paths))
        target_identity(target, expected)
        repository = identity(target, require_setup=require_setup)
        if repository.casefold() != expected.casefold():
            raise SetupError("target repository does not match the Home Repo pointer")
        next_pointers = navigation_for(target)
        route.append({
            "home": {"root": str(home), "repository": home_repository},
            "alias": alias,
            "target": {"root": str(target), "repository": repository,
                       "role": "project-home" if next_pointers else "service"},
            "permissionLevel": level,
        })
        visited_roots.add(target)
        visited_repositories.add(repository.casefold())
        home, home_repository, pointers = target, repository, next_pointers
    leaf = route[-1]
    return {"mode": "home", "root": leaf["target"]["root"],
            "repository": leaf["target"]["repository"],
            "permissionLevel": leaf["permissionLevel"], "effectiveStatus": "unverified",
            "route": route}


def resolve(root: Path, alias: str | None) -> dict:
    root = root.resolve(strict=True)
    source = identity(root)
    pointers = navigation_for(root)
    if not pointers:
        if alias is not None:
            raise SetupError("standalone repository has no target pointers")
        return {"mode": "standalone", "root": str(root), "repository": source}
    if not alias:
        raise SetupError("Home Repo requires one explicit --target selector")
    return resolve_from_home(root, source, pointers, alias)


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
