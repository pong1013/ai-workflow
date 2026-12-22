#!/usr/bin/env python3
"""Preview and apply one explicitly reviewed Project Contract retirement."""
from __future__ import annotations

import argparse
import difflib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
SKILLS = Path(__file__).resolve().parents[2]
SETUP = SKILLS / "setup-matt-pocock-skills" / "scripts"
sys.path.insert(0, str(SETUP))

from configure_repository import (
    CONTRACT_PATH, SECRET_PATTERNS, SetupError, atomic_write, canonical_json,
    ensure_safe_target, git_remote_urls, gitignore_ignores_receipt, migrate_github_tracker,
    navigation, print_diff, read_contract,
    read_text_exact, sha256_text, split_instructions,
)
from discover_project_policy import discover
from validate_setup import REQUIRED_BLOCK_PARTS, validate_tracker_block

AGENTS = Path("AGENTS.md")
TRACKER = Path("docs/agents/issue-tracker.md")
CLAUDE = Path("CLAUDE.md")
# These are structural fields of the original generated format, not custom policy.
CONTRACT_STRUCTURE = {
    "# Project Contract", "## Verification", "- Status: complete",
    "## Knowledge", "## Work artifacts", "## Workspace", "## Delivery",
}


def read_text(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise SetupError(f"missing or unsafe reviewed file: {path}")
    text = read_text_exact(path)
    if any(pattern.search(text) for pattern in SECRET_PATTERNS):
        raise SetupError(f"credential-like content in {path.name}; review locally")
    return text


def git(root: Path, *args: str) -> str:
    process = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if process.returncode:
        raise SetupError(f"cannot inspect Git {args[0]} evidence")
    return process.stdout


def validate_setup(root: Path, remote: str | None) -> None:
    argv = [sys.executable, "-B", str(SETUP / "validate_setup.py"), str(root), "--require-contract"]
    if remote:
        argv.extend(["--require-github", "--remote-name", remote])
    result = subprocess.run(argv, capture_output=True, text=True)
    if result.returncode:
        raise SetupError(result.stdout.strip() or "repository Setup validation failed")


class DeferredMigration(SetupError):
    """Incomplete or live Run dependencies prevent an incompatible migration."""


def run_snapshot(root: Path, homes: list[Path], dependency_review: str | None, repository: str | None) -> dict:
    try:
        return inspect_run_dependencies(root, homes, dependency_review, repository)
    except (OSError, RuntimeError) as error:
        raise DeferredMigration("Run dependency evidence is unavailable; migration deferred") from error


def inspect_run_dependencies(root: Path, homes: list[Path], dependency_review: str | None, repository: str | None) -> dict:
    if not dependency_review or not dependency_review.strip():
        raise DeferredMigration("review active and paused Runs, including external Home checkpoints; unknown dependencies defer migration")
    try:
        listed = git(root, "worktree", "list", "--porcelain", "-z")
    except SetupError as error:
        raise DeferredMigration("cannot establish linked Git worktrees") from error
    worktrees = {Path(line.removeprefix("worktree ")).resolve()
                 for line in listed.split("\0") if line.startswith("worktree ")}
    if root not in worktrees:
        raise DeferredMigration("cannot establish linked Git worktrees")
    sources = worktrees | {home.resolve(strict=True) for home in homes}
    snapshot = {"review": dependency_review, "roots": sorted(map(str, sources)), "files": {}}
    for location in sorted(sources):
        if not location.is_dir():
            raise DeferredMigration(f"unavailable Run checkpoint root: {location}")
        directory = location / ".agents/runs"
        if directory.is_symlink() or directory.parent.is_symlink():
            raise DeferredMigration("unsafe Run checkpoint directory; migration deferred")
        if not directory.exists():
            continue
        if not directory.is_dir():
            raise DeferredMigration("invalid Run checkpoint directory")
        for checkpoint in sorted(path for path in directory.iterdir() if path.name.endswith(".json")):
            if checkpoint.is_symlink() or not checkpoint.is_file():
                raise DeferredMigration("unsafe Run checkpoint; migration deferred")
            raw = checkpoint.read_bytes()
            try:
                run = json.loads(raw)
            except ValueError:
                raise DeferredMigration("unknown Run dependency; migration deferred") from None
            if not isinstance(run, dict):
                raise DeferredMigration("unknown Run dependency; migration deferred")
            snapshot["files"][str(checkpoint)] = sha256_text(raw.hex())
            if run.get("state") in {"complete", "cancelled"}:
                continue
            # Every live linked-worktree Run may depend on the current policy.
            # External Home checkpoints explicitly bind their selected roots.
            policies = run.get("projectPolicies")
            if location not in worktrees and isinstance(policies, dict) and policies:
                known = all(isinstance(key, str) and isinstance(policy, dict)
                            and isinstance(policy.get("root"), str) and Path(policy["root"]).is_absolute()
                            and str(Path(os.path.abspath(policy["root"]))) == policy["root"]
                            and isinstance(policy.get("git"), dict) and policy["git"].get("repository") == key
                            for key, policy in policies.items())
                if (known and repository and repository.casefold() not in {key.casefold() for key in policies}
                        and not worktrees.intersection(Path(policy["root"]) for policy in policies.values())):
                    continue
            raise DeferredMigration(f"live or unresolved Run dependency at {checkpoint}; migration deferred")
    return snapshot


def required_reviews(before: dict[Path, str], after: dict[Path, str | None]) -> dict[str, str]:
    needed = {}
    for path, text in before.items():
        old = text.splitlines()
        new = (after[path] or "").splitlines()
        for tag, first, last, _, _ in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
            if tag == "equal":
                continue
            for index in range(first, last):
                line = old[index]
                if not line.strip() or (path == CONTRACT_PATH and line in CONTRACT_STRUCTURE):
                    continue
                needed[f"{path.as_posix()}:{index + 1}"] = line
    return needed


def validate_reviews(review: object, needed: dict[str, str], projected: dict[Path, str | None]) -> dict:
    if not isinstance(review, dict) or set(review) != set(needed):
        missing = sorted(set(needed) - set(review)) if isinstance(review, dict) else sorted(needed)
        raise SetupError(f"review must account for every retired or rewritten instruction; missing: {missing}")
    evidence = {}
    for key, record in review.items():
        if not isinstance(record, dict) or set(record) != {"original", "target", "excerpt", "reason"}:
            raise SetupError(f"invalid reviewed disposition for {key}")
        if any(not isinstance(value, str) or not value.strip() for value in record.values()):
            raise SetupError(f"empty reviewed disposition for {key}")
        if record["original"] != needed[key]:
            raise SetupError(f"reviewed original line changed: {key}")
        target = Path(record["target"])
        if target in (AGENTS, TRACKER):
            content = projected[target]
        elif (target.parts[:1] in (("ai-workflow",), ("fast-workflow",))
              and target.suffix == ".md" and ".." not in target.parts):
            ensure_safe_target(SKILLS, SKILLS / target)
            content = read_text(SKILLS / target)
            evidence[str(target)] = sha256_text(content)
        else:
            raise SetupError(f"unrecognized policy destination for {key}")
        if not content or record["excerpt"] not in content:
            raise SetupError(f"reviewed replacement evidence is absent: {key}")
    return evidence


def build_plan(args) -> dict | None:
    root = args.repository.resolve(strict=True)
    if Path(git(root, "rev-parse", "--show-toplevel").strip()).resolve() != root:
        raise SetupError("migration requires the exact Git worktree root")
    for path in (AGENTS, CLAUDE, CONTRACT_PATH, TRACKER):
        ensure_safe_target(root, root / path)
    old_policy = discover(root)
    if not old_policy["legacyContract"]:
        validate_setup(root, old_policy["git"].get("remote"))
        return None
    if not args.agents_file or not args.review_file:
        raise SetupError("migration requires the exact reviewed AGENTS.md and instruction dispositions")
    original = {path: read_text(root / path) if (root / path).exists() else ""
                for path in (AGENTS, TRACKER, CONTRACT_PATH)}
    read_contract(root / CONTRACT_PATH)
    proposed = {AGENTS: read_text(args.agents_file),
                TRACKER: read_text(args.tracker_file) if args.tracker_file else original[TRACKER],
                CONTRACT_PATH: None}
    _, old_block = split_instructions(original[AGENTS])
    _, new_block = split_instructions(proposed[AGENTS])
    claude = read_text(root / CLAUDE) if (root / CLAUDE).exists() else ""
    _, claude_block = split_instructions(claude)
    if not new_block or (old_block or claude_block) != new_block or (claude_block and claude_block != new_block):
        raise SetupError("preserve the existing compatible tracker/domain managed block in AGENTS.md")
    if any(part not in new_block for part in REQUIRED_BLOCK_PARTS):
        raise SetupError("managed tracker/domain block is incomplete")
    if navigation(original[AGENTS]) != navigation(proposed[AGENTS]):
        raise SetupError("migration may not change Home navigation")
    if str(CONTRACT_PATH) in proposed[AGENTS] or str(CONTRACT_PATH) in claude:
        raise SetupError("resolve stale Contract references in instruction files before retirement")
    new_policy = discover(root, projected={root / path: text for path, text in proposed.items()})
    if (new_policy["legacyContract"] or new_policy["completeVerification"] != old_policy["completeVerification"]
            or not set(old_policy["focusedVerification"]) <= set(new_policy["focusedVerification"])
            or new_policy["git"] != old_policy["git"]):
        raise SetupError("project policy would change verification scope or repository identity")
    review_text = read_text(args.review_file)
    review = json.loads(review_text)
    retired = required_reviews(original, proposed)
    global_evidence = validate_reviews(review, retired, proposed)
    # Tracker identity outside GitHub must also be stable when reviewing a tracker rewrite.
    def identity(text):
        return [line for line in text.splitlines()
                if line.startswith(("# Issue tracker:", "- **Repository:**", "- **Configured from remote:**", "- **Root:**"))]
    if identity(original[TRACKER]) != identity(proposed[TRACKER]):
        raise SetupError("migration must preserve tracker identity")
    repository = old_policy["git"].get("repository")
    if repository:
        errors = []
        summary = f"Specifications and tickets are tracked in `{repository}` GitHub Issues. See `docs/agents/issue-tracker.md`."
        validate_tracker_block("AGENTS.md", new_block, "GitHub", summary, errors)
        if migrate_github_tracker(proposed[TRACKER]) != proposed[TRACKER]:
            errors.append("review the obsolete generated tracker conventions before migration")
        if errors:
            raise SetupError("; ".join(errors))
    ignore = read_text(root / ".gitignore")
    if not gitignore_ignores_receipt(ignore, root):
        raise SetupError("repair existing Setup receipt ignore coverage before migration")
    dependencies = run_snapshot(root, args.run_root, args.dependency_review, repository)
    remote = old_policy["git"].get("remote")
    urls = git_remote_urls(root, remote) if remote else ()
    payload = {
        "repository": str(root), "commonGitDirectory": git(root, "rev-parse", "--git-common-dir").strip(),
        "head": git(root, "rev-parse", "HEAD").strip(),
        "status": sha256_text(git(root, "status", "--porcelain=v1")),
        "remoteHashes": [sha256_text(url) for url in urls],
        "before": {str(path): {"hash": sha256_text(text), "exists": (root / path).exists(),
                               "mode": stat.S_IMODE((root / path).stat().st_mode) if (root / path).exists() else None}
                   for path, text in original.items()},
        "after": {str(path): sha256_text(text) if text is not None else None for path, text in proposed.items()},
        "oldPolicy": old_policy, "newPolicy": new_policy, "reviews": review,
        "globalEvidence": global_evidence, "dependencies": dependencies,
        "gitignore": sha256_text(ignore),
    }
    return {"root": root, "original": original, "proposed": proposed, "payload": payload,
            "token": sha256_text(canonical_json(payload)), "remote": remote, "repository": repository}


def migration_backup_directory(root: Path, codex_home: Path | None = None) -> Path:
    """Retain reviewed migrations outside the checkout and package retention store."""
    home = (codex_home or Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex")))).resolve()
    destination = home / "workflow-versions" / "migration-backups"
    if root == destination or root in destination.parents:
        raise SetupError("migration backups must be outside the repository")
    for directory in (home, destination.parent, destination):
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            raise SetupError(f"unsafe migration backup directory: {directory}")
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="migration-", dir=destination))


