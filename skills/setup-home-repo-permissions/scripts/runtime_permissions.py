"""Local runtime configuration evidence and approved nested route derivation."""

from __future__ import annotations

import json
from pathlib import Path
import shlex
import sys

from configure_repository import SetupError
from permissions_receipt import receipt_hash
from resolve_project import lexical_checkout, navigation_for, resolve_from_home, selector_parts

RUNTIME = Path(".agents/setup/home-permissions-runtime.json")
HOOKS = Path(".codex/hooks.json")


def encode(value: dict) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")


def load_manifest(content: bytes | None) -> dict:
    if content is None:
        return {}
    try:
        value = json.loads(content)
        if (not isinstance(value, dict) or value.get("schemaVersion") != 1
                or value.get("approvalAuthority") is not False
                or not isinstance(value.get("routes"), dict)
                or not isinstance(value.get("includedRoutes"), list)
                or any(not isinstance(item, str) for item in value["includedRoutes"])
                or set(value["includedRoutes"]) - set(value["routes"])):
            raise ValueError()
        for selector in value["routes"]:
            if not isinstance(selector, str):
                raise ValueError()
            selector_parts(selector)
        checksum = value.pop("checksum")
        if checksum != receipt_hash(encode(value)):
            raise ValueError()
        return value
    except (ValueError, TypeError, KeyError, UnicodeError):
        raise SetupError("invalid local Home runtime manifest; inspect or remove it before a fresh approved preview") from None


def hook_command(root: Path) -> str:
    script = Path(__file__).with_name("check_permissions.py").resolve()
    return " ".join(shlex.quote(part) for part in
                    (sys.executable, "-B", str(script), str(root), "--session-start"))


def render_hooks(original: bytes | None, root: Path, config_values: dict) -> bytes:
    if "hooks" in config_values:
        raise SetupError("existing inline Codex hooks require explicit reconciliation before installing Home SessionStart")
    try:
        value = json.loads(original) if original else {"hooks": {}}
        hooks = value["hooks"]
        entries = hooks.setdefault("SessionStart", [])
        if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
            raise ValueError()
    except (ValueError, TypeError, KeyError, UnicodeError, AttributeError):
        raise SetupError("invalid existing Codex hooks JSON") from None
    command = hook_command(root)
    entry = {"hooks": [{"type": "command", "command": command}]}
    if entry in entries:
        return original
    entries.append(entry)
    return encode(value)


def denied_descendants(owner: Path, pointers: dict, records: dict, target: Path) -> list[str]:
    from setup_permissions import current_level
    descendants = []
    for alias, (raw, repository) in pointers.items():
        if current_level(records.get(alias, {}), repository, raw) != "Deny":
            continue
        path = lexical_checkout(owner, raw)
        if target in path.parents:
            descendants.append(str(path))
    return sorted(descendants)


def route_snapshot(route: list[dict]) -> list[dict]:
    from setup_permissions import DECISIONS, read_policy, read_target, current_level, git_metadata_paths
    from setup_permissions import GLOBAL_SENSITIVE
    evidence = []
    protected = [Path(path).expanduser() for path in GLOBAL_SENSITIVE]
    for hop in route:
        owner = Path(hop["home"]["root"])
        pointers = navigation_for(owner)
        records, shared = read_policy(read_target(owner, DECISIONS))
        alias = hop["alias"]
        if alias not in pointers:
            raise SetupError("selected route navigation changed")
        path, repository = pointers[alias]
        level = current_level(records.get(alias, {}), repository, path)
        if level != hop["permissionLevel"]:
            raise SetupError("selected route decision changed")
        for name, (raw, expected) in pointers.items():
            if current_level(records.get(name, {}), expected, raw) == "Deny":
                protected.append(lexical_checkout(owner, raw))
        protected.extend(git_metadata_paths(owner, protected))
        target = Path(hop["target"]["root"])
        metadata = sorted(str(item) for item in git_metadata_paths(target, protected))
        item = {"home": hop["home"], "alias": alias,
                         "target": {"root": str(target), "repository": hop["target"]["repository"]},
                         "decision": records[alias], "shared": shared,
                         "deniedDescendants": denied_descendants(owner, pointers, records, target),
                         "gitMetadataPaths": metadata}
        lexical = str(lexical_checkout(owner, path))
        if lexical != str(target):
            item["lexicalRoot"] = lexical
        evidence.append(item)
    return evidence


