#!/usr/bin/env python3
"""Preview and separately approve repository repairs after a verified rollback."""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import stat
import subprocess
import sys

sys.dont_write_bytecode = True

import home_migration as home
import project_migration as migration
from configure_repository import (SetupError, atomic_write, canonical_json, ensure_safe_target,
                                  git_remote_urls, print_diff, sha256_text)
from discover_project_policy import git_evidence
from workflow_version import digest, installation_status, json_bytes, locations

PATHS = (migration.AGENTS, migration.TRACKER, migration.CONTRACT_PATH)


def read_json(path: Path) -> dict:
    value = json.loads(migration.read_text(path))
    if not isinstance(value, dict):
        raise SetupError(f"expected a reviewed JSON object: {path}")
    return value


def verify_rollback(codex_home: Path, report_path: Path) -> dict:
    report = read_json(report_path)
    activation = report.get("activation", {})
    approved = {key: value for key, value in report.items() if key not in ("activation", "rollbackPlanHash")}
    approved["status"] = "ready"
    if (not isinstance(activation, dict) or report.get("status") != "activated"
            or activation.get("status") != "activated" or not report.get("releaseHistory")
            or report.get("rollbackPlanHash") != digest(json_bytes(approved))):
        raise SetupError("successful reviewed rollback report is required")
    active = installation_status(codex_home)
    incoming = report["installation"]["incoming"]
    if (active["status"] != "active" or any(active.get(key) != incoming.get(key)
            or active.get(key) != activation.get(key) for key in ("packageId", "version", "sourceCommit"))):
        raise SetupError("active package no longer matches the verified rollback target")
    return {"active": active, "rollbackPlanHash": report["rollbackPlanHash"]}


def target_validation(root: Path, codex_home: Path, rollback: dict, remote: str | None) -> tuple[bool, str]:
    for path in (*PATHS, migration.CLAUDE, Path("docs/agents/domain.md"), Path(".gitignore")):
        ensure_safe_target(root, root / path)
    _, _, store = locations(codex_home)
    validator = store / "versions" / rollback["active"]["packageId"] / "skills/setup-matt-pocock-skills/scripts/validate_setup.py"
    if not validator.is_file() or validator.is_symlink():
        raise SetupError("restored package has no reviewed Setup validator; compatibility unknown")
    command = [sys.executable, "-B", str(validator), str(root), "--require-contract"]
    if remote:
        command.extend(["--require-github", "--remote-name", remote])
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode not in (0, 1) or result.stderr.strip():
        raise SetupError("restored package Setup validator could not establish compatibility")
    return result.returncode == 0, result.stdout.strip()


def file_state(root: Path, path: Path) -> tuple[str | None, int | None]:
    target = root / path
    ensure_safe_target(root, target)
    if not target.exists():
        return None, None
    return migration.read_text(target), stat.S_IMODE(target.stat().st_mode)


