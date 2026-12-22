"""Explicit local-only read access to tool runtimes and narrow target checkpoints."""

from __future__ import annotations

import os
from pathlib import Path

from configure_repository import SetupError
from shared_policy import clean_string, is_sensitive, tool_name


def overlap(first: Path, second: Path) -> bool:
    return first == second or first in second.parents or second in first.parents


def canonical_candidate(raw: str) -> Path:
    if not clean_string(raw) or not Path(raw).is_absolute() or os.path.abspath(raw) != raw:
        raise SetupError("tool runtime path must be an exact absolute canonical path")
    return Path(raw)


def runtime_path(raw: str, protected: list[Path]) -> str:
    path = canonical_candidate(raw)
    if is_sensitive(str(path)) or any(overlap(path, boundary) for boundary in protected):
        raise SetupError("tool runtime path overlaps sensitive, Home, registered repository or Git metadata")
    # Check each lexical component rather than following a symlink into a
    # protected or denied directory. An explicit canonical target can be
    # proposed separately.
    if any(component.is_symlink() for component in (*reversed(path.parents), path)):
        raise SetupError("tool runtime path traverses a symlink; use its exact canonical path")
    if path.is_file():
        return "file"
    if path.is_dir():
        return "directory"
    raise SetupError("tool runtime path must be an existing regular file or directory")


def runtime_records(manifest: dict) -> list[dict]:
    records = manifest.get("toolRuntimeReads", [])
    if not isinstance(records, list):
        raise SetupError("invalid local tool runtime records")
    keys = set()
    for record in records:
        if (not isinstance(record, dict) or set(record) != {"tool", "path", "kind"}
                or record["kind"] not in {"file", "directory"}):
            raise SetupError("invalid local tool runtime record")
        key = (tool_name(record["tool"]), str(canonical_candidate(record["path"])))
        if key in keys:
            raise SetupError("duplicate local tool runtime record")
        keys.add(key)
    return records


def plan_tool_runtime(prior: dict, args, runtime: dict, root: Path, rules: dict,
                      protected: list[Path], workspace_roots: list[str], mode: str) -> list[str]:
    previous = runtime_records(prior)
    entries = {(entry["tool"], entry["path"]): entry for entry in previous
               if entry["tool"] in runtime["tools"]}
    additions = getattr(args, "tool_runtime_read", [])
    removals = getattr(args, "remove_tool_runtime_read", [])
    add_keys = [(tool_name(name), str(canonical_candidate(path))) for name, path in additions]
    remove_keys = [(tool_name(name), str(canonical_candidate(path))) for name, path in removals]
    if (len(set(add_keys)) != len(add_keys) or len(set(remove_keys)) != len(remove_keys)
            or set(add_keys) & set(remove_keys)):
        raise SetupError("duplicate or conflicting tool runtime path options")
    previous_keys = {(entry["tool"], entry["path"]) for entry in previous}
    if set(remove_keys) - previous_keys:
        raise SetupError("cannot remove an unconfigured tool runtime path")
    for key in remove_keys:
        entries.pop(key, None)
    blocked = [root, *protected, *(Path(path) for path in rules)]
    for name, path in add_keys:
        if name not in runtime["tools"]:
            raise SetupError("tool runtime read requires an approved Allow tool decision across enrolled Homes")
        entries[(name, path)] = {"tool": name, "path": path, "kind": runtime_path(path, blocked)}
    roots = set(workspace_roots)
    for entry in entries.values():
        if runtime_path(entry["path"], blocked) != entry["kind"]:
            raise SetupError("approved tool runtime path kind changed; preview its explicit replacement")
        if mode == "profile":
            rules[entry["path"]] = "read"
            if entry["kind"] == "directory":
                roots.add(entry["path"])
    current = [entries[key] for key in sorted(entries)]
    runtime["toolRuntimeReads"] = current
    runtime["toolRuntimeChanges"] = {"added": [entry for entry in current if entry not in previous],
                                     "removed": [entry for entry in previous if entry not in current]}
    return sorted(roots)


