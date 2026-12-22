#!/usr/bin/env python3
"""Inspect selected Home route configuration and report current-session limitations."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True

from setup_permissions import (ACTION_GATES, CAPABILITIES, CONFIG, DECISIONS,
                               SetupError, home_identity, read_policy, read_target, git,
                               validate_config, filesystem_level, GLOBAL_SENSITIVE)
from runtime_permissions import HOOKS, RUNTIME, load_manifest, profile_evidence, route_snapshot
from runtime_grants import validate_runtime_configuration
from resolve_project import navigation_for, resolve_from_home
from permissions_receipt import receipt_hash
from shared_policy import domain_allowed, tool_name, PROTECTED_PATTERNS, GLOB_SCAN_MAX_DEPTH


def environment_evidence() -> dict:
    # Only recognize known markers; never disclose arbitrary environment values.
    profile = os.environ.get("CODEX_PERMISSION_PROFILE")
    sandbox = os.environ.get("CODEX_SANDBOX")
    return {"profileMarker": profile if profile in {":workspace", ":read-only", ":danger-full-access",
                                                      "ai-workflow-home"} else None,
            "sandboxMarker": sandbox if sandbox in {"seatbelt", "landlock", "windows"} else None,
            "networkDisabledMarker": os.environ.get("CODEX_SANDBOX_NETWORK_DISABLED") == "1",
            "authority": "informational-only",
            "hookTrust": "unverified"}


def load_local(root: Path) -> tuple[dict, dict, bool]:
    identity = home_identity(root)
    manifest = load_manifest(read_target(root, RUNTIME))
    if not manifest or manifest.get("repository") != identity:
        raise SetupError("missing or mismatched local runtime manifest; preview permission setup")
    content = read_target(root, CONFIG)
    if content is None:
        raise SetupError("missing generated Codex config; preview permission setup")
    configuration = validate_config(content)
    for path in (RUNTIME, CONFIG, HOOKS):
        tracked = git(root, "ls-files", "--", path.as_posix())
        if tracked.returncode or tracked.stdout or git(root, "check-ignore", "--quiet", path.as_posix()).returncode != 0:
            raise SetupError("local permission configuration is no longer safely ignored")
    raw_hooks = read_target(root, HOOKS)
    hooks_match = raw_hooks is not None and receipt_hash(raw_hooks) == manifest.get("hookHash")
    return manifest, configuration, hooks_match


def result(selector: str, action: str) -> dict:
    return {"selector": selector, "action": action, "decisionAllows": False,
            "configurationStatus": "missing", "effectiveStatus": "unverified",
            "operationBlocked": True, "requiresGate": None, "reasons": [],
            "sessionEvidence": environment_evidence()}


def validate_policy_profile(config: dict, actual: dict, ancestry: list[dict]) -> None:
    if actual["mode"] != "profile":
        if actual["selector"] is not None or actual["legacyWorkspaceOverride"]:
            raise SetupError("legacy permission configuration contains conflicting selectors")
        return
    rules = actual["filesystem"]
    if (actual["selector"] != "ai-workflow-home" or actual["legacyOverride"]
            or set(actual["profileKeys"]) != {"filesystem", "workspace_roots", "network"}
            or rules.get(":minimal") != "read"
            or rules.get("glob_scan_max_depth") != GLOB_SCAN_MAX_DEPTH
            or rules.get(":workspace_roots") != {pattern: "deny" for pattern in PROTECTED_PATTERNS}
            or any(rules.get(path) != "deny" for path in GLOBAL_SENSITIVE)
            or rules.get(ancestry[0]["home"]["root"]) != "read"):
        raise SetupError("shared profile configuration conflicts with permission policy")
    workspace = config["permissions"]["ai-workflow-home"].get("workspace_roots", {})
    full_rules = config["permissions"]["ai-workflow-home"]["filesystem"]
    if workspace.get(ancestry[0]["home"]["root"]) is not True:
        raise SetupError("launch Home is missing its protected workspace root")
    for item in ancestry:
        level = item["decision"]["level"]
        git_access = "write" if level in {"Develop", "Full"} else "read"
        if (rules.get(item["target"]["root"]) != filesystem_level(level)
                or workspace.get(item["target"]["root"]) is not True
                or any(rules.get(path) != git_access for path in item["gitMetadataPaths"])
                or any(full_rules.get(path) != "deny" for path in item["deniedDescendants"])):
            raise SetupError("generated scope does not match live approved path and Git policy")
    network = actual["network"]
    domains = network.get("domains", {})
    if (network.get("enabled") is not bool(domains)
            or any(value != "allow" for value in domains.values())
            or (domains and actual["proxy"] is not True)
            or any(set(domains) - set(item["shared"]["networkDomains"]) for item in ancestry)):
        raise SetupError("generated network boundary conflicts with live approved policy")


def check(root: Path, selector: str, action: str, domain: str | None = None,
          tool: str | None = None, connector: bool = False, *, require_setup: bool = True) -> dict:
    outcome = result(selector, action)
    try:
        source = home_identity(root)["trackerRepository"]
        selected = resolve_from_home(root, source, navigation_for(root), selector, require_setup=require_setup)
        outcome.update({"route": selected["route"], "level": selected["permissionLevel"]})
        outcome["decisionAllows"] = action in CAPABILITIES[selected["permissionLevel"]]
        if not outcome["decisionAllows"]:
            outcome["configurationStatus"] = "not-checked"
            try:
                recorded = load_manifest(read_target(root, RUNTIME)).get("routes", {}).get(selector)
                if recorded and recorded["ancestry"][-1]["decision"]["level"] != selected["permissionLevel"]:
                    outcome["configurationStatus"] = "drift"
            except (SetupError, OSError, KeyError, TypeError, ValueError, IndexError):
                outcome["configurationStatus"] = "drift"
            outcome["effectiveStatus"] = "denied-by-decision"
            outcome["reasons"].append("selected repository level does not allow this operation")
            return outcome
        outcome["requiresGate"] = ACTION_GATES[action]
    except (SetupError, OSError, ValueError) as error:
        outcome["configurationStatus"] = "drift"
        outcome["effectiveStatus"] = "denied-by-decision" if "permission denied" in str(error) else "denied-by-conflict"
        outcome["reasons"].append(str(error))
        return outcome
    try:
        manifest, config, hooks_match = load_local(root)
        entry = manifest["routes"].get(selector)
        if entry is None:
            raise SetupError("selected route has no approved local grant; preview --include-route before new Session")
        ancestry = route_snapshot(selected["route"])
        if ancestry != entry.get("ancestry"):
            raise SetupError("selected route approval, repository identity, Git metadata or shared decisions drifted")
        actual = profile_evidence(config, ancestry)
        validate_runtime_configuration(root, config, manifest, tool)
        validate_policy_profile(config, actual, ancestry)
        if actual != entry.get("configuration"):
            raise SetupError("selected route's generated Codex profile rules drifted")
        if not hooks_match:
            # Hook configuration is shared; preflight still works directly.
            outcome["reasons"].append("SessionStart hook configuration drifted; restore and review its trust")
            raise SetupError("shared Home SessionStart configuration drifted")
        if domain is not None:
            if (not all(domain_allowed(item["shared"]["networkDomains"], domain) for item in ancestry)
                    or actual.get("mode") == "profile" and not domain_allowed(
                        list((actual.get("network") or {}).get("domains", {})), domain)):
                raise SetupError("requested network domain is outside the approved shared boundary")
        if tool is not None and (tool_name(tool) not in manifest["tools"]
                                 or any(item["shared"]["tools"].get(tool) != "Allow" for item in ancestry)):
            raise SetupError("requested tool is outside the approved shared boundary")
        if actual["mode"] == "read-only":
            outcome["configurationStatus"] = "unsupported"
            outcome["operationBlocked"] = (action not in ({"read", "pr"} if connector else {"read"})
                                           or domain is not None and not connector)
            outcome["reasons"].append("legacy read-only cannot enforce repository Deny, shared protection or write grants")
        else:
            outcome["configurationStatus"] = "matched"
            outcome["operationBlocked"] = False
        if outcome["operationBlocked"]:
            outcome["effectiveStatus"] = "denied-by-conflict"
        evidence = outcome["sessionEvidence"]
        if evidence["profileMarker"] not in {None, "ai-workflow-home"}:
            outcome["reasons"].append("current profile marker differs from generated profile; verify current Session availability")
        if evidence["networkDisabledMarker"] and domain and not connector:
            outcome["reasons"].append("current Session reports network disabled; verify before network operation")
        if connector:
            outcome["reasons"].append("connector host access is independently authorized; command proxy does not govern it")
        outcome["reasons"].append("configuration and process markers do not prove current-session enforcement; existing Gates apply")
    except (SetupError, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        outcome["configurationStatus"] = ("missing" if isinstance(error, SetupError) and
                                          str(error).startswith("missing ") else "drift")
        outcome["effectiveStatus"] = "denied-by-conflict"
        outcome["reasons"].append(str(error) if isinstance(error, SetupError) else
                                  "local runtime configuration or route evidence is invalid")
    return outcome


def home_network_allowed(root: Path) -> bool:
    """Permission decisions are necessary for Home release discovery, never a grant."""
    if (os.environ.get("CODEX_SANDBOX_NETWORK_DISABLED") == "1"
            or os.environ.get("CODEX_PERMISSION_PROFILE") not in {None, "ai-workflow-home"}):
        return False
    try:
        manifest, config, hooks_match = load_local(root)
        _, shared = read_policy(read_target(root, DECISIONS))
        network = config.get("permissions", {}).get("ai-workflow-home", {}).get("network", {})
        domains = network.get("domains", {})
        return (hooks_match and shared == manifest.get("shared")
                and receipt_hash(read_target(root, CONFIG)) == manifest.get("configHash")
                and config.get("default_permissions") == "ai-workflow-home"
                and "sandbox_mode" not in config and "sandbox_workspace_write" not in config
                and config.get("features", {}).get("network_proxy") is True
                and network.get("enabled") is True
                and all(value == "allow" for value in domains.values())
                and domain_allowed(shared["networkDomains"], "api.github.com")
                and domain_allowed(list(domains), "api.github.com"))
    except (SetupError, OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def release_notice(root: Path) -> str | None:
    try:
        scripts = Path(__file__).resolve().parents[2] / "ai-workflow/scripts"
        sys.path.insert(0, str(scripts))
        from release_discovery import check_release, default_codex_home
        result = check_release(default_codex_home(), network_allowed=home_network_allowed(root))
        return result["message"]
    except (ImportError, OSError, ValueError, KeyError, TypeError, RuntimeError):
        return None


def session_start(root: Path) -> dict:
    # SessionStart runs under Codex's hook engine. Never use its payload as an
    # authority or follow transcript paths/cwd. This inspects only launch Home files.
    sys.stdin.read()
    status = []
    try:
        manifest, config, hooks_match = load_local(root)
        _, shared = read_policy(read_target(root, DECISIONS))
        if shared != manifest.get("shared"):
            status.append("Shared permission decisions changed; selected-route preflight must check drift.")
        if not hooks_match:
            status.append("Home SessionStart registration drifted.")
        if receipt_hash(read_target(root, CONFIG)) != manifest.get("configHash"):
            status.append("Local Codex config bytes changed; check the affected selected route.")
        for selector, entry in manifest["routes"].items():
            if profile_evidence(config, entry["ancestry"]) != entry["configuration"]:
                status.append(f"Generated local configuration changed for {selector}.")
        if not status:
            status.append("Generated local Home configuration matches recorded rule evidence.")
    except (SetupError, OSError, ValueError, KeyError, TypeError, AttributeError):
        status.append("Local Home runtime evidence unavailable; inspect selected route before operating.")
    status.append("Actual Session permission enforcement and hook trust remain unverified. "
                  "Run the selected-route permission check before work; retain existing approval Gates.")
    notice = release_notice(root)
    if notice:
        status.append(notice)
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": " ".join(status)},
            "systemMessage": "Home permissions: " + " ".join(status)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--target")
    parser.add_argument("--action", choices=sorted(ACTION_GATES))
    parser.add_argument("--network-domain")
    parser.add_argument("--tool")
    parser.add_argument("--session-start", action="store_true")
    args = parser.parse_args()
    if args.session_start and any((args.target, args.action, args.network_domain, args.tool)):
        parser.error("SessionStart is launch-only; do not specify a target or operation")
    if not args.session_start and not (args.target and args.action):
        parser.error("--target and --action are required for selected-route checks")
    root = args.root.resolve(strict=True)
    response = session_start(root) if args.session_start else check(
        root, args.target, args.action, args.network_domain, args.tool)
    print(json.dumps(response, indent=2))


if __name__ == "__main__":
    main()