def apply(args, plan: dict, *, recheck_authority=None) -> None:
    root = plan["root"]
    original, proposed = plan["original"], plan["proposed"]
    if not args.confirmed or args.plan_token != plan["token"]:
        raise SetupError("apply requires the exact approved migration plan token and explicit confirmation")
    if recheck_authority is not None:
        recheck_authority()
    # Recompute even after the preview-time dependency and policy inspection.
    fresh = build_plan(args)
    if not fresh or fresh["token"] != plan["token"]:
        raise SetupError("migration evidence changed; preview and approve again")
    names = [path for path in proposed if proposed[path] != original[path]]
    def baseline(path):
        ensure_safe_target(root, root / path)
        approved = plan["payload"]["before"][str(path)]
        current_mode = stat.S_IMODE((root / path).stat().st_mode) if (root / path).exists() else None
        current = (root / path).read_bytes() if current_mode is not None else None
        expected = original[path].encode("utf-8") if approved["exists"] else None
        if current != expected or current_mode != approved["mode"]:
            raise SetupError(f"{path} changed since preview; preview again")
        return current, current_mode

    originals, modes = {}, {}
    for path in names:
        originals[path], modes[path] = baseline(path)
    backup = migration_backup_directory(root)
    records = []
    for index, path in enumerate(names):
        record = {"destination": str(path), "before": plan["payload"]["before"][str(path)],
                  "afterHash": plan["payload"]["after"][str(path)], "original": None, "proposed": None}
        if originals[path] is not None:
            record["original"] = f"{index}.original"
            (backup / record["original"]).write_bytes(originals[path])
        if proposed[path] is not None:
            record["proposed"] = f"{index}.proposed"
            (backup / record["proposed"]).write_bytes(proposed[path].encode("utf-8"))
        records.append(record)
    (backup / "manifest.json").write_text(json.dumps({
        "repositoryRoot": str(root), "planToken": plan["token"], "files": records,
        "plan": plan["payload"],
    }, indent=2), encoding="utf-8")
    print(f"Recovery backup: {backup}", flush=True)
    touched = []
    try:
        if recheck_authority is not None:
            recheck_authority()
        fresh = build_plan(args)
        if not fresh or fresh["token"] != plan["token"]:
            raise SetupError("migration evidence changed after backup; preview again")
        for path in names:
            if proposed[path] is None:
                continue
            if recheck_authority is not None:
                recheck_authority()
            baseline(path)
            atomic_write(root / path, proposed[path].encode("utf-8"))
            touched.append(path)
        # Prove the AGENTS-only result before removing the existing Contract.
        if discover(root, projected={root / CONTRACT_PATH: None}) != plan["payload"]["newPolicy"]:
            raise SetupError("written AGENTS-only policy differs from the reviewed policy")
        if run_snapshot(root, args.run_root, args.dependency_review, plan["repository"]) != plan["payload"]["dependencies"]:
            raise SetupError("Run evidence changed during migration; preview again")
        if recheck_authority is not None:
            recheck_authority()
        baseline(CONTRACT_PATH)
        (root / CONTRACT_PATH).unlink()
        touched.append(CONTRACT_PATH)
        validate_setup(root, plan["remote"])
        if discover(root) != plan["payload"]["newPolicy"]:
            raise SetupError("migrated policy drifted")
        completed = {"planToken": plan["token"], "manifestHash": sha256_text((backup / "manifest.json").read_text(encoding="utf-8")),
                     "afterModes": {str(path): stat.S_IMODE((root / path).stat().st_mode)
                                    if (root / path).exists() else None for path in proposed}}
        atomic_write(backup / "completed.json", canonical_json(completed).encode("utf-8"))
    except (Exception, KeyboardInterrupt) as error:
        failures = []
        for path in reversed(touched):
            try:
                ensure_safe_target(root, root / path)
                current = (root / path).read_bytes() if (root / path).exists() else None
                expected = proposed[path].encode("utf-8") if proposed[path] is not None else None
                if current != expected:
                    raise SetupError(f"{path} changed during recovery; preserve the backup for reconciliation")
                if originals[path] is None:
                    (root / path).unlink(missing_ok=True)
                else:
                    atomic_write(root / path, originals[path])
                    (root / path).chmod(modes[path])
            except (Exception, KeyboardInterrupt) as restore_error:
                failures.append(f"{path}: {restore_error}")
        if failures:
            raise SetupError(f"migration failed; restoration incomplete; recover from {backup}: {failures}") from error
        shutil.rmtree(backup)
        raise SetupError(f"migration failed; original files restored: {error}") from error
    print(f"Completed migration backup retained: {backup}", flush=True)


