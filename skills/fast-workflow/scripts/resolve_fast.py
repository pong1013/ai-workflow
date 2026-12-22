#!/usr/bin/env python3
"""Resolve Fast's one authorized selection with shared project-policy evidence."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "setup-matt-pocock-skills/scripts"))
from discover_project_policy import discover
from resolve_project import resolve, SetupError


def project_policies(selected: dict) -> dict:
    """Discover policy only for an already verified single-project route."""
    if selected["mode"] == "standalone":
        identities = [selected]
    else:
        route = selected["route"]
        identities = [route[0]["home"], *(hop["target"] for hop in route)]
    policies = {}
    for identity in identities:
        checkout, repository = identity["root"], identity["repository"]
        evidence = discover(Path(checkout))
        if evidence.get("git", {}).get("repository") != repository:
            raise SetupError(f"project policy identity changed for {repository}")
        policies[repository] = {"root": checkout, **evidence}
    return policies


def resolve_fast(root: Path, target: str | None) -> dict:
    selected = resolve(root, target)
    return selected | {"projectPolicies": project_policies(selected)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--target", action="append", default=[])
    args = parser.parse_args()
    try:
        if len(args.target) > 1:
            raise SetupError("Fast requires at most one explicitly selected repository")
        print(json.dumps(resolve_fast(args.root, args.target[0] if args.target else None)))
    except (SetupError, OSError, ValueError, RuntimeError) as error:
        raise SystemExit(f"Fast project resolution failed: {error}") from None


if __name__ == "__main__":
    main()
