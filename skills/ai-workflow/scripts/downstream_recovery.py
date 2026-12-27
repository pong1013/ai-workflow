"""Reconcile a pinned migration batch with observed effects and its attempt ledger."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True

from downstream_delivery import evaluate, atomic_write, check, content_hash, read_target, git
from run_version import PINS, binding_for, repository_bindings, retained_package
from workflow_version import json_bytes, locations, read_manifest, verify_live
from downstream_plan import require, required_text, unique_keys

MAX_REPAIRS = 3


def restore(launch, row, step, write):
    """Restore only verified, unstaged migration files. Keep committed candidates."""
    root = Path(row["root"])
    key, name = row["selector"], row["repository"]
    if step["action"] == "create-branch":
        return dict(repository=name, action="retained")
    if step["action"] not in ("apply", "verify", "stage"):
        return dict(repository=name, action="restore-review", reason="preserve staged or committed candidate")
    require(not git(root, "diff", "--cached", "--name-only"), "staged recovery needs review")
    pending = []
    for change in row["changes"]:
        path = Path(change["path"])
        original = None if change["beforeHash"] is None else git(root, "show", row["tip"] + ":" + str(path))
        actual = content_hash(read_target(root, path))
        require(content_hash(original) == change["beforeHash"]
                and actual in (change["beforeHash"], change["afterHash"]), "unverified original or candidate")
        if actual != change["beforeHash"]:
            pending.append((path, original, actual))
    if pending and not write:
        return dict(repository=name, action="restore", paths=[str(item[0]) for item in pending])
    if pending:
        guard = check(Path(launch["root"]), key, "write", require_setup=False)
        require(not guard["operationBlocked"] and guard["route"] == row["route"], "write denied")
        for path, original, expected in pending:
            require(content_hash(read_target(root, path)) == expected, "modified during restoration")
            if original is None:
                (root / path).unlink()
            else:
                atomic_write(root / path, original)
                if git(root, "ls-tree", row["tip"], "--", str(path)).startswith(b"100755 "):
                    (root / path).chmod(0o700)
    require(not git(root, "status", "--porcelain", "--untracked-files=all")
            and git(root, "rev-parse", "refs/heads/" + row["base"]).decode().strip() == row["tip"],
            "prior state not restored")
    return dict(repository=name, action="return-to-base", argv=["git", "switch", row["base"]])


def recover(approved, observations, history, pin, restore_files=None):
    attempts = history["attempts"]
    rows = approved["batch"]["repositories"]
    require(history["planHash"] == pin and isinstance(attempts, dict)
            and attempts.keys() <= {r["selector"] for r in rows}, "unrelated attempt history")
    require(restore_files is None or restore_files in attempts, "unknown restoration selector")
    recovery = dict(observations)
    failed_tests = set()
    for row in rows:
        selector = row["selector"]
        records = attempts.get(selector, [])
        require(isinstance(records, list) and len(records) <= MAX_REPAIRS + 1, "invalid retry history")
        for index, record in enumerate(records):
            require(type(record["attempt"]) is int and record["attempt"] == index
                    and record["outcome"] == "failed" and type(record["repairable"]) is bool
                    and (index == 0 or records[index - 1]["repairable"])
                    and required_text(record, "evidence"), "missing failure evidence")
        live = observations.get(selector, {})
        receipt = live.get("verification") or {}
        if (records and receipt.get("outcome") == "fail" and receipt.get("planHash") == pin
                and receipt.get("repository") == row["repository"] and receipt.get("command") == row["verification"]
                and isinstance(receipt.get("evidence"), str) and receipt["evidence"].strip()):
            # Only re-enter the local test step. Never manufacture a passing receipt.
            recovery[selector] = dict(live, verification=None)
            failed_tests.add(selector)
    report = evaluate(approved, recovery, pin)
    results = report["repositories"]
    for row in rows:
        key = row["selector"]
        step, records = results[key], attempts.get(key, [])
        if not records or step["action"] in ("complete", "blocked", "paused", "rollback-pr", "retained"):
            continue
        if step["action"] == "failed-checks" and records[-1]["evidence"] != step["evidence"]:
            results[key] = dict(repository=row["repository"], action="blocked", reason="CI evidence drift")
        elif key in failed_tests and step["action"] != "verify":
            results[key] = dict(repository=row["repository"], action="blocked", reason="verification drift")
        elif len(records) <= MAX_REPAIRS and records[-1]["repairable"]:
            if step["action"] == "failed-checks":
                step = dict(step, action="rerun-failed",
                            argv=["gh", "run", "rerun", str(step["run"]), "--repo", row["repository"], "--failed"])
            results[key] = dict(repository=step["repository"], action="repair" if key in failed_tests else "retry",
                                attempt=len(records), step=step)
        else:
            results[key] = restore(approved["batch"]["launch"], row, step, key == restore_files)
    return report


def save_bindings(home, approved, report):
    """Update only successful or restored targets under the installer lock."""
    require(str(home.resolve(strict=True)) == approved["batch"]["codexHome"], "unapproved USER home")
    home, skills, store = locations(home)
    activation = approved["batch"]["activation"]
    lock = store / "install.lock"
    lock.mkdir()
    try:
        current = read_manifest(store / "current.json")
        require(current and binding_for(current) == activation["active"], "activation drift")
        verify_live(skills, current)
        retained_package(home, activation["active"], "ai-workflow")
        retained_package(home, activation["previous"], "ai-workflow")
        pins = repository_bindings(store)
        updated = pins.copy()
        for row in approved["batch"]["repositories"]:
            result = report["repositories"][row["selector"]]
            if result["action"] not in ("complete", "retained"):
                continue
            name = row["repository"].casefold()
            previous = row["previousVersion"]
            require(pins.get(name, previous) == previous, "repository binding drift")
            if result["action"] == "complete":
                updated.pop(name, None)
            else:
                retained_package(home, previous, "ai-workflow")
                updated[name] = previous
        if pins != updated:
            atomic_write(store / PINS, json_bytes(updated))
        require(repository_bindings(store) == updated, "unverified repository bindings")
    finally:
        lock.rmdir()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("approved", "observations", "history"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--plan-hash", required=True)
    parser.add_argument("--restore-files")
    parser.add_argument("--save-bindings", type=Path)
    args = parser.parse_args()
    os.environ["GIT_OPTIONAL_LOCKS"] = "0"
    try:
        inputs = [json.loads(path.read_bytes(), object_pairs_hook=unique_keys)
                  for path in (args.approved, args.observations, args.history)]
        report = recover(*inputs, args.plan_hash, args.restore_files)
        if args.save_bindings:
            save_bindings(args.save_bindings, inputs[0], report)
        print(json.dumps(report, sort_keys=True))
    except (KeyError, TypeError, ValueError, RuntimeError, OSError, AttributeError) as error:
        raise SystemExit(f"Downstream recovery blocked: {error}") from None
