#!/usr/bin/env python3
"""Check Fast Workflow's single target and explicitly read-only references."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
SKILL = Path(__file__).resolve().parents[1]
SHARED_GUARD = SKILL.parent / "ai-workflow/scripts/permission_guard.py"
sys.path.insert(0, str(SHARED_GUARD.parent))
from permission_guard import evaluate as evaluate_shared
from configure_repository import SetupError
from resolve_project import selector_parts
from discover_project_policy import discover
from resolve_fast import project_policies, resolve_fast

READ_OPERATIONS = {"read-repository", "read-context"}
LOCAL_OPERATIONS = {
    "read-repository": "read-repository",
    "read-context": "read-repository",
    "check-execution-plan": "commit-ticket",
    "write-repository": "write-repository",
    "test-repository": "test-repository",
    "create-or-switch-branch": "create-or-switch-feature-branch",
    "create-or-switch-worktree": "create-or-switch-feature-worktree",
    "configure-checkpoint-ignore": "configure-checkpoint-ignore",
    "write-run-checkpoint": "write-run-checkpoint",
    "stage-local-commit": "stage-ticket",
    "commit-local": "commit-ticket",
    "write-project-knowledge": "write-project-knowledge",
}
EXPECTED_ACTIONS = {
    "read-repository": "read",
    "write-repository": "write",
    "test-repository": "test",
    "create-or-switch-feature-branch": "branch",
    "create-or-switch-feature-worktree": "worktree",
    "configure-checkpoint-ignore": "write",
    "write-run-checkpoint": "write",
    "stage-ticket": "commit",
    "commit-ticket": "commit",
    "write-project-knowledge": "write",
}


def operation_registry() -> dict:
    model = json.loads((SKILL / "references/state-machine.json").read_text(encoding="utf-8"))
    operations = model["homePermissionPolicy"]["operations"]
    if operations != LOCAL_OPERATIONS:
        raise SetupError("Fast permission mapping is not the registered local-only operation set")
    return operations


def check_shared(selection: dict, repository: str, operation: str, domain: str | None = None,
                 tool: str | None = None, checkpoint: str | None = None,
                 workspace_root: str | None = None) -> dict:
    measurement = evaluate_shared(selection, repository, operation, domain, tool, checkpoint,
                                  workspace_root=workspace_root)
    expected_target = "checkpoint" if operation == "write-run-checkpoint" else "content"
    if (measurement.get("action") != EXPECTED_ACTIONS[operation]
            or measurement.get("targetKind") != expected_target
            or measurement.get("approvalAuthority") is not False):
        raise SetupError("shared diagnostic does not match the local-only Fast operation")
    return measurement


def selection_shape(project: dict) -> dict:
    return {key: value for key, value in project.items() if key != "projectPolicies"}


def comparable_policy(policy: dict) -> dict:
    # Workspace and branch are independently checked against the operation's
    # approved scope; changing branches cannot change the policy itself.
    return {**policy, "git": {key: value for key, value in policy["git"].items()
                             if key != "branch"}}


def recheck_project_policies(primary: dict, measurement: dict) -> dict:
    """Re-discover only the now-authorized selection and actual worktree."""
    if measurement["operationBlocked"]:
        return measurement
    # The shared permission measurement already revalidated the exact live
    # selection; never resolve a second, unverified target to collect evidence.
    observed = project_policies(primary)
    recorded = primary.get("projectPolicies")
    if "projectPolicies" not in primary:
        if any(not policy["legacyContract"] for policy in observed.values()):
            raise SetupError("AGENTS-only Fast selection requires recorded projectPolicies evidence")
    elif (not isinstance(recorded, dict) or recorded.keys() != observed.keys()
          or any(comparable_policy(recorded[name]) != comparable_policy(policy)
                 for name, policy in observed.items())):
        raise SetupError("Fast project policy evidence drift; rediscover and review the affected policy")
    workspace = Path(measurement["workspaceRoot"])
    if "projectPolicies" in primary and str(workspace) != primary["root"]:
        actual = {"root": primary["root"], **discover(workspace)}
        if comparable_policy(actual) != comparable_policy(observed[primary["repository"]]):
            raise SetupError("Fast operation workspace project policy differs from the recorded selection")
    measurement["projectPolicies"] = observed
    return measurement


def single_selection(launch: Path, project: dict, target: str | None) -> dict:
    """Adapt only an exact single-project resolver result to shared guard evidence."""
    if not isinstance(project, dict):
        raise SetupError("Fast requires one single-project resolver result")
    project = selection_shape(project)
    mode = project.get("mode")
    if mode == "standalone":
        if (set(project) != {"mode", "root", "repository"} or target is not None
                or project["root"] != str(launch)):
            raise SetupError("standalone Fast target differs from the launch repository")
        source = {"root": project["root"], "repository": project["repository"]}
        return {"mode": mode, "launch": source, "projects": [source]}
    if (mode != "home" or set(project) != {"mode", "root", "repository", "permissionLevel",
                                          "effectiveStatus", "route"}
            or target is None or not isinstance(project["route"], list) or not project["route"]):
        raise SetupError("Fast Home work requires one explicit selected target and its verified route")
    route = project["route"]
    aliases = selector_parts(target)
    if aliases != [hop["alias"] for hop in route]:
        raise SetupError("Fast target selector differs from the selected resolver route")
    source = route[0]["home"]
    leaf = route[-1]
    if (source["root"] != str(launch) or project["root"] != leaf["target"]["root"]
            or project["repository"] != leaf["target"]["repository"]
            or project["permissionLevel"] != leaf["permissionLevel"]):
        raise SetupError("Fast target identity or launch route differs from recorded selection")
    selected = {"root": project["root"], "repository": project["repository"]}
    return {"mode": mode, "launch": source, "projects": [selected],
            "routes": [{**selected, "selector": target, "permissionLevel": project["permissionLevel"],
                        "effectiveStatus": project["effectiveStatus"], "route": route}]}


def decorate(measurement: dict, operation: str, primary: dict, target: str | None) -> dict:
    measurement["operation"] = operation
    measurement["requiresGate"] = None if operation in READ_OPERATIONS else "execution-plan"
    measurement["approvalAuthority"] = False
    measurement["primaryRepository"] = primary.get("repository")
    measurement["primaryRoot"] = primary.get("root")
    measurement["primarySelector"] = target
    measurement["contextOnly"] = operation == "read-context"
    return measurement


def blocked(operation: str, primary: dict, target: str | None, reason: str) -> dict:
    result = {"repository": primary.get("repository"), "operationBlocked": True,
              "decisionAllows": None, "configurationStatus": "drift",
              "effectiveStatus": "denied-by-conflict", "hostCapabilityRequired": True,
              "reasons": [reason]}
    if "permission denied" in reason:
        result["decisionAllows"] = False
        result["effectiveStatus"] = "denied-by-decision"
    return decorate(result, operation, primary, target)


def evaluate(launch: Path, primary: dict, operation: str, target: str | None = None,
             context_selector: str | None = None, workspace_root: str | None = None,
             checkpoint: str | None = None, tool: str | None = None, domain: str | None = None) -> dict:
    mapping = operation_registry()
    if operation not in mapping:
        raise SetupError("Fast does not support this operation; use Full Workflow for remote or multiple writable repository work")
    try:
        launch = launch.resolve(strict=True)
        if not isinstance(primary, dict):
            raise SetupError("Fast requires one single-project resolver result")
        selection = single_selection(launch, primary, target)
        repository = primary["repository"]
        if operation == "read-context":
            if context_selector is None or workspace_root is not None or checkpoint is not None:
                raise SetupError("read-context requires an explicit registered selector without a write workspace or checkpoint")
            if selection["mode"] != "home":
                raise SetupError("standalone Fast has no registered Home reference selectors")
            current = check_shared(selection, repository, "read-repository")
            if current["operationBlocked"]:
                return decorate(current, operation, primary, target)
            # Resolve only the explicitly selected reference; never enumerate all
            # sibling checkouts or change the primary target across operations.
            current = recheck_project_policies(primary, current)
            context = resolve_fast(launch, context_selector)
            reference = single_selection(launch, context, context_selector)
            measurement = check_shared(reference, context["repository"], "read-repository", domain, tool)
            measurement = recheck_project_policies(context, measurement)
            if not measurement["operationBlocked"]:
                measurement["contextProjectPolicies"] = measurement["projectPolicies"]
                measurement["projectPolicies"] = current["projectPolicies"]
            measurement["reasons"].append("explicit context is read-only in Fast even if its repository policy allows writes")
            return decorate(measurement, operation, primary, target)
        if context_selector is not None:
            raise SetupError("a context selector cannot become another writable Fast repository; use Full Workflow for that scope")
        if checkpoint is not None and operation != "write-run-checkpoint":
            raise SetupError("checkpoint path belongs only to write-run-checkpoint")
        # Fast always finishes with one reviewed local commit. Check feasibility
        # before any in-scope mutation or test execution, even when Write policy
        # would otherwise permit the isolated operation.
        shared_operation = mapping[operation]
        if operation not in READ_OPERATIONS and shared_operation != "commit-ticket":
            feasible = check_shared(selection, repository, "commit-ticket", workspace_root=workspace_root)
            if feasible["operationBlocked"]:
                feasible["reasons"].append("Fast requires Develop or Full for its mandatory single local commit")
                return decorate(feasible, operation, primary, target)
        measurement = check_shared(selection, repository, shared_operation, domain, tool, checkpoint,
                                   workspace_root=workspace_root)
        measurement = recheck_project_policies(primary, measurement)
        if measurement["operationBlocked"] and shared_operation == "commit-ticket":
            measurement["reasons"].append("Fast requires the ability to complete one reviewed local commit")
        return decorate(measurement, operation, primary, target)
    except (SetupError, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError) as error:
        reason = str(error) if isinstance(error, SetupError) else "invalid or unavailable Fast selection evidence"
        return blocked(operation, primary if isinstance(primary, dict) else {}, target, reason)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("launch_root", type=Path)
    parser.add_argument("resolver_result", type=Path)
    parser.add_argument("--operation", required=True)
    parser.add_argument("--target", action="append", default=[])
    parser.add_argument("--context-selector", action="append", default=[])
    parser.add_argument("--workspace-root")
    parser.add_argument("--checkpoint-path")
    parser.add_argument("--tool")
    parser.add_argument("--network-domain")
    args = parser.parse_args()
    if len(args.target) > 1 or len(args.context_selector) > 1:
        parser.error("Fast accepts one explicit primary target and at most one read-only context per operation")
    try:
        primary = json.loads(args.resolver_result.read_text(encoding="utf-8"))
        result = evaluate(args.launch_root, primary, args.operation, args.target[0] if args.target else None,
                          args.context_selector[0] if args.context_selector else None,
                          args.workspace_root, args.checkpoint_path, args.tool, args.network_domain)
        print(json.dumps(result, indent=2))
    except (SetupError, OSError, ValueError, TypeError, KeyError):
        raise SystemExit("Fast permission guard rejected the unsupported operation or invalid selection evidence") from None


if __name__ == "__main__":
    main()