def derive(root: Path, identity: dict, pointers: dict, descriptions: list[dict],
           records: list[dict], shared: dict, prior: dict, args, rules: dict,
           workspace_roots: list[str], exception_rules: dict) -> tuple[dict, dict, list[str], list[str]]:
    scripts = str(Path(__file__).resolve().parent)
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    from setup_permissions import DECISIONS, filesystem_level, read_target, read_policy
    include = list(getattr(args, "include_route", []) or [])
    remove = list(getattr(args, "remove_route", []) or [])
    if set(include) & set(remove) or len(set(include)) != len(include) or len(set(remove)) != len(remove):
        raise SetupError("duplicate or conflicting nested route options")
    previous = set(prior.get("includedRoutes", []))
    if set(remove) - previous:
        raise SetupError("cannot remove an unconfigured nested route")
    selected = (previous | set(include)) - set(remove)
    routes = {}
    direct = {entry["alias"]: entry for entry in descriptions}
    persisted, persisted_shared = read_policy(read_target(root, DECISIONS))
    record_by_alias = {record["alias"]: record for record in records}
    root_home = {"root": str(root), "repository": identity["trackerRepository"]}
    for alias, entry in direct.items():
        record = record_by_alias[alias]
        if record["level"] == "Deny":
            continue
        routes[alias] = [{"home": root_home, "alias": alias,
                          "target": {"root": entry["verifiedRoot"], "repository": entry["repository"]},
                          "decision": record, "shared": shared,
                          "deniedDescendants": denied_descendants(root, pointers, record_by_alias,
                                                                  Path(entry["verifiedRoot"])),
                          "gitMetadataPaths": entry["gitMetadataPaths"]}]
        lexical = str(lexical_checkout(root, pointers[alias][0]))
        if lexical != entry["verifiedRoot"]:
            routes[alias][0]["lexicalRoot"] = lexical
    selected_edges = {}
    domains = set(shared["networkDomains"])
    tools = {name for name, decision in shared["tools"].items() if decision == "Allow"}
    for selector in sorted(selected):
        parts = selector_parts(selector)
        if len(parts) < 2:
            raise SetupError("include-route requires an explicit nested selector")
        first = parts[0]
        if first not in record_by_alias or record_by_alias[first] != persisted.get(first) or shared != persisted_shared:
            raise SetupError("apply changed root permissions separately before deriving nested grants")
        resolved = resolve_from_home(root, root_home["repository"], pointers, selector)
        hops = resolved["route"]
        evidence = route_snapshot(hops)
        routes[selector] = evidence
        for hop in hops:
            owner = hop["home"]["root"]
            selected_edges.setdefault(owner, set()).add(hop["alias"])
        for item in evidence:
            owner = item["home"]["root"]
            if owner == str(root):
                continue
            domains.intersection_update(item["shared"]["networkDomains"])
            tools.intersection_update(name for name, decision in item["shared"]["tools"].items()
                                      if decision == "Allow")
    if selected:
        for path in exception_rules:
            del rules[path]
    # Make every intermediate owner's unselected child inaccessible. This uses
    # only declarations from Homes already traversed through approved edges.
    for owner, aliases in selected_edges.items():
        if owner == str(root):
            continue
        for alias, (raw, _) in navigation_for(Path(owner)).items():
            if alias in aliases:
                continue
            declared = str(lexical_checkout(Path(owner), raw))
            if declared in rules and rules[declared] != "deny":
                raise SetupError("unselected nested sibling overlaps an independently configured grant")
            rules[declared] = "deny"
    direct_roots = {Path(item["verifiedRoot"]): alias for alias, item in direct.items()
                    if item["level"] != "Deny"}
    for selector in sorted(selected):
        first = selector_parts(selector)[0]
        for item in routes[selector][1:]:
            target = item["target"]["root"]
            level = item["decision"]["level"]
            if any(access == "deny" and (Path(path) == Path(target) or
                        Path(path) in Path(target).parents) for path, access in rules.items()):
                raise SetupError("derived grant overlaps a denied or unselected route")
            if any(alias != first and (Path(target) == path or Path(target) in path.parents
                                       or path in Path(target).parents)
                   for path, alias in direct_roots.items()):
                raise SetupError("derived target overlaps an unrelated root repository grant")
            access = filesystem_level(level)
            if target in rules and rules[target] != access:
                raise SetupError("conflicting nested repository grants")
            rules[target] = access
            workspace_roots.append(target)
            git_access = "write" if level in {"Develop", "Full"} else "read"
            for path in item["gitMetadataPaths"]:
                if any(Path(path) == checkout or Path(path) in checkout.parents for checkout in direct_roots):
                    raise SetupError("derived Git metadata would cover a registered repository")
                if path in rules and rules[path] != git_access:
                    raise SetupError("conflicting nested Git metadata grant")
                rules[path] = git_access
    return routes, {"includedRoutes": sorted(selected),
                    "routeChanges": {"added": sorted(selected - previous), "removed": sorted(previous - selected)},
                    "hookTrustRequired": True, "tools": sorted(tools)}, sorted(set(workspace_roots)), sorted(domains)


