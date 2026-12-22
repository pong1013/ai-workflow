#!/usr/bin/env python3
"""Preview an approved complete stable Workflow update or rollback."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parents[2] / "ai-workflow/scripts"
sys.path.insert(0, str(SCRIPTS))

from release_discovery import INSTALLED, order, stable_version
from workflow_version import (
    InstallationError, apply_install, digest, git, installation_status,
    json_bytes, locations, preview_install,
)


def preview_update(source: Path, codex_home: Path, tag: str, commit: str) -> dict:
    current = installation_status(codex_home)
    if current["status"] != "active":
        raise InstallationError("A verified managed installation is required before updating")
    target = stable_version(tag)
    installed = INSTALLED.fullmatch(current["version"])
    if target is None or installed is None:
        raise InstallationError("Update requires a recognized stable release and installed version")
    if (*order(target), True) <= (*map(int, installed.groups()[:3]), not installed[4]):
        raise InstallationError("Target release is not newer than the active version")
    source = source.resolve(strict=True)
    tag_commit = git(source, "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}").decode().strip()
    plan = preview_install(source, codex_home)
    incoming = plan["incoming"]
    if incoming["version"] != target or incoming["sourceCommit"] != commit or tag_commit != commit:
        raise InstallationError("Source package, reviewed release commit, tag and stable version disagree")
    if plan["previous"] is None or plan["previous"]["packageId"] != current["packageId"]:
        raise InstallationError("Active installation changed during update preview")
    # Read notes from the exact reviewed commit, not mutable checkout content.
    notes = git(source, "show", f"{commit}:CHANGELOG.md").decode("utf-8")
    _, _, store = locations(codex_home)
    retained = sorted(path.name for path in (store / "versions").iterdir()
                      if path.is_dir() and not path.is_symlink())
    rollback = {
        "verifiedCurrentRecoveryPackage": plan["previous"],
        "stableRollbackAvailability": "requires independent official release provenance",
        "backupOnActivation": True,
    }
    report = {
        "status": plan["status"],
        "releaseTag": tag,
        "installation": plan,
        "changelog": notes,
        "retainPackageIds": retained,
        "rollback": rollback,
    }
    report["updatePlanHash"] = digest(json_bytes(report))
    return report


def previous_release(current: str, history: dict) -> dict:
    """Select from independently reviewed official release history, never package names."""
    installed = INSTALLED.fullmatch(current)
    if (installed is None or not isinstance(history, dict)
            or history.get("repository") != "pong1013/ai-workflow"
            or history.get("complete") is not True
            or not isinstance(history.get("releases"), list)):
        raise InstallationError("Previous stable release requires complete reviewed official release history")
    releases = []
    for release in history["releases"]:
        if (not isinstance(release, dict) or type(release.get("draft")) is not bool
                or type(release.get("prerelease")) is not bool):
            raise InstallationError("Official release status evidence is incomplete")
        version = stable_version(release.get("tag"))
        if release["draft"] or release["prerelease"] or version is None:
            continue
        if order(version) < tuple(map(int, installed.groups()[:3])):
            releases.append((order(version), release))
    if not releases:
        raise InstallationError("No previous published stable release was established")
    previous = max(version for version, _ in releases)
    candidates = [release for version, release in releases if version == previous]
    if len(candidates) != 1:
        raise InstallationError("Previous stable release identity is ambiguous; review the official releases")
    return candidates[0]


def read_evidence(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        raise InstallationError(f"Reviewed rollback evidence is unavailable: {path}")
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise InstallationError("Reviewed rollback evidence must be a JSON object")
    return value


def preview_rollback(source: Path, codex_home: Path, tag: str, commit: str,
                     history: dict, impact: dict | None = None) -> dict:
    current = installation_status(codex_home)
    if current["status"] != "active":
        raise InstallationError("A verified managed active installation is required before rollback")
    prior = previous_release(current["version"], history)
    if prior.get("tag") != tag or prior.get("commit") != commit:
        raise InstallationError("Requested tag and peeled commit are not the reviewed previous stable release")
    source = source.resolve(strict=True)
    tag_commit = git(source, "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}").decode().strip()
    plan = preview_install(source, codex_home, rollback=True)
    incoming = plan["incoming"]
    if (incoming["version"] != stable_version(tag) or incoming["sourceCommit"] != commit
            or tag_commit != commit):
        raise InstallationError("Retained package, reviewed official tag and exact commit disagree")
    if plan["previous"] is None or plan["previous"]["packageId"] != current["packageId"]:
        raise InstallationError("Active installation changed during rollback preview")
    if impact is not None:
        if (impact.get("currentPackageId") != current["packageId"]
                or impact.get("targetPackageId") != incoming["packageId"]
                or not isinstance(impact.get("repositoryScope"), str) or not impact["repositoryScope"].strip()
                or not all(isinstance(impact.get(key), list) for key in ("repositories", "runs", "unknowns"))):
            raise InstallationError("Compatibility and Run dependency review is missing or belongs to another package pair")
        for repository in impact["repositories"]:
            if (not isinstance(repository, dict) or repository.get("status") not in
                    ("compatible", "repair-required", "unknown") or not all(
                        isinstance(repository.get(key), str) and repository[key].strip()
                        for key in ("repository", "details", "repair"))):
                raise InstallationError("Rollback repository compatibility evidence is incomplete")
    _, _, store = locations(codex_home)
    report = {
        "status": "review-required" if plan["status"] == "ready" and impact is None else plan["status"],
        "releaseTag": tag,
        "releaseHistory": history,
        "installation": plan,
        "compatibilityReview": impact,
        "retainPackageIds": sorted(path.name for path in (store / "versions").iterdir()
                                   if path.is_dir() and not path.is_symlink()),
        "repositoryChanges": [],
        "runBindingsChanged": False,
        "backupOnActivation": True,
    }
    report["rollbackPlanHash"] = digest(json_bytes(report))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--status", action="store_true", help="verify the current complete installation")
    parser.add_argument("--source", type=Path, help="exact reviewed local release checkout")
    parser.add_argument("--codex-home", type=Path, required=True)
    parser.add_argument("--release-tag", help="reviewed official stable release tag")
    parser.add_argument("--release-commit", help="reviewed official tag's peeled commit")
    parser.add_argument("--rollback", action="store_true", help="restore the reviewed previous stable release")
    parser.add_argument("--release-history", type=Path, help="independently reviewed official release history for rollback")
    parser.add_argument("--impact", type=Path, help="reviewed repository and Run impact for rollback")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--plan-hash", help="approved updatePlanHash or rollbackPlanHash")
    args = parser.parse_args()
    if args.status:
        if any((args.source, args.release_tag, args.release_commit, args.apply, args.plan_hash,
                args.rollback, args.release_history, args.impact)):
            parser.error("--status cannot be combined with activation arguments")
    elif not all((args.source, args.release_tag, args.release_commit)):
        parser.error("preview and apply require --source, --release-tag and --release-commit")
    if args.rollback and not args.release_history:
        parser.error("rollback requires reviewed --release-history")
    if not args.rollback and (args.release_history or args.impact):
        parser.error("--release-history and --impact require --rollback")
    if args.apply != bool(args.plan_hash):
        parser.error("--apply requires --plan-hash and explicit user approval")
    try:
        if args.status:
            print(json.dumps(installation_status(args.codex_home), indent=2, sort_keys=True))
            return
        if args.rollback:
            report = preview_rollback(args.source, args.codex_home, args.release_tag, args.release_commit,
                                      read_evidence(args.release_history),
                                      read_evidence(args.impact) if args.impact else None)
            hash_key = "rollbackPlanHash"
        else:
            report = preview_update(args.source, args.codex_home, args.release_tag, args.release_commit)
            hash_key = "updatePlanHash"
        if args.apply:
            if report["status"] != "ready" or report[hash_key] != args.plan_hash:
                raise InstallationError("Activation preview is blocked or approval no longer matches")
            activated = apply_install(args.source, args.codex_home,
                                      report["installation"]["planHash"], rollback=args.rollback)
            report = {**report, "status": activated["status"], "activation": activated}
        print(json.dumps(report, indent=2, sort_keys=True))
    except (InstallationError, OSError, ValueError, TypeError, KeyError) as error:
        operation = "rollback" if args.rollback else "update"
        raise SystemExit(f"Workflow {operation} blocked: {error}") from None


if __name__ == "__main__":
    main()
