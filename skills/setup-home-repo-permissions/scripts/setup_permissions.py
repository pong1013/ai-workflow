#!/usr/bin/env python3
"""Preview approved Home permission decisions and inspect policy capabilities."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "setup-matt-pocock-skills" / "scripts"))
from configure_repository import (SetupError, ensure_safe_target, github_repository,
                                  git_remote_url, navigation, SECRET_PATTERNS)
from setup_permissions_handoff import HOME_TRACKER_PATH, read_home_tracker, require_identity_environment
from permissions_receipt import (RECEIPT_PATH, DURABLE_PATHS, plan_token, receipt_hash, receipt_bytes)
from runtime_permissions import RUNTIME, HOOKS, derive, load_manifest, render_hooks, manifest_bytes, hook_command
from runtime_grants import plan_tool_runtime, plan_target_checkpoints
from shared_policy import (PROTECTED_PATTERNS, GLOB_SCAN_MAX_DEPTH, empty_shared, read_shared,
                           compose_shared, domain_allowed, tool_name, relative_path, is_sensitive,
                           exception_record, shared_result)

DECISIONS = Path(".agents/permissions.toml")
CONFIG = Path(".codex/config.toml")
IGNORE = Path(".gitignore")
AGENTS = Path("AGENTS.md")
MATT_RECEIPT_PATH = Path(".agents/setup/receipt.json")
CHECKPOINT_DIRECTORY = Path(".agents/runs")
IGNORE_CONTEXT = (Path(".codex/.gitignore"), Path(".agents/.gitignore"),
                  Path(".agents/setup/.gitignore"))
CAPABILITIES = {
    "Deny": (),
    "Read": ("read",),
    "Write": ("read", "write", "test"),
    "Develop": ("read", "write", "test", "branch", "worktree", "commit"),
    "Full": ("read", "write", "test", "branch", "worktree", "commit", "push", "pr"),
}
LEVELS = set(CAPABILITIES)
ACTION_GATES = {
    "read": None,
    "write": "Approved execution scope",
    "test": "Approved execution scope",
    "branch": "Workspace Gate / Execution Plan Gate",
    "worktree": "Workspace Gate / Execution Plan Gate",
    "commit": "Verification and Review / Commit authority",
    "push": "Delivery Gate",
    "pr": "Delivery Gate",
}
MANAGED_START = "# BEGIN ai-workflow Home permissions\n"
MANAGED_END = "# END ai-workflow Home permissions\n"
PROFILE_START = "# BEGIN ai-workflow Home filesystem\n"
PROFILE_END = "# END ai-workflow Home filesystem\n"
PROXY_START = "# BEGIN ai-workflow Home network proxy\n"
PROXY_END = "# END ai-workflow Home network proxy\n"
GLOBAL_SENSITIVE = ("~/.aws", "~/.azure", "~/.ssh", "~/.config/gcloud", "~/.gcloud",
                    "~/.netrc", "~/.npmrc", "~/.pypirc", "~/.codex/auth.json")
LIMITATIONS = [
    "Deny blocks this setup from accessing target contents; configured deny paths are lexical "
    "and their identity or symlink targets remain uninspected.",
    "A new trusted Codex session must load the generated config. This setup cannot modify or "
    "verify current-session permissions.",
    "Host requirements, overrides and separately authorized actions may change effective access. "
    "Legacy sandbox_mode or --sandbox overrides permission profiles unless managed policy selects them.",
    "Permission profiles govern local sandboxed commands, not separate connectors, browser, "
    "MCP servers or other tools.",
    "Write protects known Git metadata paths from writes. Develop and Full request local Git "
    "metadata writes, but Git operation semantics and all applicable Gates still require enforcement "
    "by the controller and runtime.",
    "Full permits gated remote delivery in the decision model, but repository permission by itself "
    "never enables network access or substitutes for a delivery approval.",
    "Common sensitive paths remain protected at every permission level. Deny globs on Linux, WSL "
    "and native Windows can be process-start snapshots with bounded depth; newly created or deeper "
    "paths may not be covered. Verify the runtime and start a fresh command when necessary.",
    "Exact sensitive exceptions request access within the repository's level; a glob deny can take priority. A host may still "
    "enforce a matching deny or stricter policy; effective exceptions remain unverified and may require a separately approved operation.",
    "The network allowlist only filters sandboxed commands when the supported network proxy is "
    "actually active. If the host ignores or disables the proxy, an enabled network could allow "
    "direct egress. Verify proxy activation before network operations. Local/private services may "
    "remain blocked, and connectors and other host tools require separate controls.",
    "A shared network allowlist does not enforce per-repository Git delivery restrictions. "
    "Raw shell or connector operations could use an allowed host even with Develop access. "
    "The repository decision and Delivery Gate remain mandatory, and host enforcement of "
    "command-specific restrictions cannot be inferred from this configuration.",
    "Shared tool decisions are policy checks, not command sandbox or connector permission grants.",
    "Explicit machine-local tool runtime paths request read access for sandboxed commands, "
    "not exclusive tool execution. Canonical executable and runtime access remain host-dependent.",
    "Target checkpoint grants are exact ignored registered-checkout paths; no child directory or ignore rule is created by permission setup.",
    "Write access covers registered repository paths and approved Git metadata only. Tests or "
    "worktree creation needing additional filesystem roots require separate authorization.",
]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def checkpoint_directory(root: Path) -> bool:
    """Check only the ignored runtime directory itself and Git tracking state."""
    directory = root / CHECKPOINT_DIRECTORY
    for path in (directory.parent, directory):
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise SetupError("Home checkpoint directory traverses a symlink or non-directory")
    tracked = git(root, "ls-files", "--", CHECKPOINT_DIRECTORY.as_posix() + "/")
    if tracked.returncode or tracked.stdout:
        raise SetupError("Home checkpoint directory must contain no tracked files")
    return directory.exists()


def checkpoint_ignored(root: Path) -> bool:
    return git(root, "check-ignore", "--quiet", CHECKPOINT_DIRECTORY.as_posix() + "/").returncode == 0


def verify_identity(root: Path, expected: str | None = None, remote_name: str = "origin") -> str:
    require_identity_environment()
    result = git(root, "rev-parse", "--show-toplevel")
    if result.returncode or Path(result.stdout.strip()).resolve() != root:
        raise SetupError("expected an exact Git worktree root")
    actual = github_repository(git_remote_url(root, remote_name))
    if expected is not None and actual.casefold() != expected.casefold():
        raise SetupError(f"repository identity does not match Home pointer {expected}")
    return actual


def home_identity(root: Path) -> dict:
    expected, remote = read_home_tracker(root, allow_unconfigured=True)
    actual = verify_identity(root, expected, remote)
    return {"root": str(root), "tracker": "github", "trackerRepository": actual, "remoteName": remote}


def target_identity(root: Path, expected: str) -> str:
    configured, remote = read_home_tracker(root, allow_unconfigured=True, allow_other_tracker=True)
    if configured is not None and configured.casefold() != expected.casefold():
        raise SetupError("configured target tracker does not match its Home pointer")
    verify_identity(root, expected, remote)
    return remote


def read_target(root: Path, path: Path) -> bytes | None:
    target = root / path
    ensure_safe_target(root, target)
    return target.read_bytes() if target.exists() else None


def read_policy(data: bytes | None) -> tuple[dict, dict]:
    if data is None:
        return {}, empty_shared()
    values = validate_config(data)
    version = values.get("schema_version")
    allowed = {"schema_version", "repositories"}
    if version == 2:
        allowed |= {"network_domains", "tools", "sensitive_exceptions"}
    if type(version) is not int or version not in {1, 2} or set(values) - allowed:
        raise SetupError("unsupported permissions schema")
    entries = values.get("repositories", [])
    if not isinstance(entries, list):
        raise SetupError("malformed permissions records")
    records = {}
    fields = {"alias", "repository", "level", "pointer_sha256"}
    for record in entries:
        if (not isinstance(record, dict) or set(record) != fields
                or not all(isinstance(value, str) for value in record.values())
                or not re.fullmatch(r"[A-Za-z0-9_.-]+", record["alias"])
                or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", record["repository"])
                or record["level"] not in LEVELS
                or not re.fullmatch(r"[0-9a-f]{64}", record["pointer_sha256"])
                or record["alias"] in records):
            raise SetupError("invalid or duplicate permissions record")
        records[record["alias"]] = record
    return records, read_shared(values) if version == 2 else empty_shared()


def decision_records(data: bytes | None) -> dict:
    return read_policy(data)[0]


def render_decisions(records: list[dict], shared: dict) -> bytes:
    lines = ["# Approved Home Repository permission decisions.", "schema_version = 2",
             "network_domains = " + json.dumps(shared["networkDomains"])]
    for record in records:
        lines.extend(["", "[[repositories]]"])
        for name in ("alias", "repository", "level", "pointer_sha256"):
            lines.append(f"{name} = {json.dumps(record[name], ensure_ascii=False)}")
    for name, decision in sorted(shared["tools"].items()):
        lines.extend(["", "[[tools]]", "name = " + json.dumps(name),
                      "decision = " + json.dumps(decision)])
    for record in shared["sensitiveExceptions"]:
        lines.extend(["", "[[sensitive_exceptions]]"])
        for name in ("alias", "repository", "pointer_sha256", "path"):
            lines.append(f"{name} = {json.dumps(record[name], ensure_ascii=False)}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def config_mode() -> str:
    executable = shutil.which("codex")
    if executable:
        result = subprocess.run([executable, "--version"], capture_output=True, text=True)
        version = re.search(r"(\d+)\.(\d+)\.\d+", result.stdout)
        if result.returncode == 0 and version and tuple(map(int, version.groups())) >= (0, 138):
            return "profile"
    return "read-only"


def validate_config(content: bytes) -> dict:
    try:
        import tomllib as parser
    except ImportError:
        try:
            import tomli as parser
        except ImportError:
            try:
                from pip._vendor import tomli as parser
            except ImportError:
                raise SetupError("TOML validation requires Python 3.11+ or the tomli package") from None
    try:
        return parser.loads(content.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise SetupError("existing or generated Codex config is not valid TOML") from None


def managed_profile(block_values: dict) -> dict:
    profiles = block_values.get("permissions", {})
    profile = profiles.get("ai-workflow-home", {}) if isinstance(profiles, dict) else {}
    if (not isinstance(profile, dict) or set(profile) - {"filesystem", "workspace_roots", "network"}
            or block_values != {"permissions": {"ai-workflow-home": profile}}):
        raise SetupError("unrecognized managed Codex permission profile")
    rules = profile.get("filesystem")
    if not isinstance(rules, dict) or not rules:
        raise SetupError("unrecognized managed Codex filesystem configuration")
    for path, value in rules.items():
        if path == ":workspace_roots":
            if (not isinstance(value, dict) or set(value) - set(PROTECTED_PATTERNS)
                    or any(level != "deny" for level in value.values())):
                raise SetupError("unrecognized managed sensitive path configuration")
        elif path == "glob_scan_max_depth":
            if type(value) is not int or value < 1:
                raise SetupError("unrecognized managed glob limit")
        elif not isinstance(value, str) or value not in {"read", "write", "deny"}:
            raise SetupError("unrecognized managed Codex filesystem configuration")
    roots = profile.get("workspace_roots", {})
    if not isinstance(roots, dict) or any(value is not True for value in roots.values()):
        raise SetupError("unrecognized managed workspace roots")
    if "network" in profile:
        network = profile["network"]
        if (not isinstance(network, dict) or set(network) - {"enabled", "domains"}
                or type(network.get("enabled")) is not bool):
            raise SetupError("unrecognized managed network configuration")
        domains = network.get("domains", {})
        if (not isinstance(domains, dict) or any(value != "allow" for value in domains.values())
                or ("*" in domains) or network["enabled"] != bool(domains)):
            raise SetupError("managed network requires a specific allowlist when enabled")
    return profile


def strip_managed_config(old: str) -> str:
    original_values = validate_config(old.encode("utf-8"))
    selector = None
    for begin, end in ((MANAGED_START, MANAGED_END), (PROFILE_START, PROFILE_END),
                       (PROXY_START, PROXY_END)):
        if begin not in old and end not in old:
            continue
        if old.count(begin) != 1 or old.count(end) != 1 or old.index(begin) > old.index(end):
            raise SetupError("malformed managed Codex configuration")
        before, rest = old.split(begin, 1)
        block, after = rest.split(end, 1)
        if (before and not before.endswith("\n")) or not block.endswith("\n"):
            raise SetupError("managed Codex markers must be complete lines")
        block_values = validate_config(block.encode("utf-8"))
        if begin == MANAGED_START:
            if block not in ('sandbox_mode = "read-only"\n',
                             'default_permissions = "ai-workflow-home"\n'):
                raise SetupError("unrecognized managed Codex selector")
            selector, value = next(iter(block_values.items()))
            if original_values.get(selector) != value:
                raise SetupError("managed Codex selector does not match the parsed configuration")
            del original_values[selector]
        elif begin == PROFILE_START:
            if selector != "default_permissions":
                raise SetupError("managed permission profile is missing its selector")
            profile = managed_profile(block_values)
            original_profiles = original_values.get("permissions")
            if (not isinstance(original_profiles, dict)
                    or original_profiles.get("ai-workflow-home") != profile):
                raise SetupError("managed Codex profile does not match the parsed configuration")
            del original_profiles["ai-workflow-home"]
        else:
            if block_values not in ({"network_proxy": True}, {"features": {"network_proxy": True}}):
                raise SetupError("unrecognized managed network proxy setting")
            features = original_values.get("features")
            if not isinstance(features, dict) or features.get("network_proxy") is not True:
                raise SetupError("managed network proxy setting is inconsistent")
            del features["network_proxy"]
        old = before + after

    remaining_values = validate_config(old.encode("utf-8"))
    for key in ("permissions", "features"):
        if original_values.get(key) == {} and key not in remaining_values:
            del original_values[key]
    if remaining_values != original_values:
        raise SetupError("managed marker removal would change unrelated Codex configuration")
    return old


def current_level(prior: dict, repository: str, local_path: str) -> str:
    if (prior.get("repository") == repository
            and prior.get("pointer_sha256") == digest(local_path.encode("utf-8"))):
        return prior["level"]
    return "Deny"


def check_operation(root: Path, alias: str, action: str) -> dict:
    """Inspect policy only. No proposal or host authority can be inferred from a decision."""
    if action not in ACTION_GATES:
        raise SetupError("unknown permission operation")
    home = home_identity(root)["trackerRepository"]
    instructions = read_target(root, AGENTS)
    if instructions is None:
        raise SetupError("Home needs AGENTS.md with registered repository pointers")
    pointers = navigation(instructions.decode("utf-8"))
    existing = decision_records(read_target(root, DECISIONS))
    if alias in pointers:
        local_path, repository = pointers[alias]
        level = current_level(existing.get(alias, {}), repository, local_path)
    else:
        repository, level = None, "Deny"
    allowed = action in CAPABILITIES[level]
    return {"home": home, "alias": alias, "repository": repository, "level": level,
            "action": action, "decisionAllows": allowed,
            "requiresGate": ACTION_GATES[action] if allowed else None,
            "effectiveStatus": "unverified" if allowed else "denied-by-decision"}


def filesystem_level(level: str) -> str:
    if level == "Deny":
        return "deny"
    if level == "Read":
        return "read"
    return "write"


def paths_overlap(left: Path, right: Path) -> bool:
    return left == right or left in right.parents or right in left.parents


def guarded_git_path(path: Path, denied_roots: list[Path]) -> Path:
    lexical = Path(os.path.abspath(path))
    if any(paths_overlap(lexical, denied) for denied in denied_roots):
        raise SetupError("Git metadata overlaps a denied registered path or protected Home metadata")
    actual = lexical.resolve(strict=True)
    if any(paths_overlap(actual, denied) for denied in denied_roots):
        raise SetupError("Git metadata resolves to a denied registered path or protected Home metadata")
    return actual


def git_metadata_paths(target: Path, denied_roots: list[Path]) -> set[Path]:
    """Inspect an authorized checkout's Git paths before asking Git to follow them."""
    marker = target / ".git"
    resolved_marker = guarded_git_path(marker, denied_roots)
    if resolved_marker.is_file():
        value = resolved_marker.read_text(encoding="utf-8").strip()
        if not value.startswith("gitdir: ") or not value.removeprefix("gitdir: "):
            raise SetupError("invalid linked Git worktree marker")
        git_dir = guarded_git_path(marker.parent / value.removeprefix("gitdir: "), denied_roots)
    else:
        git_dir = resolved_marker
    if not git_dir.is_dir():
        raise SetupError("expected an actual Git metadata directory")
    common_marker = git_dir / "commondir"
    if common_marker.is_symlink() or common_marker.exists():
        marker_data = guarded_git_path(common_marker, denied_roots)
        if not marker_data.is_file():
            raise SetupError("invalid Git common directory marker")
        common_value = marker_data.read_text(encoding="utf-8").strip()
        if not common_value:
            raise SetupError("empty Git common directory marker")
        common_dir = guarded_git_path(git_dir / common_value, denied_roots)
    else:
        common_dir = git_dir
    if not common_dir.is_dir():
        raise SetupError("expected an actual Git common directory")
    result = git(target, "rev-parse", "--path-format=absolute", "--git-dir", "--git-common-dir")
    if result.returncode:
        raise SetupError("cannot verify Git metadata directories")
    paths = result.stdout.strip().splitlines()
    if len(paths) != 2 or [Path(path).resolve() for path in paths] != [git_dir, common_dir]:
        raise SetupError("Git metadata does not match the verified checkout markers")
    return {marker, git_dir, common_dir}


