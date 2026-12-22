#!/usr/bin/env python3
"""Preview and persist one approved Changesets draft for AI Workflow."""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import subprocess

PRODUCT = "ai-workflow"
ORIGINS = {
    "https://github.com/pong1013/ai-workflow",
    "git@github.com:pong1013/ai-workflow",
    "ssh://git@github.com/pong1013/ai-workflow",
}
BUMP_TYPES = {"patch", "minor", "major"}
TEXT_FIELDS = ("summary", "compatibility", "migration", "actions")
SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,79}")


class DraftError(ValueError):
    pass


def sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def git(root: Path, *args: str) -> bytes:
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    if result.returncode:
        raise DraftError("Git could not verify the reviewed feature revision or repository")
    return result.stdout


def safe_file(root: Path, relative: str) -> Path:
    path = root / relative
    for part in (path, *path.parents):
        if part == root:
            break
        if part.is_symlink():
            raise DraftError(f"unsafe symlink in {relative}")
    return path


def json_file(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise DraftError(f"{path.name} must contain a JSON object")
    return value


def product_metadata(root: Path) -> tuple[dict, dict, dict]:
    if Path(os.fsdecode(git(root, "rev-parse", "--show-toplevel").rstrip(b"\n"))).resolve() != root:
        raise DraftError("select the exact AI Workflow product repository root")
    remotes = set(git(root, "remote", "get-url", "--all", "origin").decode().splitlines())
    if not remotes or any(url.rstrip("/").removesuffix(".git") not in ORIGINS for url in remotes):
        raise DraftError("Changesets drafting applies only to the AI Workflow product repository")
    package = json_file(safe_file(root, "package.json"))
    plugin = json_file(safe_file(root, ".codex-plugin/plugin.json"))
    config = json_file(safe_file(root, ".changeset/config.json"))
    if (
        package.get("name") != PRODUCT
        or plugin.get("name") != PRODUCT
        or package.get("private") is not True
        or not isinstance(package.get("version"), str)
        or not SEMVER.fullmatch(package["version"])
        or package["version"] != plugin.get("version")
    ):
        raise DraftError("product package and plugin identities or versions disagree")
    private = config.get("privatePackages")
    if config.get("commit") is not False or not isinstance(private, dict) or private.get("version") is not True or private.get("tag") is not False:
        raise DraftError("product Changesets config must enable private versioning without automatic commits or tags")
    return package, plugin, config


def evidence(root: Path, base: str, draft_file: Path) -> dict:
    if not SHA.fullmatch(base) or git(root, "rev-parse", "--verify", f"{base}^{{commit}}").decode().strip() != base:
        raise DraftError("--base must name an exact reviewed commit")
    git(root, "merge-base", "--is-ancestor", base, "HEAD")
    paths = [".", ":(exclude).changeset/**"]
    if draft_file.is_relative_to(root):
        paths.append(f":(exclude,literal){draft_file.relative_to(root).as_posix()}")
    diff = git(root, "diff", "--no-ext-diff", "--binary", base, "--", *paths)
    changed = git(root, "diff", "--name-only", "-z", base, "--", *paths)
    names = [os.fsdecode(name) for name in changed.split(b"\0") if name]
    untracked = git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", *paths)
    new_files = {}
    for name in (os.fsdecode(item) for item in untracked.split(b"\0") if item):
        path = root / name
        if path.is_symlink():
            new_files[name] = sha256(os.fsencode(os.readlink(path)))
        elif path.is_file():
            new_files[name] = sha256(safe_file(root, name).read_bytes())
        else:
            raise DraftError(f"cannot verify untracked feature file {name}")
    if not names and not new_files:
        raise DraftError("no observable feature changes relative to the reviewed base")
    return {
        "base": base,
        "head": git(root, "rev-parse", "HEAD").decode().strip(),
        "filesChanged": sorted(set(names) | set(new_files)),
        "diffHash": sha256(diff),
        "untrackedHashes": new_files,
    }


def parse_note(path: Path) -> dict:
    note = json_file(path)
    allowed = {"name", "feature", "breaking", "bump", *TEXT_FIELDS}
    if set(note) - allowed:
        raise DraftError("draft contains unknown fields")
    if not isinstance(note.get("name"), str) or not SLUG.fullmatch(note["name"]) or note["name"] in {"readme", "config"}:
        raise DraftError("name must be a unique lowercase alphanumeric/hyphen changeset slug")
    if any(type(note.get(key)) is not bool for key in ("feature", "breaking")):
        raise DraftError("feature and breaking require explicit true/false decisions")
    for key in TEXT_FIELDS:
        if not isinstance(note.get(key), str) or not note[key].strip():
            raise DraftError(f"{key} requires nonempty AI-drafted, human-reviewable text")
    if "bump" in note and (not isinstance(note["bump"], str) or note["bump"] not in BUMP_TYPES):
        raise DraftError("bump must be patch, minor or major")
    return note


def render(note: dict, bump: str) -> str:
    return (
        f'---\n"{PRODUCT}": {bump}\n---\n\n'
        f'{note["summary"].strip()}\n\n'
        f'## Compatibility\n\n{note["compatibility"].strip()}\n\n'
        f'## Breaking Changes\n\n{"Yes" if note["breaking"] else "None identified"}\n\n'
        f'## Migration\n\n{note["migration"].strip()}\n\n'
        f'## User actions\n\n{note["actions"].strip()}\n'
    )


def preview(root: Path, base: str, draft_file: Path) -> dict:
    package, plugin, config = product_metadata(root)
    note = parse_note(draft_file)
    recommendation = "major" if note["breaking"] else "minor" if note["feature"] else "patch"
    chosen = note.get("bump", recommendation)
    relative = f'.changeset/{note["name"]}.md'
    target = safe_file(root, relative)
    changeset = render(note, chosen)
    if target.exists() and (not target.is_file() or target.read_bytes() != changeset.encode()):
        raise DraftError("changeset name already exists with different contents")
    plan = {
        "repository": str(root),
        "currentVersion": package["version"],
        "recommendation": recommendation,
        "bump": chosen,
        "path": relative,
        "changeset": changeset,
        "featureEvidence": evidence(root, base, draft_file),
        "packageHash": sha256(json.dumps(package, sort_keys=True).encode()),
        "pluginHash": sha256(json.dumps(plugin, sort_keys=True).encode()),
        "configHash": sha256(json.dumps(config, sort_keys=True).encode()),
    }
    plan["filesChanged"] = plan["featureEvidence"]["filesChanged"]
    plan["planHash"] = "sha256:" + sha256(json.dumps(plan, sort_keys=True, ensure_ascii=False).encode())
    return plan


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    parser.add_argument("--base", required=True)
    parser.add_argument("--draft-file", required=True, type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--plan-hash")
    args = parser.parse_args()
    try:
        root = args.repository.resolve(strict=True)
        draft_file = args.draft_file.resolve(strict=True)
        plan = preview(root, args.base, draft_file)
        if args.apply:
            if not args.plan_hash or not hmac.compare_digest(plan["planHash"], args.plan_hash):
                raise DraftError("apply requires the exact approved plan hash; preview again after drift")
            target = safe_file(root, plan["path"])
            try:
                with target.open("xb") as stream:
                    stream.write(plan["changeset"].encode())
            except FileExistsError:
                if target.is_symlink() or not target.is_file() or target.read_bytes() != plan["changeset"].encode():
                    raise DraftError("changeset changed after preview; refusing overwrite") from None
            plan["status"] = "applied"
        else:
            if args.plan_hash:
                raise DraftError("--plan-hash requires --apply")
            plan["status"] = "preview"
        print(json.dumps(plan, ensure_ascii=False, indent=2))
    except (OSError, ValueError, TypeError) as error:
        raise SystemExit(f"Changeset drafting failed: {error}") from None


if __name__ == "__main__":
    main()
