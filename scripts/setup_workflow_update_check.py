#!/usr/bin/env python3
"""Preview and explicitly install the advisory user-level release-check hook."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import stat
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/ai-workflow/scripts"))
from workflow_version import InstallationError, installation_status


def read_file(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"Unsafe hook configuration path: {path}")
    return path.read_bytes() if path.exists() else None


def runtime_command(home, allow_network):
    helper = home / "skills/ai-workflow/scripts/release_discovery.py"
    if helper.is_symlink() or not helper.is_file():
        raise ValueError("Complete managed Workflow with release discovery must be installed first")
    argv = [sys.executable, "-B", str(helper), "--session-start", "--codex-home", str(home)]
    if allow_network:
        argv.append("--allow-network")
    return " ".join(shlex.quote(part) for part in argv)


def managed_hook(entry, home):
    """Recognize only the exact generated hook regardless of its interpreter."""
    helper = str(home / "skills/ai-workflow/scripts/release_discovery.py")
    arguments = ["-B", helper, "--session-start", "--codex-home", str(home)]
    hooks = entry.get("hooks", [])
    if not isinstance(hooks, list):
        raise ValueError("Invalid existing SessionStart hook configuration")
    for hook in hooks:
        if not isinstance(hook, dict):
            raise ValueError("Invalid existing SessionStart hook configuration")
        command = hook.get("command")
        if not isinstance(command, str):
            continue
        recognizable = helper in command or shlex.quote(helper) in command
        try:
            argv = shlex.split(command)
        except ValueError:
            if recognizable:
                raise ValueError("Ambiguous Workflow release-check hook requires explicit reconciliation") from None
            continue
        if helper not in argv and not recognizable:
            continue
        if (entry == {"hooks": [{"type": "command", "command": command}]}
                and argv and argv[0]
                and argv[1:] in (arguments, arguments + ["--allow-network"])):
            return True
        raise ValueError("Ambiguous Workflow release-check hook requires explicit reconciliation")
    return False


def inspect_config(home):
    # A user-level hooks file must not silently override existing inline hooks.
    raw = read_file(home / "config.toml")
    if raw is None:
        return None
    try:
        import tomllib as parser
    except ImportError:
        try:
            import tomli as parser
        except ImportError:
            from pip._vendor import tomli as parser
    if "hooks" in parser.loads(raw.decode("utf-8")):
        raise ValueError("Existing inline Codex hooks require explicit reconciliation")
    return hashlib.sha256(raw).hexdigest()


def preview(home, allow_network):
    home = home.resolve()
    status = installation_status(home)
    if status["status"] != "active":
        raise ValueError("An active verified Workflow installation is required")
    config_hash = inspect_config(home)
    path = home / "hooks.json"
    before = read_file(path)
    value = json.loads(before) if before else {"hooks": {}}
    hooks = value["hooks"]
    entries = hooks.setdefault("SessionStart", [])
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        raise ValueError("Invalid existing SessionStart hook configuration")
    command = runtime_command(home, allow_network)
    entry = {"hooks": [{"type": "command", "command": command}]}
    existing = [item for item in entries if managed_hook(item, home)]
    if len(existing) > 1:
        raise ValueError("Duplicate Workflow release-check hooks require explicit reconciliation")
    if existing != [entry]:
        if existing:
            entries[entries.index(existing[0])] = entry
        else:
            entries.append(entry)
        after = (json.dumps(value, indent=2) + "\n").encode()
    else:
        after = before
    plan = {"path": str(path), "packageId": status["packageId"], "allowNetwork": allow_network,
            "configHash": config_hash,
            "beforeHash": hashlib.sha256(before).hexdigest() if before is not None else None,
            "afterHash": hashlib.sha256(after).hexdigest(), "command": command,
            "changed": before != after}
    plan["planHash"] = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    return plan, before, after


def apply(home, allow_network, plan_hash):
    plan, before, after = preview(home, allow_network)
    if plan["planHash"] != plan_hash:
        raise ValueError("Hook setup changed since approval; preview again")
    if not plan["changed"]:
        return plan
    path = Path(plan["path"])
    fd, temporary = tempfile.mkstemp(prefix=".workflow-hooks-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            if path.exists():
                os.fchmod(stream.fileno(), stat.S_IMODE(path.stat().st_mode))
            stream.write(after)
            stream.flush()
            os.fsync(stream.fileno())
        current, original, _ = preview(home, allow_network)
        if current["planHash"] != plan_hash or original != before:
            raise ValueError("Hook setup changed since approval; preview again")
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex-home", type=Path, required=True)
    parser.add_argument("--allow-network", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--plan-hash")
    args = parser.parse_args()
    if args.apply != bool(args.plan_hash):
        parser.error("--apply requires --plan-hash")
    try:
        result = (apply(args.codex_home, args.allow_network, args.plan_hash) if args.apply
                  else preview(args.codex_home, args.allow_network)[0])
        print(json.dumps(result, indent=2))
    except (InstallationError, OSError, ValueError, TypeError, KeyError, ImportError) as error:
        raise SystemExit(f"Workflow hook setup blocked: {error}") from None


if __name__ == "__main__":
    main()