def check_shared(root: Path, kind: str, values: list[str]) -> dict:
    home_identity(root)
    existing, shared = read_policy(read_target(root, DECISIONS))
    if kind == "network":
        allowed = domain_allowed(shared["networkDomains"], values[0])
        return shared_result(allowed, domain=values[0])
    if kind == "tool":
        tool = tool_name(values[0])
        return shared_result(shared["tools"].get(tool) == "Allow", tool=tool)
    alias, raw_path = values
    path = relative_path(raw_path)
    instructions = read_target(root, AGENTS)
    if instructions is None:
        raise SetupError("Home needs registered repository pointers")
    pointers = navigation(instructions.decode("utf-8"))
    level, exception = "Deny", False
    if alias in pointers:
        local_path, repository = pointers[alias]
        prior = existing.get(alias, {})
        level = current_level(prior, repository, local_path)
        if level != "Deny" and is_sensitive(path):
            exception = exception_record(prior, path) in shared["sensitiveExceptions"]
    protected = is_sensitive(path)
    return shared_result(level != "Deny" and (not protected or exception), alias=alias,
                         path=path, level=level, protected=protected, exactException=exception)


def validate_exception_path(target: Path, path: str, metadata: list[Path],
                            other_checkouts: list[Path]) -> Path:
    current = target
    for part in PurePosixPath(path).parts:
        current /= part
        if current.is_symlink():
            raise SetupError("sensitive exceptions cannot traverse a symlink")
        if any(paths_overlap(current, protected) for protected in metadata):
            raise SetupError("sensitive exception overlaps protected Git metadata")
        if any(other == current or other in current.parents for other in other_checkouts
               if target in other.parents):
            raise SetupError("sensitive exception crosses another registered repository")
    if current.exists() and not current.is_file():
        raise SetupError("sensitive exception must name a single file, not a directory")
    return current


