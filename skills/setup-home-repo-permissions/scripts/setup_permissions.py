#!/usr/bin/env python3
"""Preview and apply one Home's first permission configuration."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "setup-matt-pocock-skills" / "scripts"))
from configure_repository import (SetupError, ensure_safe_target, github_repository,
                                  git_remote_url, navigation, SECRET_PATTERNS)

DECISIONS = Path(".agents/permissions.toml")
CONFIG = Path(".codex/config.toml")
IGNORE = Path(".gitignore")
AGENTS = Path("AGENTS.md")
LEVELS = {"Deny", "Read"}
MANAGED_START = "# BEGIN ai-workflow Home permissions\n"
MANAGED_END = "# END ai-workflow Home permissions\n"
PROFILE_START = "# BEGIN ai-workflow Home filesystem\n"
PROFILE_END = "# END ai-workflow Home filesystem\n"
LIMITATIONS = [
    "Deny blocks this setup from accessing target contents; configured deny paths are lexical "
    "and their identity or symlink targets remain uninspected.",
    "A new trusted Codex session must load the generated config. This setup cannot modify or "
    "verify current-session permissions.",
    "Host requirements, overrides and separately authorized actions may change effective access. "
    "Legacy sandbox_mode or --sandbox overrides permission profiles unless managed policy selects them.",
    "Permission profiles govern local sandboxed commands, not separate connectors, browser, "
    "MCP servers or other tools.",
]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def verify_identity(root: Path, expected: str | None = None) -> str:
    result = git(root, "rev-parse", "--show-toplevel")
    if result.returncode or Path(result.stdout.strip()).resolve() != root:
        raise SetupError("expected an exact Git worktree root")
    actual = github_repository(git_remote_url(root, "origin"))
    if expected is not None and actual.casefold() != expected.casefold():
        raise SetupError(f"repository identity does not match Home pointer {expected}")
    return actual


def read_target(root: Path, path: Path) -> bytes | None:
    target = root / path
    ensure_safe_target(root, target)
    return target.read_bytes() if target.exists() else None


def decision_records(data: bytes | None) -> dict:
    if data is None:
        return {}
    # Parse the exact credential-free, intentionally small schema we emit.
    # Reject unknown or malformed fields so a later schema cannot be overwritten.
    lines = data.decode("utf-8").splitlines()
    content = [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]
    if not content or content[0] != "schema_version = 1":
        raise SetupError("unsupported permissions schema")
    records = {}
    fields = ("alias", "repository", "level", "pointer_sha256")
    remainder = content[1:]
    while remainder:
        if len(remainder) < 5 or remainder[0] != "[[repositories]]":
            raise SetupError("malformed permissions record")
        entry = {}
        for name, line in zip(fields, remainder[1:5]):
            match = re.fullmatch(rf'{name} = "([A-Za-z0-9_.\-/]+)"', line)
            if not match:
                raise SetupError("unsupported permissions record")
            entry[name] = match[1]
        alias = entry["alias"]
        if (alias in records or entry["level"] not in LEVELS
                or not re.fullmatch(r"[0-9a-f]{64}", entry["pointer_sha256"])):
            raise SetupError("invalid or duplicate permissions record")
        records[alias] = entry
        remainder = remainder[5:]
    return records


def render_decisions(records: list[dict]) -> bytes:
    lines = ["# Approved Home Repository permission decisions.", "schema_version = 1"]
    for record in records:
        lines.extend(["", "[[repositories]]"])
        for name in ("alias", "repository", "level", "pointer_sha256"):
            lines.append(f"{name} = {json.dumps(record[name])}")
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


def strip_managed_config(old: str) -> str:
    original_values = validate_config(old.encode("utf-8"))
    selector = None
    for begin, end in ((MANAGED_START, MANAGED_END), (PROFILE_START, PROFILE_END)):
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
        else:
            if selector != "default_permissions":
                raise SetupError("managed filesystem profile is missing its selector")
            profiles = block_values.get("permissions", {})
            profile = profiles.get("ai-workflow-home", {}) if isinstance(profiles, dict) else {}
            rules = profile.get("filesystem", {}) if isinstance(profile, dict) else {}
            if (block_values != {"permissions": {"ai-workflow-home": {"filesystem": rules}}}
                    or not isinstance(rules, dict) or not rules
                    or any(not isinstance(level, str) or level not in {"read", "deny"}
                           for level in rules.values())):
                raise SetupError("unrecognized managed Codex filesystem configuration")
            original_profiles = original_values.get("permissions")
            if (not isinstance(original_profiles, dict)
                    or original_profiles.get("ai-workflow-home") != profile):
                raise SetupError("managed Codex filesystem does not match the parsed configuration")
            del original_profiles["ai-workflow-home"]
        old = before + after

    remaining_values = validate_config(old.encode("utf-8"))
    if original_values.get("permissions") == {} and "permissions" not in remaining_values:
        del original_values["permissions"]
    if remaining_values != original_values:
        raise SetupError("managed marker removal would change unrelated Codex configuration")
    return old


def render_config(original: bytes | None, root: Path, rules: dict[str, str], mode: str) -> tuple[bytes, str]:
    old = strip_managed_config(original.decode("utf-8")) if original is not None else ""
    if any(key in old for key in ("sandbox_mode", "sandbox_workspace_write", "default_permissions", "permissions.ai-workflow-home")):
        raise SetupError("existing Codex permissions require explicit conflict resolution")
    if mode == "read-only":
        header = MANAGED_START + 'sandbox_mode = "read-only"\n' + MANAGED_END
        return (header + old).encode("utf-8"), header
    header = MANAGED_START + 'default_permissions = "ai-workflow-home"\n' + MANAGED_END
    profile = [PROFILE_START.rstrip("\n"), "[permissions.ai-workflow-home.filesystem]",
               '":minimal" = "read"', f'{json.dumps(str(root), ensure_ascii=False)} = "read"']
    for path, level in sorted(rules.items()):
        profile.append(f'{json.dumps(path, ensure_ascii=False)} = "{level.lower()}"')
    profile.append(PROFILE_END.rstrip("\n"))
    # Place the default selector before user tables and the named table last so
    # user top-level keys and table contents keep their original TOML context.
    separator = "\n" if old and not old.endswith("\n") else ""
    managed = "\n".join(profile) + "\n"
    return (header + old + separator + managed).encode("utf-8"), header + managed


def render_ignore(original: bytes | None) -> bytes:
    old = original or b""
    rule = b"/.codex/config.toml"
    # Keep existing rules and ensure our rule is last in the root file.
    if old.splitlines() and old.splitlines()[-1] == rule:
        return old
    return old + (b"\n" if old and not old.endswith(b"\n") else b"") + rule + b"\n"


def plan(root: Path, requested: list[list[str]]) -> tuple[dict, dict, dict]:
    home = verify_identity(root)
    old = {path: read_target(root, path) for path in (AGENTS, DECISIONS, CONFIG, IGNORE)}
    if old[AGENTS] is None:
        raise SetupError("Home needs AGENTS.md with registered repository pointers")
    pointers = navigation(old[AGENTS].decode("utf-8"))
    if not pointers:
        raise SetupError("Home has no registered repository pointers")
    existing = decision_records(old[DECISIONS])
    explicit = {}
    for alias, level in requested:
        if alias not in pointers or alias in explicit or level not in LEVELS:
            raise SetupError("permission must name a unique registered alias and supported level")
        explicit[alias] = level

    records, descriptions, target_roots = [], [], set()
    lexical_rules, actual_read_roots, pointer_paths = {}, {}, {}
    # Determine decisions and lexical path overlaps before probing any Read checkout.
    for alias, (local_path, repository) in sorted(pointers.items()):
        if (not local_path.isprintable() or "://" in local_path
                or any(pattern.search(local_path) for pattern in SECRET_PATTERNS)):
            raise SetupError("invalid or credential-like Home pointer path")
        path_hash = digest(local_path.encode("utf-8"))
        prior = existing.get(alias, {})
        unchanged = (prior.get("repository") == repository
                     and prior.get("pointer_sha256") == path_hash)
        level = explicit.get(alias, prior["level"] if unchanged else "Deny")
        records.append({"alias": alias, "repository": repository, "level": level,
                        "pointer_sha256": path_hash})
        try:
            expanded = root / Path(local_path).expanduser()
        except RuntimeError:
            raise SetupError("Home pointer contains an unknown user home directory") from None
        pointer_paths[alias] = expanded
        lexical = Path(os.path.abspath(expanded))
        if lexical == root or lexical in root.parents or str(lexical) in lexical_rules:
            raise SetupError("pointer overlaps the Home or duplicates another checkout")
        lexical_rules[str(lexical)] = level
    denied_roots = [Path(path) for path, level in lexical_rules.items() if level == "Deny"]
    for read, level in lexical_rules.items():
        if level == "Read" and any(denied in Path(read).parents for denied in denied_roots):
            raise SetupError("Read target descends from a denied registered path")
    for record in records:
        alias, repository, level = (record[key] for key in ("alias", "repository", "level"))
        description = {"alias": alias, "repository": repository, "level": level,
                       "identityStatus": "not-checked"}
        if level == "Read":
            # This is the only branch that touches the target's filesystem or Git.
            target = pointer_paths[alias].resolve(strict=True)
            if target == root or target in root.parents or target in target_roots:
                raise SetupError("Read pointer refers to the Home, an ancestor or duplicate checkout")
            if any(denied == target or denied in target.parents for denied in denied_roots):
                raise SetupError("Read target resolves inside a denied registered path")
            verify_identity(target, repository)
            target_roots.add(target)
            actual_read_roots[str(target)] = "Read"
            description["identityStatus"] = "verified"
            description["verifiedRoot"] = str(target)
        descriptions.append(description)
    rules = {**actual_read_roots, **lexical_rules}
    mode = config_mode()
    ignored = git(root, "check-ignore", "--quiet", str(DECISIONS))
    if ignored.returncode != 1:
        raise SetupError("permission decisions must be trackable; check Git ignore rules")
    tracked = git(root, "ls-files", "--", str(CONFIG))
    if tracked.returncode:
        raise SetupError("cannot verify local Codex config tracking state")
    if tracked.stdout:
        raise SetupError("local Codex config is already tracked; resolve before setup")
    decisions = render_decisions(records)
    config, managed = render_config(old[CONFIG], root, rules, mode)
    validate_config(config)
    outputs = {IGNORE: render_ignore(old[IGNORE]), CONFIG: config, DECISIONS: decisions}
    changes = [{"path": str(path), "beforeSha256": digest(old[path]) if old[path] is not None else None,
                "afterSha256": digest(content)} for path, content in outputs.items()
               if old[path] != content]
    payload = {"home": home, "root": str(root), "repositories": descriptions,
               "navigationSha256": digest(old[AGENTS]), "changes": changes,
               "generated": {"permissionsToml": decisions.decode("utf-8"),
                             "codexManagedSections": managed,
                             "gitignoreRule": "/.codex/config.toml"},
               "limitations": LIMITATIONS + (["Installed Codex permission profiles could not be confirmed; "
                   "legacy read-only sandbox cannot enforce per-repository Deny reads."]
                   if mode == "read-only" else []), "configMode": mode,
               "configStatus": "requires-new-trusted-session"}
    # Bind current files even when no changes to them were needed.
    binding = {"preview": payload, "inputs": {
        str(path): digest(content) if content is not None else None
        for path, content in old.items()}}
    payload["planToken"] = digest(json.dumps(binding, sort_keys=True).encode("utf-8"))
    return payload, old, outputs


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


def apply(root: Path, old: dict, outputs: dict) -> None:
    written = []
    existing_dirs = {path.parent for path in outputs if (root / path.parent).exists()}
    try:
        for path, data in outputs.items():
            if read_target(root, AGENTS) != old[AGENTS] or read_target(root, path) != old[path]:
                raise SetupError("approved setup inputs changed during apply")
            if old[path] != data:
                atomic_write(root / path, data)
                written.append(path)
        if git(root, "check-ignore", "--quiet", str(DECISIONS)).returncode != 1:
            raise SetupError("permission decisions are ignored by Git")
        if git(root, "check-ignore", "--quiet", str(CONFIG)).returncode != 0:
            raise SetupError("local Codex config is not effectively ignored by Git")
        for path, data in outputs.items():
            if read_target(root, path) != data:
                raise SetupError("generated configuration failed verification")
        decision_records(read_target(root, DECISIONS))
        validate_config(read_target(root, CONFIG))
    except (SetupError, OSError, UnicodeError) as original:
        incomplete = []
        for path in reversed(written):
            try:
                if read_target(root, path) != outputs[path]:
                    incomplete.append(str(path))
                    continue
                if old[path] is None:
                    (root / path).unlink()
                else:
                    atomic_write(root / path, old[path])
            except (SetupError, OSError):
                incomplete.append(str(path))
        for parent in {path.parent for path in written} - existing_dirs:
            try:
                (root / parent).rmdir()
            except OSError:
                pass
        if incomplete:
            raise SetupError("setup failed; inspect preserved changes at " + ", ".join(incomplete)) from original
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--permission", nargs=2, action="append", metavar=("ALIAS", "LEVEL"), default=[])
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--plan-token")
    args = parser.parse_args()
    if args.apply != bool(args.plan_token):
        parser.error("--apply and --plan-token must be provided together")
    try:
        root = args.root.resolve(strict=True)
        preview, old, outputs = plan(root, args.permission)
        if args.apply:
            if not hmac.compare_digest(args.plan_token, preview["planToken"]):
                raise SetupError("approved plan does not match the current preview")
            apply(root, old, outputs)
        preview["status"] = "applied" if args.apply else "preview"
        print(json.dumps(preview, indent=2))
    except (SetupError, OSError, UnicodeError) as error:
        # Never dump raw remote output, config contents or credentials.
        raise SystemExit("Home permission setup failed: " + str(error)) from None


if __name__ == "__main__":
    main()
