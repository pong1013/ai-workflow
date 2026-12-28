#!/usr/bin/env python3
"""Coordinate independent, explicitly selected Home repository migrations."""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
SKILLS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILLS / "setup-home-repo-permissions/scripts"))
sys.path.insert(0, str(SKILLS / "setup-matt-pocock-skills/scripts"))

import project_migration as migration
from check_permissions import check
from configure_repository import SetupError, canonical_json, sha256_text
from runtime_permissions import RUNTIME, load_manifest
from resolve_feature import validate_route_identities
from resolve_project import navigation_for, selector_parts
from setup_permissions import DECISIONS, current_level, home_identity, read_policy, read_target


class PermissionBlocked(SetupError):
    def __init__(self, evidence):
        self.evidence = evidence
        super().__init__("; ".join(evidence["reasons"]))


def children(root: Path, prefix: str = "") -> list[dict]:
    """List declarations and decision levels without entering any child."""
    decisions, _ = read_policy(read_target(root, DECISIONS))
    return [{"selector": prefix + alias, "repository": repository,
             "permissionLevel": current_level(decisions.get(alias, {}), repository, raw)}
            for alias, (raw, repository) in sorted(navigation_for(root).items())]


def authorized(root: Path, source: dict, selector: str, action: str) -> dict:
    if selector == ".":
        if home_identity(root)["trackerRepository"] != source["repository"]:
            raise SetupError("launch checkout identity drifted")
        return {**source, "selector": selector, "route": [], "permissionLevel": None,
                "effectiveStatus": "unverified", "configurationStatus": "self-managed"}
    evidence = check(root, selector, action, require_setup=False)
    if evidence["operationBlocked"]:
        raise PermissionBlocked(evidence)
    hops = evidence["route"]
    if hops[0]["home"] != source:
        raise SetupError("selected route no longer belongs to the launch Home")
    leaf = hops[-1]["target"]
    return {"root": leaf["root"], "repository": leaf["repository"], "selector": selector,
            "route": hops, "permissionLevel": evidence["level"],
            "effectiveStatus": evidence["effectiveStatus"],
            "configurationStatus": evidence["configurationStatus"]}


def selection_entries(path: Path | None) -> dict:
    if path is None:
        return {}
    entries = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(entries, dict):
        raise SetupError("selection must be an object keyed by exact repository selectors")
    for selector, entry in entries.items():
        if selector != ".":
            selector_parts(selector)
        if (not isinstance(entry, dict) or set(entry) - {
                "agentsFile", "trackerFile", "reviewFile", "dependencyReview"}
                or any(not isinstance(value, str) or not value.strip() for value in entry.values())):
            raise SetupError(f"invalid reviewed migration inputs for {selector}")
    return entries


def migration_args(entry: dict, route: dict) -> argparse.Namespace:
    def draft(name):
        return Path(entry[name]) if name in entry else None
    return argparse.Namespace(
        repository=Path(route["root"]), agents_file=draft("agentsFile"),
        tracker_file=draft("trackerFile"), review_file=draft("reviewFile"),
        # Every external checkpoint root here is an already verified route ancestor.
        run_root=[Path(hop["home"]["root"]) for hop in route["route"]],
        dependency_review=entry.get("dependencyReview"), confirmed=False, plan_token=None,
    )


def approval_token(route: dict, plan: dict) -> str:
    return sha256_text(canonical_json({"selector": route["selector"], "root": route["root"],
                                      "repository": route["repository"], "route": route["route"],
                                      "projectPlan": plan["token"]}))


def error_report(report: dict, error: Exception) -> None:
    if isinstance(error, PermissionBlocked):
        report["status"] = ("denied" if error.evidence["effectiveStatus"] == "denied-by-decision"
                            else "conflict")
        report["permission"] = error.evidence
    elif isinstance(error, migration.DeferredMigration):
        report["status"] = "delayed"
    else:
        report["status"] = "conflict"
    report["reason"] = str(error)