def resolve_exceptions(existing: dict, records: list[dict], descriptions: list[dict],
                       requested: list[list[str]], removed: list[list[str]],
                       metadata: list[Path], checkouts: list[Path]) -> tuple[list[dict], dict]:
    decisions = {record["alias"]: record for record in records}
    verified = {record["alias"]: Path(record["verifiedRoot"]) for record in descriptions
                if record["identityStatus"] == "verified"}
    entries = {}
    for record in existing["sensitiveExceptions"]:
        prior = decisions.get(record["alias"])
        if (prior and prior["level"] != "Deny" and all(
                record[key] == prior[key] for key in ("repository", "pointer_sha256"))):
            entries[(record["alias"], record["path"])] = record
    seen = set()
    for alias, raw_path in removed:
        key = (alias, relative_path(raw_path))
        if key in seen:
            raise SetupError("duplicate sensitive exception change")
        seen.add(key)
        entries.pop(key, None)
    for alias, raw_path in requested:
        path = relative_path(raw_path)
        key = (alias, path)
        if alias not in verified or key in seen:
            raise SetupError("sensitive exception needs an authorized unique repository path")
        seen.add(key)
        entries[key] = exception_record(decisions[alias], path)
    exceptions = []
    rules = {}
    for (alias, path), record in sorted(entries.items()):
        target = verified[alias]
        location = validate_exception_path(target, path, metadata, checkouts)
        rules[str(location)] = filesystem_level(decisions[alias]["level"])
        exceptions.append(record)
    return exceptions, rules


