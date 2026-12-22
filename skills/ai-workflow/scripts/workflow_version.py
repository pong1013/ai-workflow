#!/usr/bin/env python3
"""Read-only installation planning and recoverable complete Workflow activation."""
from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import posixpath
import re
import shutil
import stat
import subprocess
import tempfile
import uuid
from urllib.parse import unquote

WORKFLOW_SKILLS = {
    "ai-workflow", "code-review", "domain-modeling", "fast-workflow",
    "grill-with-docs", "grilling", "implement", "implement-spec",
    "setup-home-repo-permissions", "setup-matt-pocock-skills", "tdd",
    "to-spec", "to-tickets", "update-ai-workflow",
}
KNOWN_SKILLS = WORKFLOW_SKILLS | {"ship-feature"}
PLUGIN = ".codex-plugin/plugin.json"
STORE = "workflow-versions"
SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
REQUIRED_RESOURCES = {
    "ai-workflow": [
        "references/harness.md", "references/state-machine.json",
        "scripts/resolve_feature.py", "scripts/ticket_workspace.py",
        "scripts/ticket_handoff.py", "scripts/ticket_conflict.py",
        "scripts/schedule_tickets.py", "scripts/retry_state.py",
        "scripts/draft_delivery.py", "scripts/feature_delivery.py",
        "scripts/permission_guard.py", "scripts/workflow_version.py",
        "scripts/run_version.py", "scripts/release_discovery.py",
        "scripts/project_migration.py", "scripts/home_migration.py",
        "references/version-lifecycle.md", "references/home-migration.md",
    ],
    "fast-workflow": ["references/state-machine.json", "scripts/permission_guard.py"],
    "update-ai-workflow": ["scripts/update_workflow.py"],
    "setup-matt-pocock-skills": [
        "scripts/configure_repository.py", "scripts/resolve_project.py",
        "scripts/validate_setup.py", "scripts/validate_setup_receipt.py",
        "scripts/setup_permissions_handoff.py",
    ],
    "setup-home-repo-permissions": [
        "scripts/setup_permissions.py", "scripts/check_permissions.py",
        "scripts/permissions_receipt.py", "scripts/runtime_grants.py",
        "scripts/runtime_permissions.py", "scripts/shared_policy.py",
    ],
}


