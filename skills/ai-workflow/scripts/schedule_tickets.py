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


def read_ticket(item):
    if not isinstance(item, dict):
        raise ValueError("ticket must be an object")
    repository = item.get("repository")
    if not isinstance(repository, str) or not REPOSITORY.fullmatch(repository):
        raise ValueError("ticket repository must identify owner/name")
    ownership = item.get("ownership")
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
    if type(item.get("workspaceReady")) is not bool:
        raise ValueError("ticket requires explicit workspace readiness")
    return {
        "id": identifier(item.get("id")),
        "repository": repository.casefold(),
        "blockers": identities(item.get("blockers")),
        "claims": claims[0] | claims[1],
        "workspaceReady": item["workspaceReady"],
    }


def conflict(left, right):
    return left["repository"] == right["repository"] and overlaps(left["claims"], right["claims"])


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