def ensure_proxy_setting(old: str) -> tuple[str, str]:
    values = validate_config(old.encode("utf-8"))
    features = values.get("features", {})
    if not isinstance(features, dict):
        raise SetupError("existing Codex features configuration requires explicit resolution")
    if features.get("network_proxy") is True:
        return old, ""
    if "network_proxy" in features:
        raise SetupError("existing disabled network proxy conflicts with the requested allowlist")
    expected = {**values, "features": {**features, "network_proxy": True}}
    # Try a safe dotted top-level key, or insert into an existing explicit features table.
    block = PROXY_START + 'features.network_proxy = true\n' + PROXY_END
    candidates = [(block + old, block)]
    section = PROXY_START + 'network_proxy = true\n' + PROXY_END
    for header in re.finditer(r"(?m)^\s*\[features\][ \t]*(?:#[^\n]*)?\n", old):
        candidates.append((old[:header.end()] + section + old[header.end():], section))
    # Implicit features tables can also be completed at the end of the file.
    appended = PROXY_START + '[features]\nnetwork_proxy = true\n' + PROXY_END
    candidates.append((old + ("\n" if old and not old.endswith("\n") else "") + appended, appended))
    for candidate, managed in candidates:
        try:
            if validate_config(candidate.encode("utf-8")) == expected:
                return candidate, managed
        except SetupError:
            continue
    raise SetupError("cannot safely add the network proxy setting to existing Codex configuration")


def render_config(original: bytes | None, root: Path, rules: dict[str, str], mode: str,
                  workspace_roots: list[str], domains: list[str]) -> tuple[bytes, str]:
    old = strip_managed_config(original.decode("utf-8")) if original is not None else ""
    values = validate_config(old.encode("utf-8"))
    profiles = values.get("permissions", {})
    if (any(key in values for key in ("sandbox_mode", "sandbox_workspace_write", "default_permissions"))
            or not isinstance(profiles, dict) or "ai-workflow-home" in profiles):
        raise SetupError("existing Codex permissions require explicit conflict resolution")
    if mode == "read-only":
        header = MANAGED_START + 'sandbox_mode = "read-only"\n' + MANAGED_END
        return (header + old).encode("utf-8"), header
    proxy = ""
    if domains:
        old, proxy = ensure_proxy_setting(old)
    header = MANAGED_START + 'default_permissions = "ai-workflow-home"\n' + MANAGED_END
    profile = [PROFILE_START.rstrip("\n"), "[permissions.ai-workflow-home.filesystem]",
               '":minimal" = "read"', f'{json.dumps(str(root), ensure_ascii=False)} = "read"',
               f"glob_scan_max_depth = {GLOB_SCAN_MAX_DEPTH}"]
    for path, level in sorted(rules.items()):
        profile.append(f'{json.dumps(path, ensure_ascii=False)} = "{level}"')
    for pattern in GLOBAL_SENSITIVE:
        profile.append(f'{json.dumps(pattern)} = "deny"')
    profile.append('[permissions.ai-workflow-home.filesystem.":workspace_roots"]')
    profile.extend(f'{json.dumps(pattern)} = "deny"' for pattern in PROTECTED_PATTERNS)
    profile.append("[permissions.ai-workflow-home.workspace_roots]")
    profile.extend(f'{json.dumps(path, ensure_ascii=False)} = true' for path in workspace_roots)
    profile.extend(["[permissions.ai-workflow-home.network]", f"enabled = {str(bool(domains)).lower()}"])
    if domains:
        profile.append("[permissions.ai-workflow-home.network.domains]")
        profile.extend(f'{json.dumps(domain)} = "allow"' for domain in domains)
    profile.append(PROFILE_END.rstrip("\n"))
    separator = "\n" if old and not old.endswith("\n") else ""
    managed = "\n".join(profile) + "\n"
    return (header + old + separator + managed).encode("utf-8"), header + proxy + managed


def snapshot_paths() -> set[Path]:
    return {AGENTS, HOME_TRACKER_PATH, DECISIONS, CONFIG, IGNORE, RECEIPT_PATH, MATT_RECEIPT_PATH, RUNTIME, HOOKS, *IGNORE_CONTEXT}


