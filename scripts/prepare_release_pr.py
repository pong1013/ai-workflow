#!/usr/bin/env python3
"""Prepare the product's version files in a disposable Changesets job checkout."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess

from changeset_release import DraftError, PRODUCT, json_file, product_metadata, safe_file

STABLE_VERSION = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")


def version_parts(value: str) -> tuple[int, int, int]:
    if not isinstance(value, str) or not STABLE_VERSION.fullmatch(value):
        raise DraftError("release preparation requires a stable SemVer version")
    return tuple(map(int, value.split(".")))


def lock_root(lock: dict, package: dict) -> dict:
    packages = lock.get("packages")
    entry = packages.get("") if isinstance(packages, dict) else None
    if (
        not isinstance(entry, dict)
        or lock.get("name") != PRODUCT
        or entry.get("name") != PRODUCT
        or lock.get("version") != package["version"]
        or entry.get("version") != package["version"]
        or entry.get("devDependencies") != package.get("devDependencies")
    ):
        raise DraftError("package-lock root identity, version, or dependencies disagree")
    return entry


def pending_changesets(root: Path) -> list[Path]:
    directory = safe_file(root, ".changeset")
    paths = sorted(path for path in directory.glob("*.md") if path.name != "README.md")
    for path in paths:
        if not safe_file(root, path.relative_to(root).as_posix()).is_file():
            raise DraftError(f"invalid pending Changeset: {path.name}")
    return paths


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def prepare(root: Path) -> dict:
    # The exact same repository/product/config identity checks used by the
    # approved drafting helper apply to automated release preparation.
    package, plugin, config = product_metadata(root)
    if config.get("baseBranch") != "main":
        raise DraftError("release preparation requires Changesets baseBranch main")
    previous = package["version"]
    old = version_parts(previous)
    lock_path = safe_file(root, "package-lock.json")
    plugin_path = safe_file(root, ".codex-plugin/plugin.json")
    lock = json_file(lock_path)
    lock_root(lock, package)
    pending = pending_changesets(root)
    if not pending:
        return {"status": "nothing-to-release", "previousVersion": previous, "version": previous}

    # In CI npm ci installs exactly the pinned Changesets dependency. Never
    # invoke npx, which can fetch a different executable at runtime.
    cli = root / "node_modules/.bin/changeset"
    try:
        subprocess.run([str(cli), "version"], cwd=root, check=True, capture_output=True)
    except (OSError, subprocess.CalledProcessError):
        raise DraftError("Changesets version command failed; release PR preparation stopped") from None

    changed = json_file(safe_file(root, "package.json"))
    version = changed.get("version")
    expected_versions = {(old[0] + 1, 0, 0), (old[0], old[1] + 1, 0), (old[0], old[1], old[2] + 1)}
    if version_parts(version) not in expected_versions:
        raise DraftError("Changesets did not produce a valid next stable product version")
    if {k: v for k, v in changed.items() if k != "version"} != {k: v for k, v in package.items() if k != "version"}:
        raise DraftError("Changesets unexpectedly changed non-version product package metadata")
    if pending_changesets(root):
        raise DraftError("Changesets did not consume all pending release notes")
    changelog = safe_file(root, "CHANGELOG.md")
    if not changelog.is_file() or not re.search(
        rf"^##\s+{re.escape(version)}\s*$", changelog.read_text(encoding="utf-8"), re.MULTILINE,
    ):
        raise DraftError("Changesets did not produce the new release changelog heading")

    # Changesets owns package versioning and changelog aggregation. Keep the
    # same version in the private package lock and the Codex Plugin metadata.
    current_lock = json_file(lock_path)
    # Some Changesets versions leave the lock untouched, others may have
    # already updated the root version. Reject dependency or other drift.
    expected_lock = json.loads(json.dumps(lock))
    expected_lock["version"] = version
    expected_lock["packages"][""]["version"] = version
    if current_lock not in (lock, expected_lock):
        raise DraftError("Changesets unexpectedly changed dependency lock metadata")
    if json_file(plugin_path) != plugin:
        raise DraftError("Plugin metadata changed unexpectedly during version preparation")
    plugin["version"] = version
    if current_lock != expected_lock:
        write_json(lock_path, expected_lock)
    write_json(plugin_path, plugin)
    return {"status": "prepared", "previousVersion": previous, "version": version}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("product_root", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(prepare(args.product_root.resolve()), ensure_ascii=False))
    except (DraftError, OSError, ValueError) as error:
        raise SystemExit(f"Release preparation failed: {error}") from None


if __name__ == "__main__":
    main()
