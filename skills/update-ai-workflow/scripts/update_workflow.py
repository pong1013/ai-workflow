#!/usr/bin/env python3
"""Preview and activate one reviewed, stable Workflow release."""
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--status", action="store_true", help="verify the current complete installation")
    parser.add_argument("--source", type=Path, help="exact reviewed local release checkout")
    parser.add_argument("--codex-home", type=Path, required=True)
    parser.add_argument("--release-tag", help="reviewed official stable release tag")
    parser.add_argument("--release-commit", help="reviewed official tag's peeled commit")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--plan-hash", help="approved updatePlanHash")
    args = parser.parse_args()
    if args.status:
        if any((args.source, args.release_tag, args.release_commit, args.apply, args.plan_hash)):
            parser.error("--status cannot be combined with activation arguments")
    elif not all((args.source, args.release_tag, args.release_commit)):
        parser.error("preview and apply require --source, --release-tag and --release-commit")
    if args.apply != bool(args.plan_hash):
        parser.error("--apply requires --plan-hash and explicit user approval")
    try:
        if args.status:
            print(json.dumps(installation_status(args.codex_home), indent=2, sort_keys=True))
            return
        report = preview_update(args.source, args.codex_home, args.release_tag, args.release_commit)
        if args.apply:
            if report["status"] != "ready" or report["updatePlanHash"] != args.plan_hash:
                raise InstallationError("Update preview is blocked or approval no longer matches")
            activated = apply_install(args.source, args.codex_home,
                                      report["installation"]["planHash"])
            report = {**report, "status": activated["status"], "activation": activated}
        print(json.dumps(report, indent=2, sort_keys=True))
    except (InstallationError, OSError, ValueError, TypeError, KeyError) as error:
        raise SystemExit(f"Workflow update blocked: {error}") from None


if __name__ == "__main__":
    main()
