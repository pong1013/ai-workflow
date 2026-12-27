#!/usr/bin/env python3
"""Recheck an affected Full Workflow operation without changing repository state."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parent / "setup-home-repo-permissions/scripts"))
sys.path.insert(0, str(SKILL.parent / "setup-matt-pocock-skills/scripts"))
from check_permissions import check, environment_evidence, load_local
from configure_repository import SetupError, ensure_safe_target
from resolve_feature import common_home, validate_route_identities
from resolve_project import identity, navigation_for, selector_parts, lexical_checkout
from runtime_permissions import home_profile_evidence
from runtime_grants import validate_runtime_configuration, validate_target_checkpoint
from setup_permissions import (CHECKPOINT_DIRECTORY, DECISIONS, checkpoint_directory, checkpoint_ignored,
                               read_policy, read_target, git, current_level, GLOBAL_SENSITIVE, home_identity, verify_identity)
from shared_policy import domain_allowed, tool_name, PROTECTED_PATTERNS, GLOB_SCAN_MAX_DEPTH

REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
CHECKPOINT_FILE = re.compile(r"\.agents/runs/[A-Za-z0-9_.-]+\.json")

# Extra read and controller-only operations have corresponding existing
# authority boundaries; all external operations come from the state machine.
ADDITIONAL_AUTHORITIES = {
    "read-repository": None,
    "test-repository": "approved-work-scope",
    "read-tracker": None,
    "link-tracker-relationships": "ticket-breakdown",
    "apply-ticket-handoff": "approved-work-scope",
    "replace-ticket-worktree": "ticket-workspace-authority",
}


def registry() -> tuple[dict, dict]:
    model = json.loads((SKILL / "references/state-machine.json").read_text(encoding="utf-8"))
    mapping = model["homePermissionPolicy"]["operations"]
    authorities = {item["operation"]: item["authorizedBy"] for item in model["externalOperations"]}
    authorities.update(ADDITIONAL_AUTHORITIES)
    if set(mapping) != set(authorities):
        raise SetupError("permission operation mapping does not cover the controller registry")
    return mapping, authorities


def find_scope(selection: dict, name: str) -> dict | None:
    matches = [item for item in selection["projects"] if item["repository"].casefold() == name.casefold()]
    if len(matches) > 1:
        raise SetupError("duplicate selected repository identity")
    return matches[0] if matches else None


def check_selection(selection: dict) -> tuple[Path, dict, list[dict]]:
    launch = selection["launch"]
    root = Path(launch["root"])
    if (not root.is_absolute() or root.resolve(strict=True) != root
            or identity(root).casefold() != launch["repository"].casefold()):
        raise SetupError("launch repository identity drift")
    projects = selection["projects"]
    names = [item["repository"].casefold() for item in projects]
    if not projects or len(set(names)) != len(names):
        raise SetupError("invalid selected repository scope")
    pointers = navigation_for(root)
    if selection["mode"] == "standalone":
        if pointers or projects != [launch] or selection.get("routes"):
            raise SetupError("standalone selection no longer identifies one standalone checkout")
        return root, launch, []
    if selection["mode"] != "home" or not pointers:
        raise SetupError("invalid or drifted Home selection")
    routes = selection["routes"]
    if ({item["repository"].casefold() for item in routes} != set(names) or len(routes) != len(names)
            or any(find_scope(selection, route["repository"])["root"] != route["root"] for route in routes)):
        raise SetupError("selected routes do not match selected repositories")
    for selected in routes:
        hops = selected["route"]
        if not hops:
            if (selected["selector"] is not None or selected["permissionLevel"] is not None
                    or selected["root"] != launch["root"] or selected["repository"] != launch["repository"]):
                raise SetupError("empty Home route must exactly identify the selected launch Home")
            continue
        leaf = hops[-1]
        if (selected["root"] != leaf["target"]["root"] or selected["repository"] != leaf["target"]["repository"]
                or selected["permissionLevel"] != leaf["permissionLevel"]
                or selector_parts(selected["selector"]) != [hop["alias"] for hop in hops]):
            raise SetupError("selected repository differs from its verified route leaf")
    validate_route_identities(launch, routes)
    return root, launch, routes


def tracker_destination(selection: dict, name: str, operation: str, ticket_id: str | None) -> list[str]:
    """Check the exact routed artifact and return its affected repositories."""
    specification = selection.get("specification")
    tickets = selection.get("tickets", [])
    if operation in {"repair-merged-issue", "mirror-issue-repair-grant"}:
        rows = [row for row in [specification, *tickets] if row and row.get("issue") == ticket_id]
        if (not ticket_id or len(rows) != 1 or rows[0]["repository"] != name
                or not re.fullmatch(re.escape(name) + r"#[1-9][0-9]*", ticket_id)):
            raise SetupError("repair requires the exact routed qualified issue")
    elif operation == "create-parent-specification-issue":
        rows = [specification] if specification else []
    elif operation in {"create-ticket-sub-issues", "link-tracker-relationships"}:
        if not ticket_id:
            raise SetupError("tracker ticket operation requires its exact draft ticket ID")
        chosen = [item for item in tickets if item["id"] == ticket_id]
        if len(chosen) != 1:
            raise SetupError("ticket ID is missing or ambiguous")
        rows = chosen + ([specification] if operation == "link-tracker-relationships" and specification else [])
    else:
        rows = ([specification] if specification else []) + tickets
    affected = []
    for row in rows:
        if row["repository"].casefold() != name.casefold():
            continue
        repositories = row["repositories"]
        if (not repositories or len(set(item.casefold() for item in repositories)) != len(repositories)
                or any(find_scope(selection, item) is None for item in repositories)):
            raise SetupError("tracker artifact scope is not a verified selected repository set")
        destination = repositories[0] if len(repositories) == 1 else common_home(selection, repositories)
        if destination.casefold() != name.casefold():
            raise SetupError("tracker artifact destination differs from verified scope routing")
        affected.extend(repositories)
    if not affected and operation in {"create-parent-specification-issue", "create-ticket-sub-issues",
                                      "link-tracker-relationships"}:
        raise SetupError("tracker operation destination does not match its routed artifact")
    return sorted(set(affected))


def route_for(name: str, routes: list[dict], launch: dict, tracker_only: bool) -> tuple[str | None, list[dict], str]:
    if name.casefold() == launch["repository"].casefold():
        return None, [], launch["root"]
    candidates = []
    for selected in routes:
        route = selected["route"]
        aliases = selector_parts(selected["selector"]) if selected["selector"] is not None else []
        if len(aliases) != len(route) or [hop["alias"] for hop in route] != aliases:
            raise SetupError("recorded selector and route chain disagree")
        for index, hop in enumerate(route):
            target = hop["target"]
            if (target["repository"].casefold() == name.casefold()
                    and (index == len(route) - 1 or tracker_only and target["role"] == "project-home")):
                candidates.append(("/".join(aliases[:index + 1]), route[:index + 1], target["root"]))
    if not candidates or any(item != candidates[0] for item in candidates):
        raise SetupError("operation destination has no unique verified selected route")
    return candidates[0]


def verify_home_write_boundaries(root: Path, profile: dict, manifest: dict) -> None:
    records, _ = read_policy(read_target(root, DECISIONS))
    declared = [lexical_checkout(root, raw) for alias, (raw, repository) in navigation_for(root).items()
                if current_level(records.get(alias, {}), repository, raw) != "Deny"]
    for raw, access in profile.get("filesystem", {}).items():
        path = Path(raw)
        if access != "write" or root not in path.parents or path == root / CHECKPOINT_DIRECTORY:
            continue
        if any(checkout == path or checkout in path.parents for checkout in declared):
            continue
        # A symlinked checkout, linked Git directory, or nested child outside
        # its direct lexical parent may be separately governed. Reverify only
        # the specific recorded route whose grant physically overlaps Home.
        for selector, entry in manifest["routes"].items():
            ancestry = entry["ancestry"]
            possible = {Path(item["target"]["root"]) for item in ancestry}
            possible.update(Path(metadata) for item in ancestry for metadata in item["gitMetadataPaths"])
            if not any(item == path or item in path.parents for item in possible):
                continue
            observed = check(root, selector, "read")
            if observed["operationBlocked"]:
                continue
            verified = {Path(hop["target"]["root"]) for hop in observed["route"]}
            verified.update(Path(metadata) for item in ancestry for metadata in item["gitMetadataPaths"])
            if any(item == path or item in path.parents for item in verified):
                break
        else:
            raise SetupError("Home contains a write grant outside its checkpoint or a verified governed route")


def check_home_self(root: Path, output: dict, domain: str | None, tool: str | None,
                    checkpoint: str | None, connector: bool) -> None:
    manifest, config, hooks_match = load_local(root)
    validate_runtime_configuration(root, config, manifest, tool)
    _, shared = read_policy(read_target(root, DECISIONS))
    if manifest["shared"] != shared or not hooks_match:
        raise SetupError("Home shared runtime policy or SessionStart registration drifted")
    if tool is not None and (shared["tools"].get(tool_name(tool)) != "Allow" or tool not in manifest["tools"]):
        raise SetupError("requested tool is outside the approved Home shared boundary")
    profile = config.get("permissions", {}).get("ai-workflow-home", {})
    evidence = home_profile_evidence(config, str(root),
                                     {key: entry["ancestry"] for key, entry in manifest["routes"].items()})
    if evidence != manifest.get("homeConfiguration"):
        raise SetupError("Home launch configuration boundary drifted; preview a repair")
    if evidence["mode"] == "profile":
        rules = evidence["filesystem"]
        if (evidence["selector"] != "ai-workflow-home" or evidence["legacyOverride"]
                or set(evidence["profileKeys"]) != {"filesystem", "workspace_roots", "network"}
                or evidence["workspaceRoot"] is not True
                or rules.get(":minimal") != "read"
                or set(key for key in rules if key.startswith(":")) != {":minimal", ":workspace_roots"}
                or rules.get("glob_scan_max_depth") != GLOB_SCAN_MAX_DEPTH
                or rules.get(":workspace_roots") != {pattern: "deny" for pattern in PROTECTED_PATTERNS}
                or any(rules.get(path) != "deny" for path in GLOBAL_SENSITIVE)
                or rules.get(str(root)) != "read"
                or any(value == "write" and Path(path) != root / CHECKPOINT_DIRECTORY
                       for path, value in rules.items())):
            raise SetupError("generated Home profile conflicts with its narrow shared boundary")
        verify_home_write_boundaries(root, profile, manifest)
        network = profile.get("network", {})
        domains = network.get("domains", {})
        if (network.get("enabled") is not bool(domains)
                or set(domains) - set(shared["networkDomains"])
                or any(value != "allow" for value in domains.values())
                or domains and evidence["proxy"] is not True):
            raise SetupError("generated Home network profile conflicts with approved shared policy")
    elif evidence["selector"] is not None or evidence["legacyWorkspaceOverride"]:
        raise SetupError("legacy Home configuration has conflicting selectors")
    if domain is not None:
        if (not domain_allowed(shared["networkDomains"], domain)
                or profile and not domain_allowed(list(profile.get("network", {}).get("domains", {})), domain)):
            raise SetupError("requested network domain is outside the approved Home shared boundary")
        if not connector and (not profile.get("network", {}).get("enabled")
                              or not domain_allowed(list(profile["network"].get("domains", {})), domain)
                              or config.get("features", {}).get("network_proxy") is not True):
            raise SetupError("generated Home network proxy boundary is unavailable")
    if checkpoint is not None:
        verify_checkpoint(root, checkpoint)
        if (manifest.get("checkpoint") != {"path": CHECKPOINT_DIRECTORY.as_posix() + "/", "grant": "write"}
                or config.get("default_permissions") != "ai-workflow-home"
                or "sandbox_mode" in config or "sandbox_workspace_write" in config
                or profile.get("filesystem", {}).get(str(root)) != "read"
                or profile["filesystem"].get(str(root / CHECKPOINT_DIRECTORY)) != "write"
                or any(profile["filesystem"].get(str(parent)) == "write"
                       for parent in (root / ".agents", *root.parents))
                or not checkpoint_directory(root) or not checkpoint_ignored(root)):
            raise SetupError("narrow ignored Home checkpoint grant is missing, drifted or unsupported")
    output["configurationStatus"] = "matched" if checkpoint is not None else "self-managed"
    output["reasons"].append("launch Home has no governing ancestor decision; actual host restrictions and existing Gates apply")


def verify_checkpoint(root: Path, checkpoint: str) -> None:
    if not CHECKPOINT_FILE.fullmatch(checkpoint):
        raise SetupError("checkpoint must be an exact .agents/runs/<feature-id>.json path")
    checkpoint_directory(root)
    ensure_safe_target(root, root / checkpoint)
    if git(root, "check-ignore", "--quiet", checkpoint).returncode != 0:
        raise SetupError("checkpoint path must be ignored by Git")


def verify_workspace(registered: Path, requested: str, launch: Path, chain: list[dict]) -> Path:
    workspace = Path(requested)
    if not workspace.is_absolute() or Path(os.path.abspath(workspace)) != workspace:
        raise SetupError("operation workspace must be its exact canonical checkout")
    owners = {launch, *(Path(hop["home"]["root"]) for hop in chain)}
    for owner in owners:
        records, _ = read_policy(read_target(owner, DECISIONS))
        for alias, (raw, repository) in navigation_for(owner).items():
            if current_level(records.get(alias, {}), repository, raw) == "Deny":
                denied = lexical_checkout(owner, raw)
                if denied == workspace or denied in workspace.parents:
                    raise SetupError("operation workspace overlaps a denied registered path")
    listed = git(registered, "worktree", "list", "--porcelain", "-z")
    if listed.returncode or "worktree " + str(workspace) not in listed.stdout.split("\0"):
        raise SetupError("operation workspace is not registered to the selected repository")
    if workspace.resolve(strict=True) != workspace:
        raise SetupError("operation workspace must be its exact canonical checkout")
    observed = git(workspace, "rev-parse", "--show-toplevel")
    if observed.returncode or Path(observed.stdout.strip()) != workspace:
        raise SetupError("operation workspace is not an exact Git worktree root")
    expected_git = git(registered, "rev-parse", "--path-format=absolute", "--git-common-dir")
    actual_git = git(workspace, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if (expected_git.returncode or actual_git.returncode
            or Path(expected_git.stdout.strip()).resolve() != Path(actual_git.stdout.strip()).resolve()):
        raise SetupError("operation workspace does not belong to the registered repository")
    registered_identity = home_identity(registered)
    verify_identity(workspace, registered_identity["trackerRepository"], registered_identity["remoteName"])
    return workspace


def evaluate(selection: dict, name: str, operation: str, domain: str | None = None,
             tool: str | None = None, checkpoint: str | None = None, ticket_id: str | None = None,
             connector: bool = False, workspace_root: str | None = None) -> dict:
    mapping, gates = registry()
    if operation not in mapping or not REPOSITORY.fullmatch(name):
        raise SetupError("unknown permission operation or repository identity")
    policy = mapping[operation]
    action, target_kind = policy["action"], policy["target"]
    output = {"repository": name, "operation": operation, "action": action,
              "targetKind": target_kind, "decisionAllows": None, "configurationStatus": "unverified",
              "effectiveStatus": "unverified", "operationBlocked": True, "requiresGate": gates[operation],
              "hostCapabilityRequired": True, "approvalAuthority": False, "reasons": [],
              "sessionEvidence": environment_evidence()}
    try:
        root, launch, routes = check_selection(selection)
        selected = find_scope(selection, name)
        tracker_only = target_kind == "tracker"
        remote = tracker_only or action in {"push", "pr"}
        if remote and (not tool or not domain):
            raise SetupError("remote operation requires its explicit tool and concrete network domain")
        if connector and (not remote or action == "push"):
            raise SetupError("connector mode is only applicable to independent host tracker or PR tools")
        if target_kind == "checkpoint":
            if checkpoint is None:
                raise SetupError("checkpoint operation requires its exact ignored path")
        elif checkpoint is not None:
            raise SetupError("checkpoint path supplied for a different operation")
        if tracker_only:
            affected = tracker_destination(selection, name, operation, ticket_id)
            if selected is None and not affected:
                raise SetupError("tracker-only destination is outside verified artifact routing")
            # Verify each affected route for this artifact, without enumerating
            # unrelated selected repositories. No tracker mutation occurs here.
            for repository in affected:
                selector, chain, checkout = route_for(repository, routes, launch, False)
                if selector is not None:
                    measured = check(root, selector, "read")
                    if measured["operationBlocked"] or measured.get("route") != chain:
                        raise SetupError("affected tracker artifact route evidence is unavailable or drifted")
        elif selected is None and not (target_kind == "checkpoint" and
                                          name.casefold() == launch["repository"].casefold()):
            raise SetupError("repository is outside the selected operation scope")
        selector, chain, checkout = route_for(name, routes, launch, tracker_only)
        output["registeredRoot"] = checkout
        output["selector"] = selector
        if selector is None:
            if selection["mode"] == "home":
                check_home_self(root, output, domain, tool, checkpoint, connector)
            else:
                output["configurationStatus"] = "standalone"
                output["reasons"].append("standalone checkout uses existing host capability and approval checks")
        else:
            diagnostic = check(root, selector, action, domain, tool, connector=connector)
            for key in ("decisionAllows", "configurationStatus", "effectiveStatus", "operationBlocked",
                        "sessionEvidence"):
                output[key] = diagnostic[key]
            output["reasons"].extend(diagnostic["reasons"])
            if output["operationBlocked"]:
                return output
            if diagnostic.get("route") != chain:
                raise SetupError("live registered route differs from selected repository evidence")
            if tracker_only and chain[-1]["target"]["role"] == "project-home":
                _, owner_shared = read_policy(read_target(Path(checkout), DECISIONS))
                if (not domain_allowed(owner_shared["networkDomains"], domain)
                        or owner_shared["tools"].get(tool_name(tool)) != "Allow"):
                    raise SetupError("tracker Home's own live shared decisions deny the requested host or tool")
        workspace = Path(checkout)
        if workspace_root is not None:
            if tracker_only:
                raise SetupError("tracker-only operation does not select a product workspace")
            workspace = verify_workspace(workspace, workspace_root, root, chain)
        output["workspaceRoot"] = str(workspace)
        if checkpoint is not None and not (selection["mode"] == "home" and selector is None):
            if selection["mode"] == "home":
                manifest, config, _ = load_local(root)
                validate_target_checkpoint(config, manifest, selector, Path(checkout), workspace)
            verify_checkpoint(workspace, checkpoint)
        if checkpoint is not None and selection["mode"] == "home" and selector is None and workspace != root:
            raise SetupError("Home checkpoint must remain in its approved launch checkout")
        output["operationBlocked"] = False
        if connector:
            output["reasons"].append("command network proxy does not govern connector host access")
        output["reasons"].append("permission diagnostics are evidence only; revalidate actual operation paths, host capability and existing Gate authority")
    except (SetupError, OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
        output["operationBlocked"] = True
        output["configurationStatus"] = "drift"
        output["effectiveStatus"] = "denied-by-conflict"
        output["reasons"].append(str(error) if isinstance(error, SetupError) else "invalid or unavailable operation evidence")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("selection", type=Path)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--operation", required=True)
    parser.add_argument("--network-domain")
    parser.add_argument("--tool")
    parser.add_argument("--checkpoint-path")
    parser.add_argument("--ticket-id")
    parser.add_argument("--connector", action="store_true")
    parser.add_argument("--workspace-root")
    args = parser.parse_args()
    try:
        selection = json.loads(args.selection.read_text(encoding="utf-8"))
        response = evaluate(selection, args.repository, args.operation, args.network_domain, args.tool,
                            args.checkpoint_path, args.ticket_id, args.connector, args.workspace_root)
        print(json.dumps(response, indent=2))
    except (SetupError, OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit("Permission guard failed: " + str(error)) from None


if __name__ == "__main__":
    main()
