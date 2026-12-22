#!/usr/bin/env python3
"""Read-only evidence planner for scoped pre-ticket file transfers."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import stat
import subprocess
import sys

sys.dont_write_bytecode = True

from ticket_workspace import WorkspaceError, absolute_path, checkout, exact_commit, git, git_text, overlaps, registered_worktrees, require


def digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def safe_path(root: Path, name: str) -> Path:
    require(isinstance(name, str) and bool(name), "invalid handoff path")
    relative = Path(name)
    require(not relative.is_absolute() and relative.as_posix() == name
            and ".." not in relative.parts and relative.parts
            and ".git" not in {part.casefold() for part in relative.parts}, "unsafe handoff path")
    target = root / relative
    require(target.resolve() == target, "symlink in handoff path")
    return target


def product_path(root: Path, path: str) -> Path:
    target = safe_path(root, path)
    parts = tuple(part.casefold() for part in Path(path).parts)
    require(parts[:2] not in ((".agents", "runs"), (".agents", "setup")),
            "runtime evidence cannot be transferred")
    return target


def tree_file(root: Path, head: str, path: str) -> tuple[str, bytes]:
    product_path(root, path)
    entry = git(root, "ls-tree", "-z", head, "--", f":(literal){path}")
    if not entry:
        return "000000", b""
    fields = entry.split(b"\t", 1)[0].split()
    require(fields[0] in (b"100644", b"100755") and fields[1] == b"blob",
            "handoff requires regular-file Git entries")
    return fields[0].decode(), git(root, "cat-file", "blob", fields[2].decode())


def live_file(root: Path, path: str) -> tuple[str, bytes]:
    target = product_path(root, path)
    if not target.exists():
        return "000000", b""
    mode = target.stat().st_mode
    require(stat.S_ISREG(mode), "handoff requires regular files")
    return ("100755" if mode & stat.S_IXUSR else "100644"), target.read_bytes()


def source_identity(root: Path, head: str) -> Path:
    exact_commit(root, head)
    branch = git_text(root, "symbolic-ref", "--short", "HEAD")
    common = checkout(root, branch, head, clean=False)
    require(root in registered_worktrees(root), "source is not a registered Git worktree")
    return common


def receipt_evidence(source: Path, path: str, token: str) -> tuple[str, dict]:
    require(path in {".agents/setup/receipt.json", ".agents/setup/home-permissions-receipt.json"}
            and isinstance(token, str) and bool(token.strip()),
            "setup handoff requires the exact receipt path and plan token")
    target = safe_path(source, path)
    require(target.is_file() and not git(source, "ls-files", "-z", "--", f":(literal){path}"),
            "setup receipt must remain a local untracked file")
    git(source, "check-ignore", "--", path)
    validator = Path(__file__).resolve().parents[2] / "setup-matt-pocock-skills/scripts/validate_setup_receipt.py"
    raw = target.read_bytes()
    result = subprocess.run([sys.executable, "-B", str(validator), str(source), "--receipt",
                             path, "--plan-token", token], capture_output=True)
    require(result.returncode == 0 and target.read_bytes() == raw,
            "setup receipt failed independent live validation")
    receipt = json.loads(raw)
    require(receipt.get("approvalAuthority") is False, "receipt cannot confer approval")
    mutations = {item["path"]: item for item in receipt["mutations"]}
    return digest(raw), mutations


def checked_file(source: Path, ticket: Path, source_head: str, ticket_head: str,
                 item: dict) -> dict:
    require(isinstance(item, dict) and set(item) == {"path", "beforeHash", "afterHash", "provenance"},
            "invalid handoff file evidence")
    path = item["path"]
    require(item["provenance"] in ("project knowledge", "setup/configuration"),
            "invalid handoff provenance")
    require(not git(source, "diff", "--cached", "--name-only", "-z", "--", f":(literal){path}"),
            "handoff scope contains staged source changes")
    before = tree_file(source, source_head, path)
    after = live_file(source, path)
    require(before != after and digest(before[1]) == item["beforeHash"]
            and digest(after[1]) == item["afterHash"], "source file or hash drift")
    require(not git(ticket, "log", "--full-history", "--format=%H",
                    f"{source_head}..{ticket_head}", "--", f":(literal){path}"),
            "handoff path changed in intervening ticket history")
    require(tree_file(ticket, ticket_head, path) == before and live_file(ticket, path) == before,
            "ticket file does not match the original source base")
    return {**item, "beforeMode": before[0], "afterMode": after[0]}


def plan(snapshot: dict) -> dict:
    fields = {"sourceRoot", "ticketRoot", "sourceHead", "ticketHead", "ownedPaths", "files",
              "receiptPath", "receiptPlanToken", "approvalReference"}
    require(isinstance(snapshot, dict) and set(snapshot) == fields, "invalid handoff snapshot")
    source, ticket = absolute_path(snapshot["sourceRoot"]), absolute_path(snapshot["ticketRoot"])
    require(not overlaps(source, ticket), "source and ticket worktrees must be isolated")
    common = source_identity(source, snapshot["sourceHead"])
    exact_commit(ticket, snapshot["ticketHead"])
    git(ticket, "merge-base", "--is-ancestor", snapshot["sourceHead"], snapshot["ticketHead"])
    require(checkout(ticket, git_text(ticket, "symbolic-ref", "--short", "HEAD"),
                     snapshot["ticketHead"]) == common, "different repository identity")
    require(ticket in registered_worktrees(source), "target is not a registered Git worktree")
    require(isinstance(snapshot["approvalReference"], str) and snapshot["approvalReference"].strip(),
            "missing approval reference")
    paths = snapshot["ownedPaths"]
    require(isinstance(paths, list) and paths and all(isinstance(p, str) for p in paths)
            and len(set(paths)) == len(paths), "invalid approved path scope")
    require(isinstance(snapshot["files"], list) and snapshot["files"], "missing handoff files")
    records = [checked_file(source, ticket, snapshot["sourceHead"], snapshot["ticketHead"], item)
               for item in snapshot["files"]]
    selected = [item["path"] for item in records]
    require(len(set(selected)) == len(selected) and set(selected) <= set(paths)
            and len({path.casefold() for path in selected}) == len(selected), "handoff scope mismatch")
    setup = {item["path"]: item for item in records if item["provenance"] == "setup/configuration"}
    checksum = None
    if setup:
        checksum, mutations = receipt_evidence(source, snapshot["receiptPath"], snapshot["receiptPlanToken"])
        require(set(setup) == set(mutations), "handoff must cover every receipt mutation")
        for path, item in setup.items():
            mutation = mutations[path]
            require(mutation["beforeHash"] == item["beforeHash"] and mutation["afterHash"] == item["afterHash"]
                    and mutation["existed"] == (item["beforeMode"] != "000000")
                    and item["afterMode"] == (item["beforeMode"] if item["beforeMode"] != "000000" else "100644"),
                    "receipt and transferred before/after evidence differ")
    else:
        require(snapshot["receiptPath"] is None and snapshot["receiptPlanToken"] is None,
                "unexpected receipt for knowledge-only handoff")
    return {**snapshot, "files": records, "receiptChecksum": checksum}


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: ticket_handoff.py <snapshot.json>")
    try:
        print(json.dumps(plan(json.loads(Path(sys.argv[1]).read_text()))))
    except (WorkspaceError, OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"Ticket handoff error: {error}") from error


if __name__ == "__main__":
    main()
