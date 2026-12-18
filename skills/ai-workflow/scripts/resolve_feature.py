#!/usr/bin/env python3
"""Resolve a Full Workflow's selected projects and route issue scopes, read-only."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "setup-matt-pocock-skills/scripts"))
from resolve_project import identity, resolve, navigation, SetupError


ISSUE = re.compile(r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#([1-9][0-9]*)")


def select_projects(root: Path, targets: list[str], include_home: bool) -> dict:
    root = root.resolve(strict=True)
    source = {"root": str(root), "repository": identity(root)}
    agents = root / "AGENTS.md"
    pointers = navigation(agents.read_text(encoding="utf-8")) if agents.exists() else {}
    if not pointers:
        if targets or include_home:
            raise SetupError("standalone repository has no Home Repo target pointers")
        return {"mode": "standalone", "launch": source, "projects": [source]}
    if not targets and not include_home:
        raise SetupError("Home Repo requires explicit selected targets")
    if len(targets) != len(set(targets)):
        raise SetupError("duplicate target alias")
    projects = [source] if include_home else []
    for alias in targets:
        target = resolve(root, alias)
        projects.append({"root": target["root"], "repository": target["repository"]})
    if len({project["root"] for project in projects}) != len(projects):
        raise SetupError("selected projects share a checkout")
    if len({project["repository"].casefold() for project in projects}) != len(projects):
        raise SetupError("selected projects share a GitHub repository")
    return {"mode": "home", "launch": source, "projects": projects}


def distinct_strings(values, label):
    if not isinstance(values, list) or not all(
        isinstance(value, str) and value and value == value.strip() and value.isprintable()
        for value in values
    ):
        raise ValueError(f"{label} must be a list of canonical nonempty strings")
    if len(set(values)) != len(values):
        raise ValueError(f"duplicate {label}")
    return values


def route_plan(selection, plan):
    if not isinstance(plan, dict) or not isinstance(plan.get("tickets"), list):
        raise ValueError("route plan requires a ticket list")
    selected = {p["repository"].casefold(): p["repository"] for p in selection["projects"]}
    issued = set()

    def scope(values, allowed):
        names = distinct_strings(values, "repository scope")
        keys = [name.casefold() for name in names]
        if not keys or len(set(keys)) != len(keys) or set(keys) - allowed:
            raise ValueError("repository scope is empty, duplicated or outside selected scope")
        return [selected[name] for name in keys]

    def destination(repositories):
        return repositories[0] if len(repositories) == 1 else selection["launch"]["repository"]

    def bind_issue(raw, repository):
        if not isinstance(raw, str) or not (match := ISSUE.fullmatch(raw)):
            raise ValueError("published issue requires full owner/repository#number")
        if match[1].casefold() != repository.casefold():
            raise ValueError("published issue has wrong repository for scope")
        key = (match[1].casefold(), match[2])
        if key in issued:
            raise ValueError("duplicate published issue identity")
        issued.add(key)
        return f"{repository}#{match[2]}"

    spec_scope = scope(plan.get("specRepositories"), set(selected))
    spec_repo = destination(spec_scope)
    specification = {"repository": spec_repo, "repositories": spec_scope}
    if "specificationIssue" in plan:
        specification["issue"] = bind_issue(plan["specificationIssue"], spec_repo)

    tickets = []
    for item in plan["tickets"]:
        if not isinstance(item, dict):
            raise ValueError("ticket must be an object")
        ticket_id = distinct_strings([item.get("id")], "ticket id")[0]
        repositories = scope(item.get("repositories"), {name.casefold() for name in spec_scope})
        repository = destination(repositories)
        row = {
            "id": ticket_id, "repository": repository, "repositories": repositories,
            "blockers": distinct_strings(item.get("blockers"), "blocker"),
        }
        if "issue" in item:
            row["issue"] = bind_issue(item["issue"], repository)
        tickets.append(row)
    by_id = {ticket["id"]: ticket for ticket in tickets}
    if len(by_id) != len(tickets):
        raise ValueError("duplicate ticket draft id")
    known = set(by_id)
    if any(set(ticket["blockers"]) - known for ticket in tickets):
        raise ValueError("unknown blocker")
    visited = set()
    while visited != known:
        ready = {key for key in known - visited if set(by_id[key]["blockers"]) <= visited}
        if not ready:
            raise ValueError("cyclic ticket dependency graph")
        visited.update(ready)
    for ticket in tickets:
        blockers = [by_id[key] for key in ticket["blockers"]]
        if all("issue" in blocker for blocker in blockers):
            ticket["issueBlockers"] = [blocker["issue"] for blocker in blockers]
    return {**selection, "specification": specification, "tickets": tickets}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--target", action="append", default=[])
    parser.add_argument("--include-home", action="store_true")
    parser.add_argument("--plan", type=Path)
    args = parser.parse_args()
    try:
        result = select_projects(args.root, args.target, args.include_home)
        if args.plan:
            result = route_plan(result, json.loads(args.plan.read_text(encoding="utf-8")))
        print(json.dumps(result))
    except (SetupError, OSError, ValueError, RuntimeError) as error:
        raise SystemExit(f"Feature resolution failed: {error}") from error