class InstallationError(RuntimeError):
    """Installation was blocked or could not complete safely."""


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_bytes(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def git(root: Path, *args: str) -> bytes:
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    if result.returncode:
        raise InstallationError(f"Cannot establish reviewed Git source at {root}")
    return result.stdout


def regular_bytes(root: Path, relative: str) -> bytes:
    path = root / relative
    for parent in path.parents:
        if parent == root:
            break
        if parent.is_symlink():
            raise InstallationError(f"Package path crosses a symlink: {relative}")
    if path.is_symlink() or not path.is_file():
        raise InstallationError(f"Expected a regular package file: {relative}")
    return path.read_bytes()


def validate_resource_links(files: dict) -> None:
    link = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
    fenced = re.compile(r"^(```|~~~).*?^\1[ \t]*$", re.MULTILINE | re.DOTALL)
    for name, data in files.items():
        if not name.endswith(".md"):
            continue
        text = fenced.sub("", data.decode("utf-8"))
        for raw in link.findall(text):
            target = unquote(raw.split("#", 1)[0].strip().strip("<>"))
            if not target or target.startswith(("http://", "https://", "mailto:", "/")):
                continue
            resolved = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
            if resolved not in files and not any(
                    path.startswith(resolved + "/") for path in files):
                raise InstallationError(f"Missing relative Workflow resource: {name} -> {target}")


def source_package(source: Path, *, legacy: bool = False) -> tuple[dict, dict]:
    """Inventory the exact package bytes from a reviewed local Git revision."""
    root = source.resolve(strict=True)
    if Path(git(root, "rev-parse", "--show-toplevel").decode().strip()).resolve() != root:
        raise InstallationError("Source must be an exact Git checkout root")
    commit = git(root, "rev-parse", "HEAD").decode().strip()
    object_format = git(root, "rev-parse", "--show-object-format").decode().strip()
    records = git(root, "ls-tree", "-rz", "HEAD", "--", "skills/", PLUGIN)
    files = {}
    modes = {}
    for record in records.split(b"\0"):
        if not record:
            continue
        header, raw_name = record.split(b"\t", 1)
        mode, kind, oid = header.decode().split()
        name = raw_name.decode()
        if kind != "blob" or mode not in {"100644", "100755"}:
            raise InstallationError(f"Unsupported source package entry: {name}")
        data = regular_bytes(root, name)
        blob = hashlib.new(object_format, b"blob " + str(len(data)).encode() + b"\0" + data)
        if blob.hexdigest() != oid:
            raise InstallationError(f"Source no longer matches reviewed commit: {name}")
        files[name] = data
        modes[name] = mode
    if git(root, "status", "--porcelain", "--untracked-files=all", "--", "skills/", PLUGIN):
        raise InstallationError("Source package contains uncommitted or untracked changes")
    try:
        plugin = json.loads(files[PLUGIN])
        version = plugin["version"]
        if plugin["name"] != "ai-workflow" or not isinstance(version, str) or not version:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise InstallationError("Source has invalid or missing Workflow product metadata") from None
    if not legacy and not SEMVER.fullmatch(version):
        raise InstallationError("Workflow version must use strict semver")
    skills = {name.split("/")[1] for name in files if name.startswith("skills/")}
    if not skills or not skills <= KNOWN_SKILLS or (not legacy and
            (not WORKFLOW_SKILLS <= skills or "ship-feature" in skills)):
        raise InstallationError("Source does not contain one complete supported Workflow skill set")
    for skill in skills:
        declaration = files.get(f"skills/{skill}/SKILL.md")
        if not declaration:
            raise InstallationError(f"Missing Skill declaration: {skill}")
        frontmatter = declaration.decode("utf-8").split("---", 2)
        if (len(frontmatter) < 3 or frontmatter[0].strip() or
                not re.search(r"^name:\s*" + re.escape(skill) + r"\s*$", frontmatter[1], re.M) or
                not re.search(r"^description:\s*\S", frontmatter[1], re.M)):
            raise InstallationError(f"Invalid Skill declaration: {skill}")
    if not legacy:
        for skill in skills:
            metadata = f"skills/{skill}/agents/openai.yaml"
            if not files.get(metadata, b"").strip():
                raise InstallationError(f"Missing required Workflow agent metadata: {metadata}")
        validate_resource_links(files)
        for skill, resources in REQUIRED_RESOURCES.items():
            for relative in resources:
                if f"skills/{skill}/{relative}" not in files:
                    raise InstallationError(f"Missing required Workflow resource: {skill}/{relative}")
        # Newer Setup releases import policy discovery; older exact pinned
        # releases remain installable without that capability.
        setup_scripts = "skills/setup-matt-pocock-skills/scripts/"
        try:
            setup_validator = ast.parse(files[setup_scripts + "validate_setup.py"])
        except SyntaxError as error:
            raise InstallationError("Invalid Setup validator source") from error
        imports_discovery = any(
            (isinstance(node, ast.ImportFrom) and node.module == "discover_project_policy") or
            (isinstance(node, ast.Import) and any(
                alias.name == "discover_project_policy" for alias in node.names))
            for node in ast.walk(setup_validator)
        )
        if imports_discovery and setup_scripts + "discover_project_policy.py" not in files:
            raise InstallationError("Missing required Workflow resource: "
                                    "setup-matt-pocock-skills/scripts/discover_project_policy.py")
        for skill in ("ai-workflow", "fast-workflow"):
            try:
                model = json.loads(files[f"skills/{skill}/references/state-machine.json"])
                if "runVersionPolicy" in model and (
                    model["runVersionPolicy"].get("checkpointField") != "workflowVersion" or
                    "skills/ai-workflow/scripts/run_version.py" not in files
                ):
                    raise ValueError
                stages = model["stageSkills"]
                if not isinstance(stages, dict) or not stages or any(
                        not isinstance(stage, list) or not stage or
                        any(not isinstance(name, str) or name not in skills for name in stage)
                        for stage in stages.values()):
                    raise ValueError
            except (KeyError, TypeError, ValueError):
                raise InstallationError(f"Invalid state machine for {skill}") from None
    manifest = {
        "version": version, "sourceCommit": commit, "skills": sorted(skills),
        "files": {name: {"sha256": digest(data), "mode": modes[name]} for name, data in files.items()},
    }
    manifest["packageId"] = digest(json_bytes(manifest))
    return manifest, files


def ensure_directory(path: Path) -> None:
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise InstallationError(f"Unsafe installation directory: {path}")


def directory_inventory(path: Path) -> dict:
    ensure_directory(path)
    if not path.exists():
        return {}
    result = {}
    for base, dirs, files in os.walk(path, followlinks=False):
        for name in dirs + files:
            item = Path(base) / name
            if item.is_symlink():
                raise InstallationError(f"Managed Skill contains a symlink: {item}")
        for name in files:
            item = Path(base) / name
            if not item.is_file():
                raise InstallationError(f"Managed Skill contains an irregular file: {item}")
            mode = "100755" if item.stat().st_mode & stat.S_IXUSR else "100644"
            result[item.relative_to(path).as_posix()] = {
                "sha256": digest(item.read_bytes()), "mode": mode,
            }
    return result


def expected_skill(manifest: dict, skill: str) -> dict:
    prefix = f"skills/{skill}/"
    return {name[len(prefix):]: info for name, info in manifest["files"].items()
            if name.startswith(prefix)}


def read_manifest(path: Path) -> dict | None:
    if path.is_symlink():
        raise InstallationError(f"Unsafe manifest: {path}")
    if not path.exists():
        return None
    if not path.is_file():
        raise InstallationError(f"Invalid manifest: {path}")
    try:
        value = json.loads(path.read_text())
        identity = value["packageId"]
        payload = {key: val for key, val in value.items() if key != "packageId"}
        if identity != digest(json_bytes(payload)):
            raise ValueError
        if (not isinstance(value["skills"], list) or not set(value["skills"]) <= KNOWN_SKILLS
                or not isinstance(value["files"], dict)
                or not isinstance(value["version"], str)
                or not re.fullmatch(r"[a-f0-9]{40,64}", value["sourceCommit"])):
            raise ValueError
        for name, info in value["files"].items():
            parts = Path(name).parts
            if (not parts or ".." in parts or name.startswith("/") or
                    (name != PLUGIN and (len(parts) < 3 or parts[0] != "skills"
                     or parts[1] not in value["skills"])) or
                    info["mode"] not in {"100644", "100755"} or
                    not re.fullmatch(r"[a-f0-9]{64}", info["sha256"])):
                raise ValueError
    except (KeyError, TypeError, ValueError):
        raise InstallationError(f"Invalid Workflow installation manifest: {path}") from None
    return value


def locations(codex_home: Path) -> tuple[Path, Path, Path]:
    home = codex_home.resolve()
    skills, store = home / "skills", home / STORE
    for path in (home, skills, store, store / "versions", store / "backups"):
        ensure_directory(path)
    return home, skills, store


def occupied_skills(skills_dir: Path) -> dict:
    inventory = {}
    for name in sorted(KNOWN_SKILLS):
        path = skills_dir / name
        if path.exists() or path.is_symlink():
            if path.is_symlink() or not path.is_dir():
                inventory[name] = None
            else:
                try:
                    inventory[name] = directory_inventory(path)
                except InstallationError:
                    inventory[name] = None
    return inventory


def verify_package(root: Path, manifest: dict) -> None:
    actual = directory_inventory(root)
    expected = dict(manifest["files"])
    expected["manifest.json"] = {
        "sha256": digest(json_bytes(manifest)), "mode": "100644",
    }
    if actual != expected:
        raise InstallationError(f"Complete package verification failed: {root}")


def verify_live(skills: Path, manifest: dict) -> None:
    inventory = occupied_skills(skills)
    wanted = {name: expected_skill(manifest, name) for name in manifest["skills"]}
    if inventory != wanted:
        raise InstallationError("Active Workflow Skill bytes do not match one complete version")


def manifest_result(manifest: dict) -> dict:
    return {key: manifest[key] for key in ("version", "sourceCommit", "packageId", "skills")}


def installation_status(codex_home: Path) -> dict:
    _, skills, store = locations(codex_home)
    if (store / "install.lock").exists():
        return {"status": "interrupted-or-busy"}
    current = read_manifest(store / "current.json")
    occupied = occupied_skills(skills)
    if not current:
        return {"status": "unmanaged" if occupied else "absent", "skills": sorted(occupied)}
    status = "active"
    try:
        verify_package(store / "versions" / current["packageId"], current)
        verify_live(skills, current)
    except InstallationError:
        status = "drifted"
    return {"status": status, **manifest_result(current)}


def preview_install(source: Path, codex_home: Path, legacy_source: Path | None = None,
                    *, rollback: bool = False) -> dict:
    home, skills, store = locations(codex_home)
    source = source.resolve()
    for candidate in (source, legacy_source.resolve() if legacy_source else source):
        if home == candidate or home in candidate.parents or candidate in home.parents:
            raise InstallationError("Workflow source and installation home must be separate")
    # A previously supported release may predate the current resource layout.
    # Verify its own complete source inventory. An existing retained package
    # must agree in full; a missing one may be materialized from that source.
    incoming, _ = source_package(source, legacy=rollback)
    current = read_manifest(store / "current.json")
    if rollback:
        if current is None or legacy_source:
            raise InstallationError("Rollback requires a managed active installation")
        package = store / "versions" / incoming["packageId"]
        ensure_directory(package)
        retained_available = package.exists()
        if retained_available:
            if read_manifest(package / "manifest.json") != incoming:
                raise InstallationError("Retained rollback package conflicts with the reviewed release; repair it before activation")
            verify_package(package, incoming)
    legacy, _ = source_package(legacy_source, legacy=True) if legacy_source else (None, None)
    occupied = occupied_skills(skills)
    prior = current or legacy
    conflicts = []
    if current and legacy:
        raise InstallationError("Legacy source is only used to establish previously unmanaged provenance")
    if current:
        try:
            verify_package(store / "versions" / current["packageId"], current)
            verify_live(skills, current)
        except InstallationError as error:
            conflicts.append(str(error))
    for skill, files in occupied.items():
        if (files is None or not prior or skill not in prior["skills"]
                or files != expected_skill(prior, skill)):
            conflicts.append(f"Unrecognized or customized Workflow Skill: {skill}")
    preview = {
        "status": "blocked" if conflicts else "ready",
        "source": str(source), "codexHome": str(home),
        "legacySource": str(legacy_source.resolve()) if legacy_source else None,
        "incoming": manifest_result(incoming),
        "previous": manifest_result(prior) if prior else None,
        "installed": occupied, "conflicts": conflicts,
    }
    if rollback:
        preview["rollbackPackage"] = str(package)
        preview["retainedPackageAvailable"] = retained_available
    preview["planHash"] = digest(json_bytes(preview))
    return preview


def materialize_package(store: Path, manifest: dict, files: dict) -> Path:
    destination = store / "versions" / manifest["packageId"]
    if destination.exists() or destination.is_symlink():
        verify_package(destination, manifest)
        return destination
    stage = Path(tempfile.mkdtemp(prefix="package-", dir=store / "versions"))
    try:
        for name, data in files.items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            path.chmod(0o755 if manifest["files"][name]["mode"] == "100755" else 0o644)
        (stage / "manifest.json").write_bytes(json_bytes(manifest))
        verify_package(stage, manifest)
        os.replace(stage, destination)
        return destination
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def apply_install(source: Path, codex_home: Path, plan_hash: str,
                  legacy_source: Path | None = None, *, rollback: bool = False) -> dict:
    initial = preview_install(source, codex_home, legacy_source, rollback=rollback)
    if initial["status"] != "ready" or initial["planHash"] != plan_hash:
        raise InstallationError("Installation preview is blocked or approval no longer matches")
    _, skills, store = locations(codex_home)
    store.mkdir(parents=True, exist_ok=True)
    lock = store / "install.lock"
    try:
        lock.mkdir()
    except FileExistsError:
        raise InstallationError("An installation is busy or interrupted; inspect the retained lock") from None
    keep_lock = False
    try:
        preview = preview_install(source, codex_home, legacy_source, rollback=rollback)
        if preview != initial:
            raise InstallationError("Installation inputs changed after approval")
        incoming, files = source_package(source, legacy=rollback)
        if manifest_result(incoming) != preview["incoming"]:
            raise InstallationError("Reviewed package changed during preparation")
        for path in (store / "versions", store / "backups", skills):
            path.mkdir(parents=True, exist_ok=True)
        if rollback and preview["retainedPackageAvailable"]:
            package = Path(preview["rollbackPackage"])
            verify_package(package, incoming)
        else:
            package = materialize_package(store, incoming, files)
        current = read_manifest(store / "current.json")
        if legacy_source:
            legacy, legacy_files = source_package(legacy_source, legacy=True)
            if manifest_result(legacy) != preview["previous"]:
                raise InstallationError("Reviewed legacy package changed during preparation")
            materialize_package(store, legacy, legacy_files)
        if current and current == incoming:
            verify_live(skills, incoming)
            return {"status": "activated", **manifest_result(incoming), "restartRequired": False}
        stage = Path(tempfile.mkdtemp(prefix="activation-", dir=store))
        backup = store / "backups" / uuid.uuid4().hex
        backup.mkdir()
        moved = []
        promoted = []
        try:
            shutil.copytree(package / "skills", stage / "skills")
            if directory_inventory(stage / "skills") != {
                name[len("skills/"):]: info for name, info in incoming["files"].items()
                if name.startswith("skills/")
            }:
                raise InstallationError("Staged Workflow activation failed verification")
            (backup / "previous.json").write_bytes(json_bytes({
                "previous": preview["previous"], "installed": preview["installed"],
            }))
            if current:
                (backup / "current.json").write_bytes(json_bytes(current))
            if (occupied_skills(skills) != preview["installed"] or
                    read_manifest(store / "current.json") != current):
                raise InstallationError("Installed Workflow changed before backup")
            for name in preview["installed"]:
                os.replace(skills / name, backup / name)
                moved.append(name)
            for name in moved:
                if directory_inventory(backup / name) != preview["installed"][name]:
                    raise InstallationError(f"Backup verification failed: {name}")
            if occupied_skills(skills):
                raise InstallationError("A Workflow destination appeared before activation")
            for name in incoming["skills"]:
                if (skills / name).exists() or (skills / name).is_symlink():
                    raise InstallationError(f"Workflow destination appeared: {name}")
                os.replace(stage / "skills" / name, skills / name)
                promoted.append(name)
            verify_live(skills, incoming)
            next_manifest = stage / "current.json"
            next_manifest.write_bytes(json_bytes(incoming))
            os.replace(next_manifest, store / "current.json")
        except KeyboardInterrupt as error:
            keep_lock = True
            raise InstallationError(
                f"Activation interrupted. Preserve {backup}, {stage}, and the lock for recovery"
            ) from error
        except (OSError, InstallationError) as error:
            try:
                for name in reversed(promoted):
                    # Restore only the directories this attempt actually activated.
                    os.replace(skills / name, stage / "skills" / name)
                for name in reversed(moved):
                    if (skills / name).exists() or (skills / name).is_symlink():
                        raise InstallationError(f"Cannot safely restore occupied path {skills / name}")
                    os.replace(backup / name, skills / name)
                if occupied_skills(skills) != preview["installed"]:
                    raise InstallationError("Restored Workflow state does not match approved baseline")
            except (OSError, InstallationError) as restore_error:
                keep_lock = True
                raise InstallationError(
                    f"Activation failed and restoration is incomplete. Preserve {backup} and {stage}; "
                    f"repair required: {restore_error}") from error
            raise InstallationError(f"Activation failed; prior Workflow restored: {error}") from error
        finally:
            if not keep_lock and stage.exists():
                shutil.rmtree(stage)
        return {"status": "activated", **manifest_result(incoming), "restartRequired": True,
                "backup": str(backup)}
    finally:
        if not keep_lock:
            lock.rmdir()