def checkpoint_records(manifest: dict) -> list[dict]:
    records = manifest.get("targetCheckpointRoutes", [])
    if not isinstance(records, list):
        raise SetupError("invalid local target checkpoint records")
    seen = set()
    for entry in records:
        if (not isinstance(entry, dict) or set(entry) != {"selector", "root", "repository", "pointer_sha256", "path", "grant"}
                or not isinstance(entry["selector"], str) or entry["grant"] != "write"
                or not isinstance(entry["repository"], str) or not isinstance(entry["pointer_sha256"], str)
                or entry["path"] != str(Path(entry["root"]) / ".agents/runs")
                or entry["selector"] in seen):
            raise SetupError("invalid or duplicate local target checkpoint record")
        seen.add(entry["selector"])
    return records


def plan_target_checkpoints(prior: dict, args, runtime: dict, routes: dict, rules: dict, mode: str, lexical_rules: dict) -> None:
    from setup_permissions import CHECKPOINT_DIRECTORY, checkpoint_directory, checkpoint_ignored
    from resolve_project import selector_parts
    previous = checkpoint_records(prior)
    old = {entry["selector"]: entry for entry in previous}
    include = list(getattr(args, "allow_target_checkpoint", []))
    remove = list(getattr(args, "remove_target_checkpoint", []))
    if len(set(include)) != len(include) or len(set(remove)) != len(remove) or set(include) & set(remove):
        raise SetupError("duplicate or conflicting target checkpoint options")
    if set(remove) - set(old):
        raise SetupError("cannot revoke an unconfigured target checkpoint")
    requested = (set(old) | set(include)) - set(remove)
    records, display = [], []
    for selector in sorted(requested):
        selector_parts(selector)
        route = routes.get(selector)
        if not route or route[-1]["decision"]["level"] not in {"Develop", "Full"}:
            if selector in include:
                raise SetupError("target checkpoint requires a verified enrolled Develop or Full route")
            continue
        leaf = route[-1]
        target = Path(leaf["target"]["root"])
        path = target / CHECKPOINT_DIRECTORY
        record = {"selector": selector, "root": str(target), "repository": leaf["target"]["repository"],
                  "pointer_sha256": leaf["decision"]["pointer_sha256"], "path": str(path), "grant": "write"}
        if selector not in include and old[selector] != record:
            continue
        # The owning repository's ordinary writable grant may contain the
        # checkpoint directory. No separate repo or Git metadata may overlap.
        ancestors = {Path(item["target"]["root"]) for item in route}
        if any(overlap(path, Path(declared)) for declared in {*rules, *lexical_rules} if Path(declared) not in ancestors):
            raise SetupError("target checkpoint overlaps another registered path or Git metadata")
        exists = checkpoint_directory(target)
        if not checkpoint_ignored(target):
            raise SetupError("target checkpoint directory must already be Git-ignored through separately approved target setup")
        if mode == "profile":
            rules[str(path)] = "write"
        records.append(record)
        display.append({**record, "directoryPresentBefore": exists,
                        "grant": "write" if mode == "profile" else "unsupported"})
    runtime["targetCheckpoints"] = display
    runtime["targetCheckpointRoutes"] = records
    runtime["targetCheckpointChanges"] = {"added": [record for record in records if record not in previous],
                                          "removed": [record for record in previous if record not in records]}