def relevant_rules(filesystem: dict, targets: list[str]) -> dict:
    return {path: access for path, access in filesystem.items()
            if path.startswith(":") or path == "glob_scan_max_depth" or path.startswith("~")
            or any(Path(path) == Path(target) or Path(path) in Path(target).parents
                   or Path(target) in Path(path).parents for target in targets)}


def profile_evidence(config: dict, route: list[dict]) -> dict:
    if config.get("sandbox_mode") == "read-only":
        return {"mode": "read-only", "selector": config.get("default_permissions"),
                "legacyWorkspaceOverride": "sandbox_workspace_write" in config}
    profile = config.get("permissions", {}).get("ai-workflow-home", {})
    filesystem = profile.get("filesystem", {})
    targets = [route[-1]["target"]["root"], *route[-1]["gitMetadataPaths"]]
    ancestors = {item["home"]["root"] for item in route}
    ancestor_metadata = {path for item in route[:-1] for path in item["gitMetadataPaths"]}
    applicable = relevant_rules(filesystem, targets + list(ancestor_metadata))
    for path, access in filesystem.items():
        if any(Path(path) == Path(owner) or Path(path) in Path(owner).parents
               for owner in ancestors):
            applicable[path] = access
    aliases = {item["lexicalRoot"]: {"rule": filesystem.get(item["lexicalRoot"]),
                                      "workspace": profile.get("workspace_roots", {}).get(item["lexicalRoot"])}
               for item in route if item.get("lexicalRoot")}
    evidence = {"mode": "profile", "selector": config.get("default_permissions"),
            "legacyOverride": "sandbox_mode" in config or "sandbox_workspace_write" in config,
            "filesystem": applicable,
            "profileKeys": sorted(profile),
            "workspaceRoots": {path: value for path, value in profile.get("workspace_roots", {}).items()
                               if path in ancestors or any(Path(path) == Path(target) or
                                   Path(path) in Path(target).parents for target in targets)},
            "network": profile.get("network"), "proxy": config.get("features", {}).get("network_proxy")}
    if aliases:
        evidence["lexicalAliases"] = aliases
    return evidence


def home_profile_evidence(config: dict, root: str, routes: dict) -> dict:
    path = Path(root)
    separately_governed = {Path(hop["target"]["root"]) for route in routes.values() for hop in route}
    separately_governed.update(Path(metadata) for route in routes.values() for hop in route
                               for metadata in hop["gitMetadataPaths"])
    if config.get("sandbox_mode") == "read-only":
        return {"mode": "read-only", "selector": config.get("default_permissions"),
                "legacyWorkspaceOverride": "sandbox_workspace_write" in config}
    profile = config.get("permissions", {}).get("ai-workflow-home", {})
    return {"mode": "profile", "selector": config.get("default_permissions"),
            "legacyOverride": "sandbox_mode" in config or "sandbox_workspace_write" in config,
            "profileKeys": sorted(profile),
            "filesystem": {key: value for key, value in profile.get("filesystem", {}).items()
                           if key.startswith((":", "~")) or key == "glob_scan_max_depth"
                           or Path(key) == path or Path(key) in path.parents
                           or (path in Path(key).parents
                               and not any(child == Path(key) or child in Path(key).parents
                                           for child in separately_governed))},
            "workspaceRoot": profile.get("workspace_roots", {}).get(root),
            "network": profile.get("network"),
            "proxy": config.get("features", {}).get("network_proxy")}


def manifest_bytes(identity: dict, routes: dict, preview: dict, config: bytes,
                   config_values: dict, hooks: bytes, shared: dict) -> bytes:
    result = {"schemaVersion": 1, "approvalAuthority": False, "repository": identity,
              "includedRoutes": preview["includedRoutes"], "shared": shared,
              "tools": preview["tools"], "hookHash": receipt_hash(hooks),
              "configHash": receipt_hash(config),
              "checkpoint": {"path": preview["checkpointPath"], "grant": preview["checkpointGrant"]},
              "toolRuntimeReads": preview["toolRuntimeReads"],
              "targetCheckpointRoutes": preview["targetCheckpointRoutes"],
              "homeConfiguration": home_profile_evidence(config_values, identity["root"], routes),
              "routes": {selector: {"ancestry": route, "configuration": profile_evidence(config_values, route)}
                         for selector, route in sorted(routes.items())}}
    result["checksum"] = receipt_hash(encode(result))
    return encode(result)
