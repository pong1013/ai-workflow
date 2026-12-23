"""Decide whether independently validated complete verification can be reused."""
import argparse
import json
from pathlib import Path
import re

IDENTITY = {"runId", "repository", "scope", "command"}
HASHES = {"inputsHash", "environmentHash"}
FIELDS = {"current", "evidence", "trusted", "release", "changesetOnly"}


def matches(current, evidence):
    if not isinstance(current, dict) or set(current) != IDENTITY | HASHES:
        return False
    if any(not isinstance(v, str) or not v.strip() for v in current.values()):
        return False
    if not all(re.fullmatch(r"sha256:[0-9a-f]{64}", current[key]) for key in HASHES):
        return False
    return (isinstance(evidence, dict) and evidence.get("complete") is True
            and evidence == dict(current, outcome="pass", complete=True))


def decide(snapshot):
    if not isinstance(snapshot, dict) or snapshot.get("release") is not False:
        return "full"
    preview = snapshot.get("changesetOnly") is True
    if (set(snapshot) == FIELDS and snapshot["trusted"] is True
            and isinstance(snapshot["changesetOnly"], bool)
            and matches(snapshot["current"], snapshot["evidence"])):
        return "preview" if preview else "reuse"
    return "full-and-preview" if preview else "full"


def unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("duplicate snapshot field")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.snapshot.read_bytes(), object_pairs_hook=unique_fields)
    except (ValueError, OSError, RecursionError):
        data = None
    print(json.dumps({"action": decide(data)}))


if __name__ == "__main__":
    main()