def input_snapshot(root: Path) -> tuple[dict, dict]:
    identities, contents = {}, {}
    for path in sorted(snapshot_paths()):
        data = read_target(root, path)
        mode = (root / path).stat().st_mode & 0o777 if data is not None else None
        identities[path] = {"hash": receipt_hash(data) if data is not None else None,
                            "mode": mode}
        contents[path] = data
    return identities, contents


def probe_ignores(content: bytes, old: dict) -> dict:
    """Check durable Git ignore rules without relying on user-global excludes."""
    with tempfile.TemporaryDirectory(prefix="home-permission-ignore-") as directory:
        probe = Path(directory)
        initialized = git(probe, "-c", "core.excludesFile=/dev/null", "init", "--template=", "-q")
        if initialized.returncode:
            raise SetupError("cannot initialize isolated Git ignore preview")
        (probe / IGNORE).write_bytes(content)
        for path in IGNORE_CONTEXT:
            if old[path] is not None:
                target = probe / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(old[path])
        result = {}
        for path in (CONFIG, RECEIPT_PATH, RUNTIME, HOOKS, DECISIONS, CHECKPOINT_DIRECTORY):
            target = probe / path
            target.parent.mkdir(parents=True, exist_ok=True)
            if path == CHECKPOINT_DIRECTORY:
                target.mkdir()
            else:
                target.touch()
            ignored = git(probe, "-c", "core.excludesFile=/dev/null",
                          "check-ignore", "--no-index", "--quiet", path.as_posix())
            if ignored.returncode not in {0, 1}:
                raise SetupError("cannot validate proposed Git ignore rules")
            result[path] = ignored.returncode == 0
        return result


def render_ignore(old: dict) -> bytes:
    original = old[IGNORE]
    candidate = original or b""
    current = probe_ignores(candidate, old)
    for path in (CONFIG, RECEIPT_PATH, RUNTIME, HOOKS, CHECKPOINT_DIRECTORY):
        if not current[path] or original is None:
            if candidate and not candidate.endswith(b"\n"):
                candidate += b"\n"
            candidate += ("/" + path.as_posix() + ("/" if path == CHECKPOINT_DIRECTORY else "") + "\n").encode("utf-8")
    verified = probe_ignores(candidate, old)
    if any(not verified[path] for path in (CONFIG, RECEIPT_PATH, RUNTIME, HOOKS, CHECKPOINT_DIRECTORY)) or verified[DECISIONS]:
        raise SetupError("proposed Git ignore rules conflict with tracked policy or ignored local setup files")
    return candidate


def repository_changes(existing: dict, records: list[dict]) -> list[dict]:
    proposed = {record["alias"]: record for record in records}
    changes = []
    for alias in sorted(set(existing) | set(proposed)):
        previous, current = existing.get(alias), proposed.get(alias)
        if previous == current:
            continue
        if previous is None:
            kind = "added"
        elif current is None:
            kind = "removed"
        elif any(previous[key] != current[key] for key in ("repository", "pointer_sha256")):
            kind = "identity-changed"
        else:
            kind = "permission-changed"
        before_level = previous["level"] if previous else "Deny"
        after_level = current["level"] if current else "Deny"
        previous_capabilities = set(CAPABILITIES[before_level])
        capabilities = set(CAPABILITIES[after_level])
        changes.append({"alias": alias, "kind": kind,
                        "previousRepository": previous["repository"] if previous else None,
                        "repository": current["repository"] if current else None,
                        "previousPointerSha256": previous["pointer_sha256"] if previous else None,
                        "pointerSha256": current["pointer_sha256"] if current else None,
                        "previousLevel": before_level, "level": after_level,
                        "capabilityChanges": {"added": sorted(capabilities - previous_capabilities),
                                              "removed": sorted(previous_capabilities - capabilities)}})
    return changes


def shared_changes(previous: dict, current: dict) -> dict:
    old_domains, domains = set(previous["networkDomains"]), set(current["networkDomains"])
    old_tools, tools = previous["tools"], current["tools"]
    return {
        "networkDomains": {"added": sorted(domains - old_domains), "removed": sorted(old_domains - domains)},
        "toolDecisions": [{"name": name, "previousDecision": old_tools.get(name), "decision": tools.get(name)}
                          for name in sorted(set(old_tools) | set(tools)) if old_tools.get(name) != tools.get(name)],
        "sensitiveExceptions": {
            "added": [entry for entry in current["sensitiveExceptions"] if entry not in previous["sensitiveExceptions"]],
            "removed": [entry for entry in previous["sensitiveExceptions"] if entry not in current["sensitiveExceptions"]],
        },
    }


def no_setup_options() -> argparse.Namespace:
    return argparse.Namespace(network_domain=None, clear_network=False, tool=[],
                              sensitive_exception=[], remove_sensitive_exception=[])


def matt_receipt_status(root: Path, present: bool) -> str:
    if not present:
        return "absent"
    tracked = git(root, "ls-files", "--", MATT_RECEIPT_PATH.as_posix())
    if (tracked.returncode or tracked.stdout
            or git(root, "check-ignore", "--quiet", MATT_RECEIPT_PATH.as_posix()).returncode != 0):
        return "unverified"
    validator = Path(__file__).resolve().parents[2] / "setup-matt-pocock-skills/scripts/validate_setup_receipt.py"
    result = subprocess.run([sys.executable, "-B", str(validator), str(root),
                             "--receipt", MATT_RECEIPT_PATH.as_posix()],
                            capture_output=True, text=True)
    return "valid" if result.returncode == 0 else "unverified"