def process(root: Path, source: dict, route: dict, entry: dict, approved: str | None, report: dict) -> None:
    current = authorized(root, source, route["selector"], "read")
    if current != route:
        raise SetupError("selected route drifted; preview again")
    args = migration_args(entry, route)
    policy = migration.discover(args.repository)
    report["migrationRequired"] = policy["legacyContract"]
    if not policy["legacyContract"]:
        migration.validate_setup(args.repository, policy["git"].get("remote"))
        report["status"] = "compatible"
        return

    def verify_write():
        current = authorized(root, source, route["selector"], "write")
        if current["route"] != route["route"] or current["root"] != route["root"] or current["repository"] != route["repository"]:
            raise SetupError("selected route drifted; preview and approve again")
        return current

    report["writePermission"] = verify_write()
    try:
        migration.run_snapshot(args.repository, args.run_root, args.dependency_review, policy["git"].get("repository"))
    except (OSError, ValueError) as error:
        raise migration.DeferredMigration("Run dependency evidence is unavailable; migration deferred") from error
    if not args.agents_file or not args.review_file:
        if approved is not None:
            raise SetupError("missing approved migration drafts")
        report["status"] = "needs-migration"
        report["reason"] = "prepare exact AGENTS.md and instruction disposition drafts"
        return
    plan = migration.build_plan(args)
    if plan is None:
        report["status"] = "compatible"
        return
    token = approval_token(route, plan)
    report["approvalToken"] = token
    if approved is None:
        report["status"] = "needs-migration"
        output = io.StringIO()
        with redirect_stdout(output):
            migration.print_preview(plan)
        report["preview"] = output.getvalue()
        return
    if token != approved:
        raise SetupError("approved repository migration token changed; preview and approve again")
    args.confirmed = True
    args.plan_token = plan["token"]
    output = io.StringIO()
    try:
        with redirect_stdout(output):
            migration.apply(args, plan, recheck_authority=verify_write)
    finally:
        report["migrationLog"] = output.getvalue()
    report["status"] = "applied"
    report["verification"] = "shared Setup and migrated project policy validated; complete verification and delivery remain separate"


def coordinate(root: Path, entries: dict, approvals: dict | None, *, process_repository=process) -> dict:
    source = {"root": str(root), "repository": home_identity(root)["trackerRepository"]}
    report = {"launch": source, "declaredChildren": children(root), "repositories": []}
    routes = {}
    rows = {}
    for selector in entries:
        row = {"selector": selector}
        report["repositories"].append(row)
        if approvals is not None and selector not in approvals:
            row["status"] = "unapproved"
            continue
        rows[selector] = row
        try:
            route = authorized(root, source, selector, "read")
            row.update({"repository": route["repository"], "root": route["root"], "readPermission": route})
            if selector != ".":
                row["declaredChildren"] = children(Path(route["root"]), selector + "/")
            routes[selector] = route
        except (SetupError, OSError, ValueError, RuntimeError) as error:
            error_report(row, error)

    # Conflicting identities/ancestries invalidate both overlapping selections,
    # without preventing unrelated routes from being individually reviewed.
    selectors = list(routes)
    for index, selector in enumerate(selectors):
        for other in selectors[index + 1:]:
            first, second = routes[selector], routes[other]
            try:
                if first["root"] == second["root"] or first["repository"].casefold() == second["repository"].casefold():
                    raise SetupError("selected migrations share a repository identity or checkout")
                validate_route_identities(source, [first, second])
            except SetupError as error:
                error_report(rows[selector], error)
                error_report(rows[other], error)

    for selector, route in routes.items():
        row = rows[selector]
        if row.get("status") == "conflict":
            continue
        try:
            process_repository(root, source, route, entries[selector], approvals.get(selector) if approvals is not None else None, row)
        except (SetupError, OSError, ValueError, RuntimeError) as error:
            error_report(row, error)
    return report


REPAIR_ASSETS = (Path(".github/workflows/issue-repair.yml"),
                 Path("skills/ai-workflow/scripts/issue_repair.py"))


def inventory_row(route: dict) -> dict:
    """Compare against this verified release checkout, without applying Setup."""
    root = Path(route["root"])
    policy = migration.discover(root)
    if policy["git"]["repository"] != route["repository"]:
        raise SetupError("inventory repository identity drifted")
    differences = []
    if policy["legacyContract"]:
        differences.append(str(migration.CONTRACT_PATH))
    tracker = migration.read_text(root / migration.TRACKER)
    if migration.migrate_github_tracker(tracker) != tracker:
        differences.append(str(migration.TRACKER))
    else:
        migration.validate_setup(root, policy["git"]["remote"])
    hashes = dict(policy["sourceHashes"])
    for path in REPAIR_ASSETS:
        expected = read_target(SKILLS.parent, path)
        if not expected:
            raise SetupError("inventory requires the complete verified release checkout")
        current = read_target(root, path)
        hashes[str(path)] = None if current is None else "sha256:" + hashlib.sha256(current).hexdigest()
        if current != expected:
            differences.append(str(path))
    return {"status": "needs-migration" if differences else "compatible",
            "differences": differences, "sourceHashes": hashes}


