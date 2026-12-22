#!/usr/bin/env python3
"""Review inactive Run checkpoints during an explicitly requested update."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

sys.dont_write_bytecode = True

from run_version import CONTROLLERS, check_binding, retained_package
from workflow_version import InstallationError, locations

INACTIVITY = timedelta(days=30)
TERMINAL_STATES = {"complete", "cancelled"}


def timestamp(value: object, now: datetime) -> datetime:
    if not isinstance(value, str) or "T" not in value:
        raise ValueError("missing or invalid UTC Run timestamp")
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if moment.tzinfo is None or moment.utcoffset() != timedelta(0) or moment > now:
        raise ValueError("invalid or future UTC Run timestamp")
    return moment


def safe_directory(path: Path) -> None:
    if not path.is_absolute() or path.resolve(strict=True) != path or not path.is_dir():
        raise ValueError("missing or unsafe checkpoint directory")


def checkpoint_directory(root: Path) -> Path | None:
    safe_directory(root)
    for directory in (root / ".agents", root / ".agents/runs"):
        if directory.is_symlink():
            raise ValueError("unsafe checkpoint directory")
        if not directory.exists():
            return None
        safe_directory(directory)
    return directory


def identity(metadata: os.stat_result) -> list[int]:
    return [metadata.st_dev, metadata.st_ino, metadata.st_mode, metadata.st_size,
            metadata.st_mtime_ns, metadata.st_ctime_ns, metadata.st_nlink]


def unique_object(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate checkpoint JSON field")
        result[key] = value
    return result


def snapshot(path: Path) -> tuple[dict, dict]:
    if (not path.is_absolute() or path.parent.name != "runs"
            or path.parent.parent.name != ".agents" or path.suffix != ".json"):
        raise ValueError("expected exact repository-local .agents/runs JSON checkpoint")
    safe_directory(path.parent)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise ValueError("unsafe checkpoint file")
        raw = stream.read()
        after = os.fstat(stream.fileno())
    if identity(before) != identity(after) or identity(after) != identity(path.lstat()):
        raise ValueError("checkpoint changed during read")
    run = json.loads(raw, object_pairs_hook=unique_object)
    if not isinstance(run, dict):
        raise ValueError("checkpoint is not a JSON object")
    return run, {"sha256": hashlib.sha256(raw).hexdigest(), "identity": identity(after)}


def repository_names(run: dict) -> list[str]:
    policies = run.get("projectPolicies")
    if not isinstance(policies, dict) or not policies:
        raise ValueError("unknown selected repository identities")
    for name, policy in policies.items():
        if (not isinstance(name, str) or not name.strip() or not isinstance(policy, dict)
                or not isinstance(policy.get("git"), dict) or policy["git"].get("repository") != name
                or not isinstance(policy.get("root"), str) or not Path(policy["root"]).is_absolute()):
            raise ValueError("unverified selected repository identities")
    return sorted(policies)


def assess(path: Path, run: dict, codex_home: Path, now: datetime) -> dict:
    row = {"checkpoint": str(path), "repositories": None, "workflowVersion": None,
           "controller": None, "state": None, "lastActivityAt": None, "status": "unknown"}
    try:
        row["repositories"] = repository_names(run)
        row["workflowVersion"] = check_binding(run.get("workflowVersion"))
        controller = run.get("controller")
        if controller not in CONTROLLERS:
            raise ValueError("unknown controller")
        row["controller"] = controller
        state = run.get("state")
        if state == "cancelled" and "inactiveRunReview" in run:
            reviewed = run["inactiveRunReview"]
            if (not isinstance(reviewed, dict)
                    or reviewed.get("choice") not in {"keep-paused", "cancel"}
                    or not isinstance(reviewed.get("approvalReference"), str)
                    or not reviewed["approvalReference"].strip()
                    or not isinstance(reviewed.get("planHash"), str)
                    or not re.fullmatch(r"[a-f0-9]{64}", reviewed["planHash"])):
                raise ValueError("unverified cancellation review evidence")
            timestamp(reviewed.get("reviewedAt"), now)
        # Historical terminal checkpoints may outlive an explicitly pruned
        # package. Existing packages and all other states still require proof.
        _, _, store = locations(codex_home)
        package_path = store / "versions" / row["workflowVersion"]["packageId"]
        if state in TERMINAL_STATES and not package_path.exists() and not package_path.is_symlink():
            row.update(state=state, status="terminal")
            return row
        package = retained_package(codex_home, row["workflowVersion"], controller)
        model_path = Path(package["skillsRoot"]) / controller / "references/state-machine.json"
        model = json.loads(model_path.read_bytes())
        state = run.get("state")
        if state not in set(model["states"]) | TERMINAL_STATES:
            raise ValueError("unknown Run state")
        row["state"] = state
        if state in TERMINAL_STATES | set(model.get("terminalStates", [])):
            row["status"] = "terminal"
            return row
        activity = timestamp(run.get("lastActivityAt"), now)
        row["lastActivityAt"] = activity.isoformat()
        reviewed = run.get("inactiveRunReview")
        if reviewed is not None:
            if not isinstance(reviewed, dict) or reviewed.get("choice") != "keep-paused":
                raise ValueError("unknown lifecycle review evidence")
            if (not isinstance(reviewed.get("approvalReference"), str)
                    or not reviewed["approvalReference"].strip()
                    or not isinstance(reviewed.get("planHash"), str)
                    or not re.fullmatch(r"[a-f0-9]{64}", reviewed["planHash"])):
                raise ValueError("unverified lifecycle review evidence")
            review_time = timestamp(reviewed.get("reviewedAt"), now)
            if now - review_time < INACTIVITY:
                row["status"] = "suppressed"
                return row
        row["status"] = "inactive" if now - activity > INACTIVITY else "within-window"
    except (InstallationError, OSError, ValueError, TypeError, KeyError):
        row["reason"] = "Checkpoint activity, identity or retained version is unknown or invalid; leave unchanged"
    return row


def inventory(roots: list[Path], codex_home: Path, now: datetime) -> dict:
    runs, unknown_roots = [], []
    for root in sorted(set(roots)):
        try:
            directory = checkpoint_directory(root)
            if directory is None:
                continue
            for path in sorted(directory.iterdir()):
                if path.suffix != ".json":
                    continue
                try:
                    run, evidence = snapshot(path)
                    row = assess(path, run, codex_home, now)
                    row["checkpointEvidence"] = evidence
                    runs.append(row)
                except (OSError, ValueError, TypeError):
                    runs.append({"checkpoint": str(path), "status": "unknown",
                                 "reason": "Unreadable or unsafe checkpoint; leave unchanged"})
        except (OSError, ValueError):
            unknown_roots.append(str(root))
    return {"runs": runs, "reminders": [row for row in runs if row["status"] == "inactive"],
            "unknowns": [row for row in runs if row["status"] == "unknown"],
            "unknownRoots": unknown_roots, "examinedCount": len(runs)}


def preview(path: Path, codex_home: Path, choice: str, now: datetime) -> tuple[dict, dict]:
    run, evidence = snapshot(path)
    row = assess(path, run, codex_home, now)
    if row["status"] != "inactive":
        raise ValueError("Run is not eligible for an inactivity decision")
    fields = ("checkpoint", "repositories", "workflowVersion", "controller", "state", "lastActivityAt")
    plan = {"choice": choice, "run": {key: row[key] for key in fields}, "checkpointEvidence": evidence}
    plan["planHash"] = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    return plan, run


def apply(path: Path, codex_home: Path, choice: str, now: datetime, plan_hash: str,
          approval_reference: str) -> dict:
    if not approval_reference.strip():
        raise ValueError("missing reference to explicit approval")
    safe_directory(path.parent)
    # Serialize lifecycle decisions for this directory without creating a lock
    # file. Older workflow controllers still require independent exclusivity.
    directory_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(directory_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return apply_locked(path, codex_home, choice, now, plan_hash, approval_reference)
    finally:
        os.close(directory_fd)


def apply_locked(path: Path, codex_home: Path, choice: str, now: datetime, plan_hash: str,
                 approval_reference: str) -> dict:
    plan, run = preview(path, codex_home, choice, now)
    if plan["planHash"] != plan_hash:
        raise ValueError("checkpoint or decision drift; obtain fresh approval")
    review = {"choice": choice, "reviewedAt": now.isoformat(), "approvalReference": approval_reference,
              "planHash": plan_hash, "previousState": run["state"]}
    prior = run.get("inactiveRunReview")
    if prior is not None:
        review["previousReview"] = prior
    run["inactiveRunReview"] = review
    if choice == "cancel":
        run["state"] = "cancelled"
    # Exclusive access must be established by the caller. Older retained
    # controllers do not participate in a new locking protocol.
    fd, name = tempfile.mkstemp(prefix=".run-review-", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "w") as stream:
            os.fchmod(stream.fileno(), stat.S_IMODE(plan["checkpointEvidence"]["identity"][2]))
            json.dump(run, stream, indent=2, ensure_ascii=False, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        _, observed = snapshot(path)
        if observed != plan["checkpointEvidence"]:
            raise ValueError("checkpoint changed before replacement; obtain fresh approval")
        os.replace(temporary, path)
        saved, _ = snapshot(path)
        if saved != run:
            raise ValueError("checkpoint read-back differs; inspect actual state before retrying")
    finally:
        temporary.unlink(missing_ok=True)
    return {"status": "applied", "checkpoint": str(path), "choice": choice,
            "state": run["state"], "workflowVersion": run["workflowVersion"], "planHash": plan_hash}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex-home", type=Path, required=True)
    commands = parser.add_subparsers(dest="operation", required=True)
    listing = commands.add_parser("inventory")
    listing.add_argument("--root", action="append", type=Path, required=True,
                         help="exact independently verified and authorized checkout or Home checkpoint root")
    decision = commands.add_parser("decision")
    decision.add_argument("--checkpoint", type=Path, required=True)
    decision.add_argument("--choice", choices=("keep-paused", "cancel"), required=True)
    decision.add_argument("--apply", action="store_true")
    decision.add_argument("--plan-hash")
    decision.add_argument("--approval-reference")
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    try:
        if args.operation == "inventory":
            result = inventory(args.root, args.codex_home, now)
        elif args.apply:
            if not args.plan_hash or not args.approval_reference:
                raise ValueError("explicit exact decision approval is required")
            result = apply(args.checkpoint, args.codex_home, args.choice, now,
                           args.plan_hash, args.approval_reference)
        else:
            result, _ = preview(args.checkpoint, args.codex_home, args.choice, now)
        print(json.dumps(result, sort_keys=True))
    except (InstallationError, OSError, ValueError, TypeError, KeyError) as error:
        raise SystemExit(f"Run inactivity review blocked: {error}") from None


if __name__ == "__main__":
    main()