def plan(root: Path, requested: list[list[str]], args: argparse.Namespace) -> tuple[dict, dict, dict, dict]:
    identity = home_identity(root)
    home = identity["trackerRepository"]
    home_metadata = git_metadata_paths(root, [])
    identities, old = input_snapshot(root)
    if old[AGENTS] is None:
        raise SetupError("Home needs AGENTS.md with registered repository pointers")
    pointers = navigation(old[AGENTS].decode("utf-8"))
    if not pointers:
        raise SetupError("Home has no registered repository pointers")
    existing, previous_shared = read_policy(old[DECISIONS])
    shared = compose_shared(previous_shared, args.network_domain, args.clear_network, args.tool)
    explicit = {}
    for alias, level in requested:
        if alias not in pointers or alias in explicit or level not in LEVELS:
            raise SetupError("permission must name a unique registered alias and supported level")
        explicit[alias] = level

    global_denied = [Path(pattern).expanduser() for pattern in GLOBAL_SENSITIVE]
    records, descriptions, target_roots = [], [], set()
    lexical_rules, actual_roots, pointer_paths, metadata_rules, previous_levels = {}, {}, {}, {}, {}
    # Determine decisions and lexical path overlaps before probing any Read checkout.
    for alias, (local_path, repository) in sorted(pointers.items()):
        if (not local_path.isprintable() or "://" in local_path
                or any(pattern.search(local_path) for pattern in SECRET_PATTERNS)):
            raise SetupError("invalid or credential-like Home pointer path")
        path_hash = digest(local_path.encode("utf-8"))
        prior = existing.get(alias, {})
        previous = current_level(prior, repository, local_path)
        previous_levels[alias] = previous
        level = explicit.get(alias, previous)
        records.append({"alias": alias, "repository": repository, "level": level,
                        "pointer_sha256": path_hash})
        try:
            expanded = root / Path(local_path).expanduser()
        except RuntimeError:
            raise SetupError("Home pointer contains an unknown user home directory") from None
        pointer_paths[alias] = expanded
        lexical = Path(os.path.abspath(expanded))
        if (lexical == root or lexical in root.parents or str(lexical) in lexical_rules
                or any(paths_overlap(lexical, path) for path in home_metadata)):
            raise SetupError("pointer overlaps the Home or its Git metadata, or duplicates another checkout")
        if level != "Deny" and any(global_path == lexical or global_path in lexical.parents
                                   for global_path in global_denied):
            raise SetupError("repository pointer falls inside globally protected local credentials")
        lexical_rules[str(lexical)] = level
    denied_roots = [Path(path) for path, level in lexical_rules.items() if level == "Deny"]
    for read, level in lexical_rules.items():
        if level != "Deny" and any(denied in Path(read).parents for denied in denied_roots):
            raise SetupError("authorized target descends from a denied registered path")
    for record in records:
        alias, repository, level = (record[key] for key in ("alias", "repository", "level"))
        previous = previous_levels[alias]
        old_actions = set(CAPABILITIES[previous])
        new_actions = set(CAPABILITIES[level])
        description = {"alias": alias, "repository": repository, "level": level,
                       "identityStatus": "not-checked", "previousLevel": previous,
                       "capabilities": list(CAPABILITIES[level]),
                       "capabilityChanges": {"added": sorted(new_actions - old_actions),
                                             "removed": sorted(old_actions - new_actions)}}
        if level != "Deny":
            # This is the only branch that touches the target's filesystem or Git.
            target = pointer_paths[alias].resolve(strict=True)
            if (target == root or target in root.parents or target in target_roots
                    or any(paths_overlap(target, path) for path in home_metadata)):
                raise SetupError("authorized pointer refers to the Home, Home metadata, an ancestor or duplicate checkout")
            if any(denied == target or denied in target.parents for denied in denied_roots):
                raise SetupError("authorized target resolves inside a denied registered path")
            if any(global_path == target or global_path in target.parents for global_path in global_denied):
                raise SetupError("repository target falls inside globally protected local credentials")
            try:
                metadata = git_metadata_paths(target, denied_roots + list(home_metadata) + global_denied)
                remote = target_identity(target, repository)
            except (SetupError, OSError) as error:
                raise SetupError(f"repository {alias} identity or Git metadata needs confirmation: {error}") from None
            target_roots.add(target)
            actual_roots[str(target)] = level
            git_access = "write" if level in {"Develop", "Full"} else "read"
            for path in metadata:
                if path == root or path in root.parents or path == target or path in target.parents:
                    raise SetupError("Git metadata grant cannot cover a repository root")
                if str(path) in metadata_rules and metadata_rules[str(path)] != git_access:
                    raise SetupError("registered checkouts have conflicting Git metadata permissions")
                metadata_rules[str(path)] = git_access
            description["gitMetadataPaths"] = sorted(str(path) for path in metadata)
            description["identityStatus"] = "verified"
            description["remoteName"] = remote
            description["verifiedRoot"] = str(target)
        descriptions.append(description)
    repository_rules = {**actual_roots, **lexical_rules}
    for path, access in metadata_rules.items():
        metadata = Path(path)
        for repository_path, level in repository_rules.items():
            checkout = Path(repository_path)
            if metadata == checkout or metadata in checkout.parents:
                raise SetupError("Git metadata grant cannot cover a registered repository")
            if checkout in metadata.parents and access == "write" and level in {"Read", "Write"}:
                raise SetupError("Git metadata write would exceed another repository decision")
    # Render positive access only for the verified canonical checkout. Codex
    # rejects writable symlink roots at sandbox startup. Keep declared paths
    # for safety checks and lexical Deny without resolving denied targets.
    grants = {**actual_roots, **{path: level for path, level in lexical_rules.items() if level == "Deny"}}
    rules = {path: filesystem_level(level) for path, level in grants.items()}
    rules.update(metadata_rules)
    exceptions, exception_rules = resolve_exceptions(
        previous_shared, records, descriptions, args.sensitive_exception, args.remove_sensitive_exception,
        [Path(path) for path in metadata_rules] + list(home_metadata),
        [Path(path) for path in repository_rules])
    shared["sensitiveExceptions"] = exceptions
    rules.update(exception_rules)
    workspace_roots = sorted({str(root), *actual_roots})
    prior_runtime = load_manifest(old[RUNTIME])
    routes, runtime, workspace_roots, effective_domains = derive(
        root, identity, pointers, descriptions, records, shared,
        prior_runtime, args, rules, workspace_roots, exception_rules)
    mode = config_mode()
    plan_target_checkpoints(prior_runtime, args, runtime, routes, rules, mode, lexical_rules)
    workspace_roots = plan_tool_runtime(prior_runtime, args, runtime, root, rules,
                                        [*home_metadata, *global_denied, *(Path(path) for path in lexical_rules)], workspace_roots, mode)
    checkpoint_exists = checkpoint_directory(root)
    checkpoint = root / CHECKPOINT_DIRECTORY
    if any(paths_overlap(checkpoint, Path(path)) for path in {*rules, *lexical_rules}) or any(
            paths_overlap(checkpoint, path) for path in home_metadata):
        raise SetupError("Home checkpoint directory overlaps a registered repository or Git metadata")
    if mode == "profile":
        rules[str(checkpoint)] = "write"
    runtime["checkpointPath"] = CHECKPOINT_DIRECTORY.as_posix() + "/"
    runtime["checkpointGrant"] = "write" if mode == "profile" else "unsupported"
    runtime["checkpointDirectoryPresentBefore"] = checkpoint_exists
    runtime["checkpointWillCreateDirectory"] = not checkpoint_exists and mode == "profile"
    ignored = git(root, "check-ignore", "--quiet", str(DECISIONS))
    if ignored.returncode != 1:
        raise SetupError("permission decisions must be trackable; check Git ignore rules")
    for path in (CONFIG, RECEIPT_PATH, RUNTIME, HOOKS):
        tracked = git(root, "ls-files", "--", path.as_posix())
        if tracked.returncode:
            raise SetupError("cannot verify local permission configuration tracking state")
        if tracked.stdout:
            raise SetupError(f"local permission configuration is already tracked: {path}")
    decisions = render_decisions(records, shared)
    config, managed = render_config(old[CONFIG], root, rules, mode, workspace_roots,
                                    effective_domains)
    config_values = validate_config(config)
    hooks = render_hooks(old[HOOKS], root, config_values)
    manifest = manifest_bytes(identity, routes, runtime, config, config_values, hooks, shared)
    outputs = {IGNORE: render_ignore(old), CONFIG: config, DECISIONS: decisions,
               HOOKS: hooks, RUNTIME: manifest}
    runtime["effectiveNetworkDomains"] = effective_domains
    runtime["sensitiveExceptionsRequested"] = not bool(runtime["includedRoutes"])
    runtime["manifestPath"] = RUNTIME.as_posix()
    runtime["hookPath"] = HOOKS.as_posix()
    runtime["hookCommand"] = hook_command(root)

    changes = [{"path": str(path), "beforeSha256": digest(old[path]) if old[path] is not None else None,
                "afterSha256": digest(content)} for path, content in outputs.items()
               if old[path] != content]
    changed_repositories = repository_changes(existing, records)
    shared_delta = shared_changes(previous_shared, shared)
    shared_modified = previous_shared != shared
    if old[CONFIG] == config:
        config_change = "unchanged"
    elif old[CONFIG] is None:
        config_change = "missing"
    else:
        config_change = "update" if changed_repositories or shared_modified else "repair"
    durable_mutations = any(old[path] != outputs[path] for path in DURABLE_PATHS)
    matt_before = matt_receipt_status(root, old[MATT_RECEIPT_PATH] is not None)
    matt_expected = ("may-be-stale" if matt_before == "valid" and old[IGNORE] != outputs[IGNORE]
                     else matt_before)
    payload = {"home": home, "root": str(root), "remoteName": identity["remoteName"], "repositories": descriptions,
               "repositoryChanges": changed_repositories, "sharedChanges": shared_delta,
               "requiresConfirmation": bool(changes) or runtime["checkpointWillCreateDirectory"], "localConfigChange": config_change,
               "receiptPath": RECEIPT_PATH.as_posix(), "receiptWillWrite": durable_mutations,
               "runtime": runtime,
               "mattSetupReceipt": {"path": MATT_RECEIPT_PATH.as_posix(), "beforeStatus": matt_before,
                                    "expectedAfterStatus": matt_expected},
               "navigationSha256": digest(old[AGENTS]), "changes": changes,
               "shared": {**shared, "protectedPatterns": list(PROTECTED_PATTERNS),
                          "globalProtectedPaths": list(GLOBAL_SENSITIVE)},
               "previousShared": previous_shared,
               "generated": {"permissionsToml": decisions.decode("utf-8"),
                             "codexManagedSections": managed,
                             "gitignoreRule": "/.codex/config.toml",
                             "permissionReceiptIgnoreRule": "/" + RECEIPT_PATH.as_posix(),
                             "runtimeIgnoreRules": ["/" + path.as_posix() for path in (HOOKS, RUNTIME)] + ["/" + CHECKPOINT_DIRECTORY.as_posix() + "/"]},
               "limitations": LIMITATIONS + (["Installed Codex permission profiles could not be confirmed; "
                   "legacy read-only sandbox cannot enforce per-repository Deny reads, sensitive path restrictions or exceptions, network allowlists, or Write, Develop, or Full write/Git capabilities."]
                   if mode == "read-only" else []), "configMode": mode,
               "configStatus": "requires-new-trusted-session"}
    # The token binds the exact displayed preview, all current inputs (including
    # nested ignore context and any prior local receipt) and all generated outputs.
    # The receipt stores this compact hash binding, never existing config content.
    binding = {"repository": identity,
               "previewHash": receipt_hash(json.dumps(payload, sort_keys=True).encode("utf-8")),
               "inputs": {path.as_posix(): value for path, value in identities.items()},
               "outputs": {path.as_posix(): receipt_hash(content) for path, content in outputs.items()}}
    payload["planToken"] = plan_token(binding)
    return payload, old, outputs, binding