def inventory(root: Path) -> dict:
    """Walk declared routes breadth first, never inferring children from disk."""
    source = {"root": str(root), "repository": home_identity(root)["trackerRepository"]}
    enrolled = load_manifest(read_target(root, RUNTIME)).get("routes", {})
    rows = children(root)
    routes = {}
    seen = {}
    for row in rows:
        selector = row["selector"]
        identity = row["repository"].casefold()
        if identity == source["repository"].casefold():
            row.update(status="conflict", reason="cyclic Home navigation to launch repository")
            continue
        if row["permissionLevel"] == "Deny" or selector not in enrolled:
            row.update(status="denied", reason="missing approved read route or local grant")
            continue
        enrollment = enrolled[selector]
        if (not isinstance(enrollment, dict) or not isinstance(enrollment.get("ancestry"), list)
                or any(not isinstance(hop, dict) or "lexicalRoot" in hop for hop in enrollment["ancestry"])):
            row.update(status="conflict", reason="invalid or symlinked enrollment requires explicit review")
            continue
        if identity in seen:
            for item in (seen[identity], row):
                item.update(status="conflict", reason="duplicate repository in inventory")
            continue
        seen[identity] = row
        try:
            route = authorized(root, source, selector, "read")
            if route["repository"] != row["repository"] or route["permissionLevel"] != row["permissionLevel"]:
                raise SetupError("inventory route drifted")
            validate_route_identities(source, [*routes.values(), route])
            routes[selector] = route
            row.update(root=route["root"], readPermission=route)
            if route["route"][-1]["target"]["role"] == "project-home":
                rows.extend(children(Path(route["root"]), selector + "/"))
            row.update(inventory_row(route))
        except (SetupError, OSError, ValueError, RuntimeError) as error:
            error_report(row, error)
            if isinstance(error, PermissionBlocked) and row["status"] == "conflict" and not error.evidence.get("route"):
                row["status"] = "unknown"
    # The launch checkout is self-managed, never a child grant. Keep it
    # separate from traversal so a back edge still fails as a cycle.
    local = dict(source, selector=".", permissionLevel=None)
    try:
        route = authorized(root, source, ".", "read")
        local.update(readPermission=route)
        local.update(inventory_row(route))
    except (SetupError, OSError, ValueError, RuntimeError) as error:
        error_report(local, error)
    rows.insert(0, local)
    conflicts = {row["selector"] for row in rows if row["status"] == "conflict"}
    groups = {key: [] for key in ("compatible", "needs-migration", "permission", "conflict", "unknown")}
    for row in rows:
        if any(row["selector"].startswith(parent + "/") for parent in conflicts):
            row.update(status="conflict", reason="ambiguous or conflicting ancestor")
        status = row["status"]
        if status == "denied" or (status == "needs-migration" and row is not local and row["permissionLevel"] != "Full"):
            status = "permission"
        groups[status].append(row["selector"])
    return {"launch": source, "repositories": rows, "groups": groups}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("home", type=Path)
    parser.add_argument("--inventory", action="store_true", help="Read-only recursive release comparison")
    parser.add_argument("--selection", type=Path, help="JSON object of explicit selectors and reviewed drafts")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirmed", action="store_true")
    parser.add_argument("--approve", nargs=2, action="append", default=[], metavar=("SELECTOR", "TOKEN"))
    args = parser.parse_args()
    try:
        if args.inventory:
            if args.selection is not None or args.apply or args.confirmed or args.approve:
                raise SetupError("inventory is read-only and cannot accept selection or approval options")
            print(json.dumps(inventory(args.home.resolve(strict=True)), ensure_ascii=False, indent=2))
            return
        entries = selection_entries(args.selection)
        approvals = dict(args.approve)
        if args.apply:
            if (not args.confirmed or not approvals or len(approvals) != len(args.approve)
                    or set(approvals) - set(entries) or any(not token.strip() for token in approvals.values())):
                raise SetupError("apply requires explicit confirmation and exact independent preview tokens for selected repositories")
        elif args.confirmed or approvals:
            raise SetupError("only apply accepts approval options")
        report = coordinate(args.home.resolve(strict=True), entries, approvals if args.apply else None)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if args.apply and any(row["status"] not in {"applied", "compatible", "unapproved"} for row in report["repositories"]):
            raise SystemExit(1)
    except (SetupError, OSError, ValueError, RuntimeError) as error:
        raise SystemExit(f"Home migration blocked: {error}") from None


if __name__ == "__main__":
    main()
