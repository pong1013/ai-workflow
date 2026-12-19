"""Plan dependency-ready ticket worker pairs from a verified controller snapshot."""

import argparse
import json
from pathlib import Path, PurePosixPath
import re
import unicodedata


REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
WORKERS = ("implementation", "quality")


def identifier(value):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError("ticket identity must be a nonempty canonical string")
    return value


def identities(value):
    if not isinstance(value, list):
        raise ValueError("ticket identities must be a list")
    result = {identifier(item) for item in value}
    if len(result) != len(value):
        raise ValueError("duplicate ticket identity")
    return result


def claim(value):
    if (
        not isinstance(value, str) or not value or "\\" in value
        or any(ord(char) < 32 for char in value)
        or any(part in ("", ".", "..") for part in value.split("/"))
    ):
        raise ValueError("ownership requires canonical repository-relative paths")
    return unicodedata.normalize("NFC", PurePosixPath(value).as_posix()).casefold()


def overlaps(left, right):
    return any(
        a == b or a.startswith(b + "/") or b.startswith(a + "/")
        for a in left for b in right
    )


def repository_name(value):
    if not isinstance(value, str) or not REPOSITORY.fullmatch(value):
        raise ValueError("ticket repository must identify owner/name")
    return value.casefold()


def repo_claims(ownership):
    if not isinstance(ownership, dict) or set(ownership) != set(WORKERS):
        raise ValueError("ticket requires implementation and quality ownership")
    claims = []
    for worker in WORKERS:
        paths = ownership[worker]
        if not isinstance(paths, list):
            raise ValueError("worker ownership must be a path list")
        claims.append({claim(path) for path in paths})
    if overlaps(*claims):
        raise ValueError("implementation and quality ownership overlap")
    return claims[0] | claims[1]


def read_ticket(item):
    if not isinstance(item, dict):
        raise ValueError("ticket must be an object")
    if "ownershipByRepository" in item:
        if "repository" in item or "ownership" in item:
            raise ValueError("mixed single- and multi-repository ownership forms")
        ownership = item["ownershipByRepository"]
        if not isinstance(ownership, dict) or not ownership:
            raise ValueError("ticket requires per-repository ownership")
        claims = {}
        for key, roles in ownership.items():
            repository = repository_name(key)
            if repository in claims:
                raise ValueError("duplicate repository ownership")
            claims[repository] = repo_claims(roles)
    else:
        repository = repository_name(item.get("repository"))
        claims = {repository: repo_claims(item.get("ownership"))}
    if type(item.get("workspaceReady")) is not bool:
        raise ValueError("ticket requires explicit workspace readiness")
    return {
        "id": identifier(item.get("id")),
        "blockers": identities(item.get("blockers")),
        "claims": claims,
        "workspaceReady": item["workspaceReady"],
    }


def conflict(left, right):
    return any(
        overlaps(left["claims"][repo], right["claims"][repo])
        for repo in left["claims"].keys() & right["claims"].keys()
    )


def schedule(snapshot):
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("tickets"), list):
        raise ValueError("scheduler requires an approved-order ticket list")
    tickets = [read_ticket(item) for item in snapshot["tickets"]]
    by_id = {item["id"]: item for item in tickets}
    if len(by_id) != len(tickets):
        raise ValueError("duplicate ticket identity")
    known = set(by_id)
    if any(item["blockers"] - known for item in tickets):
        raise ValueError("graph has unknown blockers")

    visited = set()
    while visited != known:
        ready = {key for key in known - visited if by_id[key]["blockers"] <= visited}
        if not ready:
            raise ValueError("cyclic ticket dependency graph")
        visited.update(ready)

    completed = identities(snapshot.get("completed"))
    active = identities(snapshot.get("active"))
    if (completed | active) - known or completed & active:
        raise ValueError("inconsistent active/completed ticket identities")
    if any(by_id[key]["blockers"] - completed for key in completed | active):
        raise ValueError("active/completed ticket has an uncompleted blocker")
    held = []
    for key in sorted(active):
        ticket = by_id[key]
        if not ticket["workspaceReady"] or any(conflict(ticket, prior) for prior in held):
            raise ValueError("active tickets have unsafe workspace or overlapping ownership")
        held.append(ticket)
    slots = snapshot.get("availableSlots")
    if type(slots) is not int or slots < 0:
        raise ValueError("availableSlots must be a nonnegative observed free-agent count")

    dispatch, waiting = [], {}
    for ticket in tickets:
        key = ticket["id"]
        if key in completed or key in active:
            continue
        if ticket["blockers"] - completed:
            waiting[key] = "dependencies"
        elif not ticket["workspaceReady"]:
            waiting[key] = "workspace"
        elif any(conflict(ticket, prior) for prior in held):
            waiting[key] = "ownership-conflict"
        elif slots < len(WORKERS):
            waiting[key] = "capacity"
        else:
            dispatch.append(key)
            held.append(ticket)
            slots -= len(WORKERS)
    return {"dispatch": dispatch, "waiting": waiting, "remainingSlots": slots}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(schedule(json.loads(args.plan.read_text(encoding="utf-8")))))
    except (OSError, ValueError, TypeError) as error:
        raise SystemExit(f"scheduler snapshot invalid: {error}")