def print_preview(plan: dict) -> None:
    for path, proposed in plan["proposed"].items():
        print_diff(plan["root"] / path, plan["original"][path], proposed or "", plan["root"])
    print(json.dumps({"review": plan["payload"]["reviews"],
                      "oldPolicy": plan["payload"]["oldPolicy"],
                      "newPolicy": plan["payload"]["newPolicy"],
                      "dependencies": plan["payload"]["dependencies"]}, indent=2, ensure_ascii=False))
    print(f'Migration plan token: {plan["token"]}')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    parser.add_argument("--agents-file", type=Path)
    parser.add_argument("--tracker-file", type=Path)
    parser.add_argument("--review-file", type=Path)
    parser.add_argument("--run-root", action="append", type=Path, default=[])
    parser.add_argument("--dependency-review", help="reference to current reviewed inventory of all relevant Runs")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirmed", action="store_true")
    parser.add_argument("--plan-token")
    args = parser.parse_args()
    try:
        plan = build_plan(args)
        if plan is None:
            print("Compatible AGENTS-only setup; no migration required.")
            return
        if args.apply:
            apply(args, plan)
            print("Migration applied and shared Setup validated.")
        else:
            print_preview(plan)
    except (SetupError, OSError, ValueError) as error:
        raise SystemExit(f"Project migration blocked: {error}") from None


if __name__ == "__main__":
    main()
