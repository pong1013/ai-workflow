#!/usr/bin/env python3
"""Read-only route from a compatible core repository Setup to Home permission Setup."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True

from configure_repository import (SetupError, REMOTE_NAME as VALID_REMOTE_NAME,
                                  ensure_safe_target, git_remote_url,
                                  github_repository, navigation)
from validate_setup import (TRACKER, TRACKER_REPOSITORY, REMOTE_NAME as REMOTE_FIELD)

HOME_TRACKER_PATH = Path("docs/agents/issue-tracker.md")
PERMISSION_SKILL = "setup-home-repo-permissions"


def read_home_tracker(root: Path, *, allow_unconfigured: bool = False,
                      allow_other_tracker: bool = False) -> tuple[str | None, str]:
    """Resolve the Home's configured GitHub identity without reading any other repository."""
    target = root / HOME_TRACKER_PATH
    ensure_safe_target(root, target)
    if not target.exists():
        if allow_unconfigured:
            return None, "origin"
        raise SetupError("Home permission handoff requires the completed GitHub tracker setup")
    contents = target.read_text(encoding="utf-8")
    trackers = TRACKER.findall(contents)
    if allow_other_tracker and trackers in (["GitLab"], ["Local Markdown"]):
        return None, "origin"
    repositories = TRACKER_REPOSITORY.findall(contents)
    remotes = REMOTE_FIELD.findall(contents)
    if trackers != ["GitHub"] or len(repositories) != 1 or len(remotes) != 1:
        raise SetupError("Home needs one unambiguous configured GitHub tracker and remote")
    remote = remotes[0]
    if not VALID_REMOTE_NAME.fullmatch(remote) or remote.startswith("-"):
        raise SetupError("Home tracker contains an invalid configured remote name")
    return repositories[0], remote


def instruction_navigation(root: Path, filename: str) -> dict:
    target = root / filename
    ensure_safe_target(root, target)
    return navigation(target.read_text(encoding="utf-8")) if target.exists() else {}


def require_identity_environment() -> None:
    if any(key in os.environ for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR",
                                         "GIT_CONFIG", "GIT_CONFIG_PARAMETERS",
                                         "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                                         "GIT_ALTERNATE_OBJECT_DIRECTORIES")):
        raise SetupError("Git environment overrides require separate resolution before identity checking")
    config_keys = [value.casefold() for key, value in os.environ.items()
                   if key.startswith("GIT_CONFIG_KEY_")]
    if any(key in {"core.worktree", "core.bare", "extensions.worktreeconfig"}
           or key.startswith(("remote.", "url.", "include.", "includeif."))
           for key in config_keys):
        raise SetupError("Git configuration overrides affect repository identity or metadata")


def resolve_handoff(root: Path, expect_home: bool) -> dict:
    require_identity_environment()
    checkout = subprocess.run(["git", "-C", str(root), "rev-parse", "--show-toplevel"],
                              capture_output=True, text=True)
    if checkout.returncode or Path(checkout.stdout.rstrip("\n")).resolve() != root:
        raise SetupError("expected an exact Git worktree root")
    pointers = instruction_navigation(root, "AGENTS.md")
    if not pointers:
        if expect_home or instruction_navigation(root, "CLAUDE.md"):
            raise SetupError("register confirmed Home navigation in AGENTS.md before permission setup")
        return {"mode": "standalone", "root": str(root), "permissionSetup": None}

    expected, remote = read_home_tracker(root)
    if github_repository(git_remote_url(root, remote)) != expected:
        raise SetupError("Home's configured GitHub identity does not match its live remote")
    scripts = Path(__file__).resolve().parent
    check = subprocess.run([sys.executable, "-B", str(scripts / "validate_setup.py"),
                            str(root), "--require-github", "--remote-name", remote,
                            "--require-project-policy"], capture_output=True, text=True)
    if check.returncode:
        raise SetupError("Home core Setup is incomplete or incompatible; validate and resolve it before permission setup")
    permission_root = scripts.parent.parent / PERMISSION_SKILL
    helper = permission_root / "scripts" / "setup_permissions.py"
    if not (permission_root / "SKILL.md").is_file() or not helper.is_file():
        raise SetupError("Home permission Skill is missing; install the matching complete workflow bundle")
    return {
        "mode": "home",
        "root": str(root),
        "repository": expected,
        "remoteName": remote,
        "repositories": [{"alias": alias, "repository": repository, "identityStatus": "not-checked"}
                         for alias, (_, repository) in sorted(pointers.items())],
        "permissionSetup": {
            "skill": PERMISSION_SKILL,
            "permissionDecisionStage": "separate-preview-and-approval",
            "previewArgv": [sys.executable, "-B", str(helper), str(root)],
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--expect-home", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(resolve_handoff(args.root.resolve(strict=True), args.expect_home), indent=2))
    except (SetupError, OSError, UnicodeError) as error:
        raise SystemExit("Setup permission handoff failed: " + str(error)) from None


if __name__ == "__main__":
    main()
