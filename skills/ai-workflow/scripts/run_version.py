#!/usr/bin/env python3
"""Resolve and verify an immutable complete Workflow package for one Run."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True

from workflow_version import (
    InstallationError, STORE, ensure_directory, locations, read_manifest,
    verify_live, verify_package,
)

CONTROLLERS = ("ai-workflow", "fast-workflow")
VERSION_FIELDS = ("version", "sourceCommit", "packageId")
HELPER = "skills/ai-workflow/scripts/run_version.py"


def binding_for(manifest: dict) -> dict:
    return {field: manifest[field] for field in VERSION_FIELDS}


def check_binding(binding: object) -> dict:
    if (not isinstance(binding, dict) or set(binding) != set(VERSION_FIELDS)
            or any(not isinstance(binding[field], str) or not binding[field]
                   for field in VERSION_FIELDS)
            or not re.fullmatch(r"[a-f0-9]{64}", binding["packageId"])
            or not re.fullmatch(r"[a-f0-9]{40,64}", binding["sourceCommit"])):
        raise InstallationError("Run Workflow version is missing or unverified; recover its exact original package")
    return binding


def retained_package(codex_home: Path, binding: dict, controller: str) -> dict:
    home = codex_home.resolve()
    store = home / STORE
    package = store / "versions" / check_binding(binding)["packageId"]
    for directory in (home, store, store / "versions", package):
        ensure_directory(directory)
    manifest = read_manifest(package / "manifest.json")
    if manifest is None:
        raise InstallationError("Required retained Workflow version is missing")
    if binding_for(manifest) != binding:
        raise InstallationError("Retained Workflow version does not match the Run binding")
    verify_package(package, manifest)

    # An older package may have been adopted for restoration but does not
    # implement this version-binding protocol. Never run it via a new controller.
    required = {
        HELPER,
        "skills/ai-workflow/references/harness.md",
        "skills/ai-workflow/references/checkpoints.md",
        "skills/ai-workflow/SKILL.md",
        "skills/fast-workflow/SKILL.md",
    }
    for name in CONTROLLERS:
        model_path = f"skills/{name}/references/state-machine.json"
        required.add(model_path)
        if model_path not in manifest["files"]:
            raise InstallationError(f"Required retained controller model is missing: {name}")
        model = json.loads((package / model_path).read_bytes())
        if model.get("runVersionPolicy", {}).get("checkpointField") != "workflowVersion":
            raise InstallationError(f"Retained controller does not support Run version binding: {name}")
        for methods in model["stageSkills"].values():
            for method in methods:
                required.add(f"skills/{method}/SKILL.md")
    if not required <= manifest["files"].keys():
        raise InstallationError("Retained Workflow package is missing required Run resources")
    return {
        "workflowVersion": dict(binding),
        "controller": controller,
        "packageRoot": str(package),
        "skillsRoot": str(package / "skills"),
        "controllerSkill": str(package / "skills" / controller / "SKILL.md"),
    }


PINS = "repository-bindings.json"
REPOSITORY = re.compile(r"[a-z0-9_.-]+/[a-z0-9_.-]+")


def repository_bindings(store: Path) -> dict:
    path = store / PINS
    if path.is_symlink() or (path.exists() and (not path.is_file() or path.stat().st_nlink != 1)):
        raise InstallationError("Unsafe repository version registry")
    if not path.exists():
        return {}
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise InstallationError("Duplicate repository version entry")
        return dict(pairs)
    pins = json.loads(path.read_bytes(), object_pairs_hook=unique)
    if not isinstance(pins, dict) or not all(REPOSITORY.fullmatch(key) for key in pins):
        raise InstallationError("Invalid repository version registry")
    for binding in pins.values():
        check_binding(binding)
    return pins


def start(codex_home: Path, controller: str, repositories=()) -> dict:
    home, skills, store = locations(codex_home)
    lock = store / "install.lock"
    if lock.exists() or lock.is_symlink():
        raise InstallationError("Workflow activation is busy or interrupted")
    current = read_manifest(store / "current.json")
    if current is None:
        raise InstallationError("Current Workflow version is unknown; complete a managed installation")
    pins = repository_bindings(store)
    if pins and not repositories:
        raise InstallationError("Specify each verified target with --repository while local versions differ")
    names = [repo.casefold() for repo in repositories]
    if (any(not REPOSITORY.fullmatch(name) for name in names)
            or (controller == "fast-workflow" and len(names) > 1)):
        raise InstallationError("Invalid repository selection")
    choices = [pins.get(name, binding_for(current)) for name in names] or [binding_for(current)]
    if any(choice != choices[0] for choice in choices):
        raise InstallationError("Selected repositories require different packages; split or reconcile first")
    bound = retained_package(home, choices[0], controller)
    verify_live(skills, current)
    if (lock.exists() or lock.is_symlink() or read_manifest(store / "current.json") != current
            or repository_bindings(store) != pins):
        raise InstallationError("Current Workflow changed during Run version selection; retry preflight")
    return bound


def resolve(codex_home: Path, controller: str, evidence: object) -> dict:
    if not isinstance(evidence, dict):
        raise InstallationError("Run checkpoint must be an object with a verified version binding")
    if evidence.get("state") == "cancelled":
        raise InstallationError("Run is cancelled and cannot continue; preserve historical checkpoint evidence")
    if evidence.get("controller") != controller:
        raise InstallationError("Run evidence has a missing or different Workflow controller identity")
    return retained_package(codex_home, check_binding(evidence.get("workflowVersion")), controller)


def preflight(controller: str, selection: dict) -> dict:
    """Assess new development scopes from the shared, verified resolver output."""
    projects = selection.get("projects") if controller == "ai-workflow" else [selection]
    policies = selection.get("projectPolicies")
    if not isinstance(projects, list) or not projects or not isinstance(policies, dict):
        raise InstallationError("Missing selected project-policy evidence")
    results = []
    for project in projects:
        repository, root = project["repository"], project["root"]
        policy = policies.get(repository)
        if (not isinstance(policy, dict) or policy.get("root") != root
                or policy.get("git", {}).get("repository") != repository):
            status = "setup-required"
        elif policy.get("legacyContract") is True:
            status = "migration-required"
        elif policy.get("legacyContract") is False:
            status = "compatible"
        else:
            status = "setup-required"
        results.append({"repository": repository, "root": root, "status": status})
    return {"repositories": results,
            "ready": all(row["status"] == "compatible" for row in results)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    for name in ("start", "resolve"):
        command = commands.add_parser(name)
        command.add_argument("--codex-home", type=Path, required=True)
        command.add_argument("--controller", choices=CONTROLLERS, required=True)
        if name == "start":
            command.add_argument("--repository", action="append", default=[])
        if name == "resolve":
            evidence = command.add_mutually_exclusive_group(required=True)
            evidence.add_argument("--checkpoint", type=Path)
            evidence.add_argument("--binding-json", help="in-memory Run version evidence before checkpoint creation")
    compatibility = commands.add_parser("preflight")
    compatibility.add_argument("--controller", choices=CONTROLLERS, required=True)
    compatibility.add_argument("--selection", type=Path, required=True,
                               help="exact read-only resolution for a new Run")
    args = parser.parse_args()
    try:
        if args.operation == "preflight":
            if args.selection.is_symlink() or not args.selection.is_file():
                raise InstallationError("Project selection evidence is missing or unsafe")
            result = preflight(args.controller, json.loads(args.selection.read_bytes()))
            print(json.dumps(result, sort_keys=True))
            if not result["ready"]:
                raise SystemExit(1)
            return
        if args.operation == "start":
            result = start(args.codex_home, args.controller, args.repository)
        else:
            if args.checkpoint:
                if args.checkpoint.is_symlink() or not args.checkpoint.is_file():
                    raise InstallationError("Run checkpoint is missing or unsafe; recover the exact original version")
                evidence = json.loads(args.checkpoint.read_bytes())
            else:
                evidence = json.loads(args.binding_json)
            result = resolve(args.codex_home, args.controller, evidence)
        print(json.dumps(result, sort_keys=True))
    except (InstallationError, OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        raise SystemExit(f"Run Workflow version blocked: {error}") from None


if __name__ == "__main__":
    main()
