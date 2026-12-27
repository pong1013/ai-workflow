#!/usr/bin/env python3
"""Preview and apply an independently approved exact managed-package prune."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "update-ai-workflow/scripts"))

from update_workflow import previous_release
from release_discovery import stable_version
from run_lifecycle import TERMINAL_STATES, identity, inventory
from run_version import binding_for, check_binding, repository_bindings
from workflow_version import (
    InstallationError, digest, json_bytes, locations,
    git, read_manifest, source_package, verify_live, verify_package,
)


def evidence(path: Path) -> dict:
    if not path.is_absolute() or path.resolve(strict=True) != path or not path.is_file():
        raise InstallationError("Retention review evidence must be an exact regular file")
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise InstallationError("Retention review evidence must be an object")
    return value


def package_inventory(path: Path, package_id: str) -> tuple[dict, dict]:
    """Verify an exact direct installer package and reject extraneous entries."""
    if (not re.fullmatch(r"[a-f0-9]{64}", package_id)
            or path.name != package_id or path.resolve(strict=True) != path
            or not path.is_dir() or os.path.ismount(path)):
        raise InstallationError(f"Unexpected managed package path: {path}")
    manifest = read_manifest(path / "manifest.json")
    if manifest is None or manifest["packageId"] != package_id:
        raise InstallationError(f"Missing or mismatching package manifest: {path}")
    verify_package(path, manifest)
    names = set(manifest["files"]) | {"manifest.json"}
    directories = {str(parent) for name in names for parent in Path(name).parents
                   if str(parent) != "."}
    root_stat = path.lstat()
    entries = {".": identity(root_stat)}
    for item in path.rglob("*"):
        relative = str(item.relative_to(path))
        metadata = item.lstat()
        if (metadata.st_dev != root_stat.st_dev or os.path.ismount(item)
                or ".git" in Path(relative).parts or item.is_symlink()):
            raise InstallationError(f"Unsafe package entry: {item}")
        if relative in directories and stat.S_ISDIR(metadata.st_mode):
            pass
        elif relative in names and stat.S_ISREG(metadata.st_mode) and metadata.st_nlink == 1:
            pass
        else:
            raise InstallationError(f"Unexpected package entry: {item}")
        entries[relative] = identity(metadata)
    if entries.keys() != names | directories | {"."}:
        raise InstallationError(f"Incomplete package path inventory: {path}")
    return manifest, entries


def previous_manifest(home: Path, source: Path, current_version: str, history: dict) -> dict:
    prior = previous_release(current_version, history)
    commit = prior.get("commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[a-f0-9]{40,64}", commit):
        raise InstallationError("Previous stable release requires an independently verified peeled commit")
    source = source.resolve(strict=True)
    if source == home or home in source.parents or source in home.parents:
        raise InstallationError("Reviewed previous release source must be separate from USER home")
    manifest, _ = source_package(source, legacy=True)
    tag_commit = git(source, "rev-parse", "--verify", f"refs/tags/{prior['tag']}^{{commit}}").decode().strip()
    if (manifest["version"] != stable_version(prior["tag"])
            or manifest["sourceCommit"] != commit or tag_commit != commit):
        raise InstallationError("Previous stable source does not match the reviewed official release")
    return manifest


def review_plan(codex_home: Path, source: Path, history: dict, review: dict, *, locked: bool = False) -> dict:
    home, skills, store = locations(codex_home)
    versions = store / "versions"
    lock = store / "install.lock"
    if not locked and (lock.exists() or lock.is_symlink()):
        raise InstallationError("Installation or cleanup is busy or interrupted")
    current = read_manifest(store / "current.json")
    if current is None:
        raise InstallationError("A verified managed installation is required")
    verify_live(skills, current)
    if not versions.is_dir() or versions.resolve(strict=True) != versions:
        raise InstallationError("Managed version store is unavailable or unsafe")
    packages, manifests, unknowns = {}, {}, []
    for path in sorted(versions.iterdir()):
        try:
            manifest, entries = package_inventory(path, path.name)
            manifests[path.name] = manifest
            packages[path.name] = {"binding": binding_for(manifest), "path": str(path),
                                   "entries": entries, "references": []}
        except (InstallationError, OSError, ValueError, TypeError, KeyError) as error:
            unknowns.append(str(error))

    if manifests.get(current["packageId"]) != current:
        raise InstallationError("Current retained package cannot be verified")
    packages[current["packageId"]]["references"].append("current")
    try:
        prior = previous_manifest(home, source, current["version"], history)
        claims = [key for key, manifest in manifests.items()
                  if (manifest["version"], manifest["sourceCommit"])
                  == (prior["version"], prior["sourceCommit"])]
        if claims != [prior["packageId"]] or manifests.get(prior["packageId"]) != prior:
            raise InstallationError("Previous stable package is missing, conflicting or differs from the complete reviewed source")
        packages[prior["packageId"]]["references"].append("previous-stable")
    except (InstallationError, OSError, ValueError, TypeError, KeyError) as error:
        unknowns.append(str(error))

    roots, external = review.get("roots"), review.get("otherDependencies")
    if (review.get("complete") is not True or review.get("quiescent") is not True
            or not isinstance(review.get("scope"), str) or not review["scope"].strip()
            or review.get("unknowns") != []):
        unknowns.append("Dependency inventory or exclusive access is incomplete or uncertain")
    if (not isinstance(roots, list) or not all(isinstance(root, str) and Path(root).is_absolute()
                                              for root in roots)):
        raise InstallationError("Exact authorized checkpoint roots must be enumerated")
    root_paths = [Path(root) for root in roots]
    if any(path == store or store in path.parents for path in root_paths):
        raise InstallationError("Checkpoint roots must be outside managed installation resources")
    runs = inventory(root_paths, home, datetime.now(timezone.utc))
    if runs["unknowns"] or runs["unknownRoots"]:
        unknowns.append("One or more Run bindings or checkpoint roots are unresolved")

    def retain(binding: object, reference: str) -> None:
        try:
            verified = check_binding(binding)
            package = packages.get(verified["packageId"])
            if package is None or package["binding"] != verified:
                raise InstallationError("Required package is missing or differs from the binding")
            package["references"].append(reference)
        except InstallationError as error:
            unknowns.append(f"{reference}: {error}")

    for repository, binding in repository_bindings(store).items():
        retain(binding, "repository:" + repository)
    for run in runs["runs"]:
        if run.get("status") == "unknown":
            continue
        if run.get("state") in TERMINAL_STATES:
            continue
        retain(run.get("workflowVersion"), "checkpoint:" + run["checkpoint"])

    if not isinstance(external, list):
        raise InstallationError("Other known dependencies must be enumerated")
    for dependency in external:
        if (not isinstance(dependency, dict) or not isinstance(dependency.get("reference"), str)
                or not dependency["reference"].strip()):
            raise InstallationError("Other dependency is missing its reviewed reference")
        retain(dependency.get("binding"), dependency["reference"])

    # Never prune the retained package serving this lifecycle operation.
    executing = Path(__file__).resolve()
    if versions in executing.parents:
        owner = executing.relative_to(versions).parts[0]
        if owner not in packages:
            unknowns.append("Executing retained helper package cannot be verified")
        else:
            packages[owner]["references"].append("executing-helper")

    candidates = [key for key, package in packages.items() if not package["references"]]
    report = {"status": "blocked" if unknowns else "ready" if candidates else "no-op",
              "codexHome": str(home), "previousSource": str(source.resolve()),
              "releaseHistory": history, "dependencyReview": review,
              "current": binding_for(current), "packages": packages, "runInventory": runs,
              "unknowns": unknowns, "prunePackageIds": [] if unknowns else candidates}
    report["planHash"] = digest(json_bytes(report))
    return report


def apply(codex_home: Path, source: Path, history_path: Path, review_path: Path, plan_hash: str,
          approval_reference: str) -> dict:
    if not approval_reference.strip():
        raise InstallationError("Explicit approval reference is required")
    home, skills, store = locations(codex_home)
    lock = store / "install.lock"
    if not shutil.rmtree.avoids_symlink_attacks:
        raise InstallationError("Safe directory deletion is unavailable on this platform")
    lock.mkdir()
    moved = {}
    cleanup_started = False
    try:
        # The activation lock also serializes pruning. Recheck both reviewed
        # inputs and the actual checkpoint and package identities under it.
        plan = review_plan(codex_home, source, evidence(history_path), evidence(review_path), locked=True)
        if plan["status"] != "ready" or plan["planHash"] != plan_hash:
            raise InstallationError("Prune approval no longer matches a ready exact plan")
        versions = store / "versions"
        for package_id in plan["prunePackageIds"]:
            candidate_path = versions / package_id
            _, entries = package_inventory(candidate_path, package_id)
            if entries != plan["packages"][package_id]["entries"]:
                raise InstallationError("Managed package changed after approval")
            destination = lock / package_id
            os.rename(candidate_path, destination)
            moved[package_id] = destination
            # Directory rename changes the root ctime. Every descendant and
            # root identity apart from ctime must still match reviewed bytes.
            _, observed = package_inventory(destination, package_id)
            wanted = plan["packages"][package_id]["entries"]
            observed["."][5] = wanted["."][5]
            if observed != wanted:
                raise InstallationError("Quarantined package differs from the approved inventory")
        if (evidence(history_path) != plan["releaseHistory"]
                or evidence(review_path) != plan["dependencyReview"]
                or inventory([Path(root) for root in plan["dependencyReview"]["roots"]],
                             home, datetime.now(timezone.utc)) != plan["runInventory"]):
            raise InstallationError("Dependency evidence changed during quarantine")
        current = read_manifest(store / "current.json")
        if current is None or binding_for(current) != plan["current"]:
            raise InstallationError("Active version changed during quarantine")
        verify_live(skills, current)
        if str(source.resolve(strict=True)) != plan["previousSource"]:
            raise InstallationError("Previous stable source path changed")
        prior = previous_manifest(home, source, current["version"], plan["releaseHistory"])
        if read_manifest(versions / prior["packageId"] / "manifest.json") != prior:
            raise InstallationError("Previous stable source or retained package changed")
        if "previous-stable" not in plan["packages"][prior["packageId"]]["references"]:
            raise InstallationError("Previous stable selection changed")
        for package_id, package in plan["packages"].items():
            _, observed = package_inventory(moved.get(package_id, versions / package_id), package_id)
            wanted = package["entries"]
            if package_id in moved:
                observed["."][5] = wanted["."][5]
            if observed != wanted:
                raise InstallationError("Package inventory changed during quarantine")
        if set(versions.iterdir()) != {versions / key for key in plan["packages"] if key not in moved}:
            raise InstallationError("Version store changed during quarantine")
        cleanup_started = True
        for destination in moved.values():
            shutil.rmtree(destination)
        lock.rmdir()
        return {"status": "pruned", "planHash": plan_hash,
                "prunedPackageIds": list(moved), "approvalReference": approval_reference}
    except BaseException:
        if not cleanup_started:
            # Before irreversible removal, restore every staged package.
            # If a restore fails, retain the common lock and recovery paths.
            for package_id, destination in reversed(list(moved.items())):
                candidate_path = store / "versions" / package_id
                if candidate_path.exists() or candidate_path.is_symlink():
                    raise InstallationError(f"Recovery conflict; inspect {lock}") from None
                os.rename(destination, candidate_path)
            lock.rmdir()
        # Once deletion begins, a failed purge can be partial. Leave the
        # lock and remaining quarantined resources for explicit recovery.
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex-home", required=True, type=Path)
    parser.add_argument("--previous-source", required=True, type=Path)
    parser.add_argument("--release-history", required=True, type=Path)
    parser.add_argument("--dependency-review", required=True, type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--plan-hash")
    parser.add_argument("--approval-reference")
    args = parser.parse_args()
    if args.apply != bool(args.plan_hash) or args.apply != bool(args.approval_reference):
        parser.error("--apply requires exact --plan-hash and --approval-reference")
    try:
        if args.apply:
            result = apply(args.codex_home, args.previous_source, args.release_history, args.dependency_review,
                           args.plan_hash, args.approval_reference)
        else:
            result = review_plan(args.codex_home, args.previous_source, evidence(args.release_history),
                                 evidence(args.dependency_review))
        print(json.dumps(result, indent=2, sort_keys=True))
    except (InstallationError, OSError, ValueError, TypeError, KeyError) as error:
        raise SystemExit(f"Workflow package retention blocked: {error}; inspect any retained install.lock") from None


if __name__ == "__main__":
    main()