def atomic_write(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    mode = target.stat().st_mode & 0o777 if target.exists() else 0o600
    fd, temporary = tempfile.mkstemp(prefix=".permissions-", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            os.fchmod(output.fileno(), mode)
            output.write(data)
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def apply(root: Path, old: dict, outputs: dict, binding: dict, checkpoint_expected: bool) -> bool:
    from permissions_receipt import validate_receipt

    receipt = receipt_bytes(binding["repository"], binding, old, outputs)
    expected = dict(old)
    expected_ids = {Path(path): value for path, value in binding["inputs"].items()}
    planned = dict(outputs)
    if receipt is not None:
        planned[RECEIPT_PATH] = receipt
    written = []
    checkpoint_created = False
    parents = {parent for path in planned for parent in path.parents if parent != Path(".")}
    existing_dirs = {parent for parent in parents if (root / parent).exists()}

    def require_current_inputs() -> None:
        identities, contents = input_snapshot(root)
        if (identities != expected_ids or contents != expected
                or checkpoint_directory(root) != checkpoint_expected):
            raise SetupError("approved setup inputs changed during apply")

    def write(path: Path, data: bytes) -> None:
        if expected[path] == data:
            return
        require_current_inputs()
        atomic_write(root / path, data)
        written.append(path)
        expected[path] = data
        expected_ids[path] = {"hash": receipt_hash(data),
                              "mode": (root / path).stat().st_mode & 0o777}

    try:
        require_current_inputs()
        for path, data in outputs.items():
            write(path, data)
        if git(root, "check-ignore", "--quiet", str(DECISIONS)).returncode != 1:
            raise SetupError("permission decisions are ignored by Git")
        for path in (CONFIG, RECEIPT_PATH, RUNTIME, HOOKS):
            if git(root, "check-ignore", "--quiet", path.as_posix()).returncode != 0:
                raise SetupError(f"local permission configuration is not effectively ignored: {path}")
        require_current_inputs()
        directory_exists = checkpoint_directory(root)
        if not checkpoint_ignored(root):
            raise SetupError("Home checkpoint directory is not effectively ignored")
        applied_config = validate_config(read_target(root, CONFIG))
        if applied_config.get("default_permissions") == "ai-workflow-home" and not directory_exists:
            (root / CHECKPOINT_DIRECTORY).mkdir()
            checkpoint_created = True
            checkpoint_expected = True
        decision_records(read_target(root, DECISIONS))
        validate_config(read_target(root, CONFIG))
        if receipt is not None:
            write(RECEIPT_PATH, receipt)
            validate_receipt(root, root / RECEIPT_PATH, plan_token(binding))
        elif written or checkpoint_created:
            fresh, _, _, _ = plan(root, [], no_setup_options())
            if fresh["changes"]:
                raise SetupError("local permission configuration render-equivalence failed")
        require_current_inputs()
        if applied_config.get("default_permissions") == "ai-workflow-home" and not checkpoint_directory(root):
            raise SetupError("approved Home checkpoint directory disappeared during apply")
    except (SetupError, OSError, UnicodeError) as original:
        incomplete = []
        for path in reversed(written):
            try:
                if (read_target(root, path) != planned[path]
                        or ((root / path).stat().st_mode & 0o777) != expected_ids[path]["mode"]):
                    incomplete.append(str(path))
                    continue
                if old[path] is None:
                    (root / path).unlink()
                else:
                    atomic_write(root / path, old[path])
            except (SetupError, OSError):
                incomplete.append(str(path))
        if checkpoint_created:
            try:
                (root / CHECKPOINT_DIRECTORY).rmdir()
            except OSError:
                incomplete.append(CHECKPOINT_DIRECTORY.as_posix())
        for parent in sorted(parents - existing_dirs, key=lambda path: len(path.parts), reverse=True):
            try:
                (root / parent).rmdir()
            except OSError:
                pass
        if incomplete:
            raise SetupError("setup failed; inspect preserved changes at " + ", ".join(incomplete)) from original
        raise
    return receipt is not None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--permission", nargs=2, action="append", metavar=("ALIAS", "LEVEL"), default=[])
    parser.add_argument("--check", nargs=2, metavar=("ALIAS", "ACTION"))
    parser.add_argument("--network-domain", action="append", metavar="DOMAIN")
    parser.add_argument("--clear-network", action="store_true")
    parser.add_argument("--tool", nargs=2, action="append", default=[], metavar=("NAME", "DECISION"))
    parser.add_argument("--sensitive-exception", nargs=2, action="append", default=[], metavar=("ALIAS", "PATH"))
    parser.add_argument("--remove-sensitive-exception", nargs=2, action="append", default=[], metavar=("ALIAS", "PATH"))
    parser.add_argument("--check-network", metavar="DOMAIN")
    parser.add_argument("--check-tool", metavar="NAME")
    parser.add_argument("--check-sensitive", nargs=2, metavar=("ALIAS", "PATH"))
    parser.add_argument("--tool-runtime-read", nargs=2, action="append", default=[], metavar=("TOOL", "ABSOLUTE_PATH"))
    parser.add_argument("--remove-tool-runtime-read", nargs=2, action="append", default=[], metavar=("TOOL", "ABSOLUTE_PATH"))
    parser.add_argument("--allow-target-checkpoint", action="append", default=[], metavar="SELECTOR")
    parser.add_argument("--remove-target-checkpoint", action="append", default=[], metavar="SELECTOR")
    parser.add_argument("--include-route", action="append", default=[], metavar="SELECTOR")
    parser.add_argument("--remove-route", action="append", default=[], metavar="SELECTOR")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--plan-token")
    args = parser.parse_args()
    checks = [value for value in (args.check, args.check_network, args.check_tool, args.check_sensitive)
              if value is not None]
    if len(checks) > 1 or (checks and (args.permission or args.apply or args.plan_token
                                      or args.network_domain or args.clear_network or args.tool
                                      or args.sensitive_exception or args.remove_sensitive_exception
                                      or args.include_route or args.remove_route
                                      or args.tool_runtime_read or args.remove_tool_runtime_read
                                      or args.allow_target_checkpoint or args.remove_target_checkpoint)):
        parser.error("permission checks are read-only and cannot be combined with each other or setup proposals")
    if args.apply != bool(args.plan_token):
        parser.error("--apply and --plan-token must be provided together")
    try:
        root = args.root.resolve(strict=True)
        if args.check:
            print(json.dumps(check_operation(root, *args.check), indent=2))
            return
        for kind, values in (("network", args.check_network), ("tool", args.check_tool),
                             ("sensitive", args.check_sensitive)):
            if values is not None:
                result = check_shared(root, kind, [values] if isinstance(values, str) else values)
                print(json.dumps(result, indent=2))
                return
        preview, old, outputs, binding = plan(root, args.permission, args)
        if args.apply:
            if not hmac.compare_digest(args.plan_token, preview["planToken"]):
                raise SetupError("approved plan does not match the current preview")
            if apply(root, old, outputs, binding, preview["runtime"]["checkpointDirectoryPresentBefore"]):
                preview["receipt"] = RECEIPT_PATH.as_posix()
            matt = preview["mattSetupReceipt"]
            matt_after = matt_receipt_status(root, old[MATT_RECEIPT_PATH] is not None)
            matt["afterStatus"] = ("stale" if matt["beforeStatus"] == "valid" and matt_after == "unverified"
                                   else matt_after)
        preview["status"] = "applied" if args.apply else "preview"
        print(json.dumps(preview, indent=2))
    except (SetupError, OSError, UnicodeError) as error:
        # Never dump raw remote output, config contents or credentials.
        raise SystemExit("Home permission setup failed: " + str(error)) from None


if __name__ == "__main__":
    main()