def validate_runtime_configuration(root: Path, config: dict, manifest: dict, tool: str | None = None) -> None:
    from setup_permissions import (GLOBAL_SENSITIVE, DECISIONS, read_policy, read_target,
                                   current_level, git_metadata_paths, home_identity)
    from resolve_project import navigation_for, lexical_checkout, resolve_from_home, selector_parts
    records = runtime_records(manifest)
    profile = config.get("permissions", {}).get("ai-workflow-home", {})
    filesystem = profile.get("filesystem", {})
    if config.get("sandbox_mode") == "read-only":
        if tool is not None and any(record["tool"] == tool for record in records):
            raise SetupError("named profile unavailable for approved tool runtime read")
        return
    allowed_tools = set(manifest["tools"])
    policy, shared = read_policy(read_target(root, DECISIONS))
    pointers = navigation_for(root)
    global_paths = [Path(path).expanduser() for path in GLOBAL_SENSITIVE]
    declared = [lexical_checkout(root, raw) for raw, _ in pointers.values()]
    denied = [lexical_checkout(root, raw) for alias, (raw, repository) in pointers.items()
              if current_level(policy.get(alias, {}), repository, raw) == "Deny"]
    protected = [root, *global_paths, *declared, *git_metadata_paths(root, global_paths + denied)]
    governed = {root, *declared}
    workspace = profile.get("workspace_roots", {})
    for alias, (raw, repository) in pointers.items():
        entry = manifest["routes"].get(alias)
        if current_level(policy.get(alias, {}), repository, raw) == "Deny" or not entry:
            continue
        lexical = str(lexical_checkout(root, raw))
        if lexical != entry["ancestry"][-1]["target"]["root"] and (
                filesystem.get(lexical) in ("read", "write") or workspace.get(lexical) is True):
            raise SetupError("local profile contains obsolete positive lexical checkout alias; preview canonical repair")
    for route in manifest["routes"].values():
        for hop in route["ancestry"]:
            alias_path = hop.get("lexicalRoot")
            if alias_path and (filesystem.get(alias_path) in ("read", "write") or workspace.get(alias_path) is True):
                raise SetupError("local profile contains obsolete positive lexical checkout alias; preview canonical repair")
            target = Path(hop["target"]["root"])
            metadata = [Path(path) for path in hop["gitMetadataPaths"]]
            protected.extend([target, *metadata])
            governed.update([target, *metadata])
    if tool is not None and any(record["tool"] == tool for record in records):
        # The runtime rules are shared across enrolled routes. Check only their
        # explicit managing Home prefixes when the requested tool uses a grant.
        source = home_identity(root)["trackerRepository"]
        owner_roots = set()
        for selector in manifest["includedRoutes"]:
            parts = selector_parts(selector)
            for length in range(1, len(parts)):
                owner_route = resolve_from_home(root, source, pointers, "/".join(parts[:length]))
                owner = Path(owner_route["root"])
                if owner in owner_roots:
                    continue
                owner_roots.add(owner)
                _, owner_shared = read_policy(read_target(owner, DECISIONS))
                if owner_shared["tools"].get(tool) != "Allow":
                    raise SetupError("requested tool runtime is outside a live enrolled Home shared boundary")
                protected.extend(lexical_checkout(owner, raw) for raw, _ in navigation_for(owner).values())
    runtime_paths = {entry["path"] for entry in records}
    for path, access in filesystem.items():
        if (access in ("read", "write") and Path(path).is_absolute() and path not in runtime_paths
                and not any(checkout == Path(path) or checkout in Path(path).parents for checkout in governed)):
            raise SetupError("generated profile contains an unaccounted external read or write grant")
    for record in records:
        path = record["path"]
        lexical = canonical_candidate(path)
        if is_sensitive(path) or any(overlap(lexical, boundary) for boundary in protected):
            raise SetupError("recorded tool runtime path conflicts with protected repository or credential paths")
        if (record["tool"] not in allowed_tools or shared["tools"].get(record["tool"]) != "Allow"
                or filesystem.get(path) != "read"
                or record["kind"] == "directory" and profile.get("workspace_roots", {}).get(path) is not True):
            raise SetupError("local approved tool runtime configuration drifted")
        # Verify the requested tool's real canonical path only. No other
        # runtime contents are read, and a stale path cannot grant authority.
        if tool == record["tool"] and runtime_path(path, protected) != record["kind"]:
            raise SetupError("selected tool runtime path kind drifted")


def validate_target_checkpoint(config: dict, manifest: dict, selector: str,
                               registered: Path, workspace: Path) -> None:
    from setup_permissions import CHECKPOINT_DIRECTORY
    if workspace != registered:
        raise SetupError("linked workspace checkpoint needs its own exact runtime grant; registered checkpoint is separate")
    entries = [entry for entry in checkpoint_records(manifest) if entry["selector"] == selector]
    ancestry = manifest["routes"].get(selector, {}).get("ancestry", [])
    if (not ancestry or ancestry[-1]["decision"]["level"] not in {"Develop", "Full"}
            or len(entries) != 1 or entries[0]["repository"] != ancestry[-1]["target"]["repository"]
            or entries[0]["pointer_sha256"] != ancestry[-1]["decision"]["pointer_sha256"] or entries[0]["root"] != str(registered)
            or entries[0]["path"] != str(registered / CHECKPOINT_DIRECTORY)
            or config.get("default_permissions") != "ai-workflow-home"
            or config.get("permissions", {}).get("ai-workflow-home", {}).get("filesystem", {}).get(
                str(registered / CHECKPOINT_DIRECTORY)) != "write"):
        raise SetupError("target checkpoint requires an explicitly approved local --allow-target-checkpoint grant")
