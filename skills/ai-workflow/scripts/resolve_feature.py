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
from resolve_project import identity, resolve_from_home, navigation_for, selector_parts, SetupError
from discover_project_policy import discover


ISSUE = re.compile(r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#([1-9][0-9]*)")


def validate_route_identities(source: dict, routes: list[dict]) -> None:
    """Reject selected chains that disagree on a Home's identity, path or ancestry."""
    identities = {source["repository"].casefold(): (source["root"], ())}
    roots = {source["root"]: source["repository"].casefold()}
    for selected in routes:
        ancestry = []
        for hop in selected["route"]:
            target = hop["target"]
            repository, root = target["repository"].casefold(), target["root"]
            ancestry.append((hop["home"]["repository"].casefold(), hop["alias"]))
            signature = (root, tuple(ancestry))
            if repository in identities and identities[repository] != signature:
                raise SetupError("selected routes disagree on repository checkout or ancestry")
            if root in roots and roots[root] != repository:
                raise SetupError("selected routes disagree on checkout identity")
            identities[repository] = signature
            roots[root] = repository


def project_policies(source: dict, routes: list[dict]) -> dict[str, dict]:
    """Collect read-only policy evidence for exactly the verified route identities."""
    identities = {source["repository"]: source["root"]}
    for selected in routes:
        for hop in selected["route"]:
            target = hop["target"]
            identities[target["repository"]] = target["root"]
    policies = {}
    for repository, root in identities.items():
        evidence = discover(Path(root))
        if evidence.get("git", {}).get("repository") != repository:
            raise SetupError(f"project policy identity changed for {repository}")
        policies[repository] = {"root": root, **evidence}
    return policies


def select_projects(root: Path, targets: list[str], include_home: bool) -> dict:
    root = root.resolve(strict=True)
    source = {"root": str(root), "repository": identity(root)}
    pointers = navigation_for(root)
    if not pointers:
        if targets or include_home:
            raise SetupError("standalone repository has no Home Repo target pointers")
        return {"mode": "standalone", "launch": source, "projects": [source],
                "projectPolicies": project_policies(source, [])}
    if not targets and not include_home:
        raise SetupError("Home Repo requires explicit selected targets")
    for selector in targets:
        selector_parts(selector)
    if len(targets) != len({target.casefold() for target in targets}):
        raise SetupError("duplicate target selector")
    projects = [source] if include_home else []
    routes = [{**source, "selector": None, "permissionLevel": None,
               "effectiveStatus": "unverified", "route": []}] if include_home else []
    for selector in targets:
        target = resolve_from_home(root, source["repository"], pointers, selector)
        projects.append({"root": target["root"], "repository": target["repository"]})
        routes.append({key: value for key, value in target.items() if key != "mode"} | {"selector": selector})
    if len({project["root"] for project in projects}) != len(projects):
        raise SetupError("selected projects share a checkout")
    if len({project["repository"].casefold() for project in projects}) != len(projects):
        raise SetupError("selected projects share a GitHub repository")
    validate_route_identities(source, routes)
    return {"mode": "home", "launch": source, "projects": projects, "routes": routes,
            "projectPolicies": project_policies(source, routes)}


def common_home(selection: dict, repositories: list[str]) -> str:
    routes = {route["repository"].casefold(): route["route"] for route in selection.get("routes", [])}
    launch = selection["launch"]
    chains = []
    for repository in repositories:
        if repository.casefold() not in routes:
            raise ValueError("multi-repository scope is missing verified Home ancestry")
        chain = [launch]
        for hop in routes[repository.casefold()]:
            target = hop["target"]
            if target["role"] == "project-home":
                chain.append({"root": target["root"], "repository": target["repository"]})
        chains.append(chain)
    common = None
    for nodes in zip(*chains):
        first = nodes[0]
        if any(node["root"] != first["root"] or node["repository"].casefold() != first["repository"].casefold()
               for node in nodes[1:]):
            break
        common = first
    if common is None:
        raise ValueError("selected repositories do not share a verified Home")
    return common["repository"]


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
        return repositories[0] if len(repositories) == 1 else common_home(selection, repositories)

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