def git_state(root: Path) -> dict:
    return {"head": migration.git(root, "rev-parse", "HEAD").strip(),
            "common": migration.git(root, "rev-parse", "--git-common-dir").strip(),
            "index": sha256_text(migration.git(root, "ls-files", "--stage", "-z")),
            "status": sha256_text(migration.git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all"))}


def backup_plan(backup: Path, root: Path, current: dict, codex_home: Path) -> tuple[dict, dict]:
    _, _, store = locations(codex_home)
    if (not backup.is_absolute() or backup.resolve(strict=True) != backup or not backup.is_dir()
            or backup.parent != store / "migration-backups" or root in backup.parents):
        raise SetupError("select the exact external completed migration backup directory")
    manifest_path = backup / "manifest.json"
    manifest = read_json(manifest_path)
    completed = read_json(backup / "completed.json")
    historical = manifest["plan"]
    token = sha256_text(canonical_json(historical))
    if (manifest["repositoryRoot"] != str(root) or historical["repository"] != str(root)
            or manifest["planToken"] != token or completed["planToken"] != token
            or completed["manifestHash"] != sha256_text(migration.read_text(manifest_path))):
        raise SetupError("completed migration evidence does not match this checkout")
    if not historical["oldPolicy"]["legacyContract"] or historical["newPolicy"]["legacyContract"]:
        raise SetupError("backup does not establish a completed legacy Contract retirement")
    git = current["git"]
    identity = historical["newPolicy"]["git"]
    if (any(git.get(key) != identity.get(key) for key in ("repository", "remote"))
            or git_state(root)["common"] != historical["commonGitDirectory"]
            or [sha256_text(url) for url in (git_remote_urls(root, git["remote"]) if git.get("remote") else ())]
            != historical["remoteHashes"]):
        raise SetupError("repository identity or remote drifted since forward migration")
    # Any changes to discovered policy/build evidence require a new reviewed repair.
    if current["sourceHashes"] != historical["newPolicy"]["sourceHashes"]:
        raise SetupError("project policy or supporting evidence changed since forward migration; reconcile before reversing")
    records = manifest["files"]
    expected = {path for path in PATHS if historical["after"][str(path)] !=
                historical["before"][str(path)]["hash"]}
    changes = {}
    for path in PATHS:
        text, mode = file_state(root, path)
        after_hash = sha256_text(text) if text is not None else None
        if after_hash != historical["after"][str(path)] or mode != completed["afterModes"][str(path)]:
            raise SetupError(f"post-migration content or mode drifted: {path}")
        if path not in expected:
            continue
        candidates = [record for record in records if record["destination"] == str(path)]
        if len(candidates) != 1:
            raise SetupError(f"missing or ambiguous backup record for {path}")
        record = candidates[0]
        before = historical["before"][str(path)]
        if record["before"] != before or record["afterHash"] != after_hash:
            raise SetupError(f"backup metadata drifted: {path}")
        def saved(name):
            filename = record[name]
            if filename is None:
                return None
            if Path(filename).name != filename or not filename.endswith("." + name):
                raise SetupError("unsafe migration backup filename")
            return migration.read_text(backup / filename)
        original, proposed = saved("original"), saved("proposed")
        if (proposed != text or (original is not None) != before["exists"]
                or sha256_text(original or "") != before["hash"]):
            raise SetupError(f"backup bytes drifted: {path}")
        changes[path] = ((text, mode), (original, before["mode"]))
    if (len(records) != len(changes) or migration.CONTRACT_PATH not in changes
            or changes[migration.CONTRACT_PATH][1][0] is None):
        raise SetupError("backup is incomplete or has unexpected records")
    return historical, changes


def build_plan(root: Path, route: dict, entry: dict, codex_home: Path, rollback: dict, diagnostic: str) -> dict:
    current = migration.discover(root)
    if current["legacyContract"] or not entry.get("backup"):
        raise SetupError("incompatible policy requires an exact completed retirement backup and reviewed repair")
    backup = Path(entry["backup"])
    try:
        historical, changes = backup_plan(backup, root, current, codex_home)
    except (KeyError, TypeError, AttributeError) as error:
        raise SetupError("invalid completed migration backup manifest") from error
    if not entry.get("dependencyReview"):
        raise migration.DeferredMigration("review Run dependencies before reverse migration")
    homes = [Path(hop["home"]["root"]) for hop in route["route"]]
    dependencies = migration.run_snapshot(root, homes, entry["dependencyReview"], current["git"].get("repository"))
    evidence = {"rollback": rollback, "repository": route, "backup": str(backup),
                "forwardPlan": sha256_text(canonical_json(historical)), "git": git_state(root),
                "currentPolicy": current, "restoredPolicy": historical["oldPolicy"],
                "targetDiagnostic": diagnostic, "dependencies": dependencies,
                "changes": {str(path): [{"hash": sha256_text(text) if text is not None else None, "mode": mode}
                                        for text, mode in values] for path, values in changes.items()}}
    return {"changes": changes, "evidence": evidence, "token": sha256_text(canonical_json(evidence)), "homes": homes}


def write_state(root: Path, path: Path, state: tuple[str | None, int | None]) -> None:
    ensure_safe_target(root, root / path)
    text, mode = state
    if text is None:
        (root / path).unlink()
    else:
        atomic_write(root / path, text.encode("utf-8"))
        (root / path).chmod(mode)


def apply(root: Path, plan: dict, recheck, codex_home: Path, rollback: dict, report: dict) -> None:
    changes = plan["changes"]
    backup = migration.migration_backup_directory(root, codex_home)
    report["recoveryBackup"] = str(backup)
    records = []
    for index, (path, states) in enumerate(changes.items()):
        names = []
        for kind, (text, mode) in zip(("before", "after"), states):
            name = f"{index}.{kind}"
            if text is not None:
                atomic_write(backup / name, text.encode("utf-8"))
                if migration.read_text(backup / name) != text:
                    raise SetupError(f"recovery backup verification failed: {path}")
            names.append({"file": name if text is not None else None, "mode": mode})
        records.append({"destination": str(path), "before": names[0], "after": names[1]})
    atomic_write(backup / "reverse-manifest.json", canonical_json({"token": plan["token"], "evidence": plan["evidence"], "files": records}).encode("utf-8"))
    touched = []
    evidence = plan["evidence"]
    policy = evidence["currentPolicy"]
    try:
        recheck(plan["token"])
        for path, (before, after) in changes.items():
            recheck(None)
            if file_state(root, path) != before:
                raise SetupError(f"{path} drifted after approval")
            # The bytes may already have changed if chmod fails after atomic replacement.
            touched.append(path)
            write_state(root, path, after)
        restored = migration.discover(root)
        old = evidence["restoredPolicy"]
        if any(restored[key] != old[key] for key in ("sourceHashes", "completeVerification", "focusedVerification", "restrictions", "legacyContract")):
            raise SetupError("restored policy differs from reviewed original")
        valid, details = target_validation(root, codex_home, rollback, policy["git"].get("remote"))
        if not valid:
            raise SetupError(f"restored version does not accept reverse migration: {details}")
        recheck(None)
        final_git = git_state(root)
        if any(final_git[key] != evidence["git"][key] for key in ("index", "head", "common")):
            raise SetupError("Git index or HEAD changed during reverse migration")
        for path, (_, after) in changes.items():
            if file_state(root, path) != after:
                raise SetupError(f"written file drifted: {path}")
        atomic_write(backup / "reverse-completed.json", canonical_json({"planToken": plan["token"], "verification": details}).encode("utf-8"))
    except (Exception, KeyboardInterrupt) as error:
        failures = []
        for path in reversed(touched):
            try:
                before, after = changes[path]
                actual = file_state(root, path)
                if actual == before:
                    continue
                if actual[0] != after[0] or actual[1] not in {before[1], after[1], 0o644 if before[1] is None else before[1]}:
                    raise SetupError(f"{path} changed during recovery; preserve intervening edit")
                write_state(root, path, before)
            except (Exception, KeyboardInterrupt) as recovery_error:
                failures.append(str(recovery_error))
        if failures:
            raise SetupError(f"reverse migration incomplete; reconcile from {backup}: {failures}") from error
        raise SetupError(f"reverse migration failed; original contents restored: {error}") from error
    report["status"] = "applied"
    report["verification"] = "Restored package Setup validated; retain this repair evidence for Configuration Reconciliation and separate delivery approvals."


def coordinate(args, entries, approvals):
    def process(root, source, route, entry, approved, report):
        rollback = verify_rollback(args.codex_home, args.rollback_report)
        selected = Path(route["root"])
        if home.authorized(root, source, route["selector"], "read") != route:
            raise SetupError("selected route drifted")
        ensure_safe_target(selected, selected / migration.TRACKER)
        git = git_evidence(selected, migration.read_text(selected / migration.TRACKER))
        valid, diagnostic = target_validation(selected, args.codex_home, rollback, git.get("remote"))
        report["targetValidation"] = diagnostic
        if valid:
            report["status"] = "compatible"
            return
        if "Project Contract must be a regular file" not in diagnostic or (selected / migration.CONTRACT_PATH).exists():
            raise SetupError("restored release reports a different Setup conflict; review its specific repair")
        current = migration.discover(selected)
        report["status"] = "needs-migration"
        if approved is None and not entry.get("backup"):
            report["reason"] = "review exact restored policy requirements and select completed forward migration backup"
            return
        def verify_write():
            if verify_rollback(args.codex_home, args.rollback_report) != rollback:
                raise SetupError("rollback target changed")
            write = home.authorized(root, source, route["selector"], "write")
            if any(write[key] != route[key] for key in ("route", "root", "repository")):
                raise SetupError("selected route drifted")
            return write

        def recheck(token):
            verify_write()
            if token is not None:
                compatible, observed = target_validation(selected, args.codex_home, rollback, git.get("remote"))
                if compatible or observed != diagnostic:
                    raise SetupError("restored package compatibility evidence changed; preview again")
                fresh = build_plan(selected, route, entry, args.codex_home, rollback, diagnostic)
                if fresh["token"] != token:
                    raise SetupError("reverse migration evidence changed; preview again")
            elif migration.run_snapshot(selected, plan["homes"], entry["dependencyReview"], current["git"].get("repository")) != plan["evidence"]["dependencies"]:
                raise migration.DeferredMigration("Run dependency evidence changed")
        report["writePermission"] = verify_write()
        plan = build_plan(selected, route, entry, args.codex_home, rollback, diagnostic)
        recheck(plan["token"])
        report["approvalToken"] = plan["token"]
        report["evidence"] = plan["evidence"]
        if approved is None:
            output = io.StringIO()
            with redirect_stdout(output):
                for path, (before, after) in plan["changes"].items():
                    print_diff(selected / path, before[0] or "", after[0] or "", selected)
            report["preview"] = output.getvalue()
            return
        if approved != plan["token"]:
            raise SetupError("approved reverse migration token changed; preview again")
        apply(selected, plan, recheck, args.codex_home, rollback, report)
    return home.coordinate(args.home.resolve(strict=True), entries, approvals, process_repository=process)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("home", type=Path)
    parser.add_argument("--codex-home", type=Path, required=True)
    parser.add_argument("--rollback-report", type=Path, required=True)
    parser.add_argument("--selection", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirmed", action="store_true")
    parser.add_argument("--approve", nargs=2, action="append", default=[], metavar=("SELECTOR", "TOKEN"))
    args = parser.parse_args()
    try:
        verify_rollback(args.codex_home, args.rollback_report)
        entries = read_json(args.selection) if args.selection else {}
        for selector, entry in entries.items():
            if selector != ".":
                home.selector_parts(selector)
            if (not isinstance(entry, dict) or set(entry) - {"backup", "dependencyReview"}
                    or any(not isinstance(value, str) or not value.strip() for value in entry.values())):
                raise SetupError("invalid reverse migration selection")
        approvals = dict(args.approve)
        if args.apply:
            if not args.confirmed or not approvals or len(approvals) != len(args.approve) or set(approvals) - set(entries):
                raise SetupError("apply requires separate exact repository preview tokens and confirmation")
        elif args.confirmed or approvals:
            raise SetupError("only apply accepts approval options")
        result = coordinate(args, entries, approvals if args.apply else None)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if args.apply and any(row["status"] not in {"applied", "compatible", "unapproved"} for row in result["repositories"]):
            raise SystemExit(1)
    except (SetupError, OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
        raise SystemExit(f"Reverse migration blocked: {error}") from None


if __name__ == "__main__":
    main()
