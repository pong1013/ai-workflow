#!/usr/bin/env python3
"""Check final PR creation or a resumed legacy draft against live observations.

This helper is read-only. Its output cannot establish approval or Git evidence;
the controller independently obtains and verifies both before acting.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
from pathlib import Path
from urllib.parse import unquote


class DeliveryError(ValueError):
    pass


def required_text(record: dict, name: str) -> str:
    value = record.get(name)
    if not isinstance(value, str) or not value.strip():
        raise DeliveryError(f"missing {name}")
    return value


def sha(record: dict, name: str, *, nullable: bool = False) -> str | None:
    if name not in record:
        raise DeliveryError(f"missing {name} observation")
    value = record[name]
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{40}", value):
        raise DeliveryError(f"invalid {name} commit")
    return value


def repo_name(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", value))


def digest(plan: object) -> str:
    encoded = json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


ISSUE_ID = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[1-9][0-9]*")
ISSUE_MARKER = re.compile(r"#[0-9]+|/issues/[0-9]+", re.IGNORECASE)
ISSUE_HEADING = "\n\n## Issue references\n\n"


def reject_issue_markers(value: str) -> None:
    # Keep all issue links inside the mechanically generated reference block.
    # Decode presentation escapes conservatively before checking narrative text.
    if ISSUE_MARKER.search(html.unescape(unquote(value))):
        raise DeliveryError("issue references must use the exact qualified reference block")


def issue_reference_lines(plan: dict) -> list[str]:
    references = plan.get("issueReferences")
    if not isinstance(references, list) or not references:
        raise DeliveryError("invalid issue references")
    seen = set()
    lines = []
    for reference in references:
        if not isinstance(reference, dict):
            raise DeliveryError("invalid issue reference")
        issue = required_text(reference, "issue")
        if not ISSUE_ID.fullmatch(issue) or issue.casefold() in seen:
            raise DeliveryError("invalid or duplicate qualified issue reference")
        seen.add(issue.casefold())
        required = reference.get("requiredRepositories")
        if (not isinstance(required, list) or not required
                or any(not isinstance(repo, str) or not repo_name(repo) for repo in required)
                or len(set(repo.casefold() for repo in required)) != len(required)
                or plan["repository"] not in required):
            raise DeliveryError("invalid required issue repository scope")
        covered = reference.get("coveredByTip")
        if type(covered) is not bool:
            raise DeliveryError("missing verified issue coverage")
        closing = (covered and required == [plan["repository"]]
                   and issue.split("#")[0] == plan["repository"]
                   and plan["base"] == plan["defaultBranch"])
        lines.append(("Closes " if closing else "Refs ") + issue)
    return lines


def verify_body(title: str, body: str, expected_lines: list[str]) -> None:
    reject_issue_markers(title)
    narrative, marker, references = body.partition(ISSUE_HEADING)
    reject_issue_markers(narrative)
    if expected_lines:
        if not narrative.strip() or not marker or references != "\n".join(expected_lines):
            raise DeliveryError("PR body does not match scope-safe issue references")
    elif marker:
        raise DeliveryError("unexpected issue reference block")


def verify_prior_draft_body(plan: dict) -> None:
    # Prior approved initial drafts may include a subset of final references.
    # Only canonical non-closing references are safe before final approval.
    body = required_text(plan, "previousBody")
    _, marker, references = body.partition(ISSUE_HEADING)
    lines = references.splitlines() if marker else []
    if any(not line.startswith("Refs ") or not ISSUE_ID.fullmatch(line[5:]) for line in lines):
        raise DeliveryError("prior draft contains unsafe or malformed issue references")
    if len({line.casefold() for line in lines}) != len(lines):
        raise DeliveryError("prior draft contains duplicate issue references")
    if not {line[5:] for line in lines} <= {ref["issue"] for ref in plan["issueReferences"]}:
        raise DeliveryError("final plan drops prior draft issues")
    verify_body(required_text(plan, "previousTitle"), body, lines)


def validate_plan(plan: dict) -> None:
    if plan.get("phase") != "final":
        raise DeliveryError("invalid delivery phase")
    if not repo_name(required_text(plan, "repository")):
        raise DeliveryError("invalid repository identity")
    for key in ("remote", "branch", "base", "defaultBranch"):
        value = required_text(plan, key)
        if value.startswith("-") or any(c.isspace() for c in value):
            raise DeliveryError(f"invalid {key}")
    if plan["branch"] == plan["base"]:
        raise DeliveryError("delivery cannot target its own base branch")
    sha(plan, "tip")
    verify_body(required_text(plan, "title"), required_text(plan, "body"), issue_reference_lines(plan))
    previous_tip = sha(plan, "previousRemoteTip", nullable=True)
    number = plan["draftNumber"]
    repair = plan.get("repairNumber")
    if repair is not None:
        attempts = plan["mergePolicy"]["repairs"]
        if (type(repair) is not int or repair < 1 or previous_tip in (None, plan["tip"])
                or type(attempts) is not int or not 1 <= attempts <= 3
                or any(plan.get(k) is not None for k in ("draftNumber", "previousTitle", "previousBody"))):
            raise DeliveryError("invalid CI repair plan")
    elif previous_tip is None:
        if number is not None or plan.get("previousTitle") is not None or plan.get("previousBody") is not None:
            raise DeliveryError("new PR cannot replace prior draft metadata")
    else:
        if type(number) is not int or number < 1:
            raise DeliveryError("resuming a draft requires its exact number")
        verify_prior_draft_body(plan)


def verify_evidence(plan: dict, evidence: dict) -> None:
    for key in ("repository", "branch", "tip", "defaultBranch"):
        if evidence.get(key) != plan[key]:
            raise DeliveryError(f"live integration {key} differs from plan")
    ticket = required_text(evidence, "acceptedIntegratedTicket")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[1-9][0-9]*", ticket):
        raise DeliveryError("accepted ticket identity must be qualified")
    issues = [ref["issue"] for ref in plan["issueReferences"]]
    if evidence.get("approvedIssues") != issues or ticket not in issues:
        raise DeliveryError("plan omits or changes the approved issue graph")
    if digest(evidence.get("issueReferences")) != digest(plan["issueReferences"]):
        raise DeliveryError("issue scopes and coverage differ from verified evidence")
    sha(evidence, "acceptedCommit")
    for key in ("acceptedReachable", "cleanOrExactBaseline", "nonClosingCommitMessages"):
        if evidence.get(key) is not True:
            raise DeliveryError(f"missing verified {key}")
    for key in ("allTicketsIntegrated", "configurationReconciled", "featureVerified"):
        if evidence.get(key) is not True:
            raise DeliveryError(f"final delivery requires {key}")


def verify_pr(plan: dict, pull: dict, state: str = "OPEN") -> None:
    if not isinstance(pull, dict):
        raise DeliveryError("invalid pull request observation")
    for key in ("repository", "branch", "base"):
        if pull.get(key) != plan[key]:
            raise DeliveryError(f"pull request {key} drift")
    if pull.get("state") != state or type(pull.get("draft")) is not bool:
        raise DeliveryError("unexpected pull request state or draft status")
    number = pull.get("number")
    if type(number) is not int or number < 1:
        raise DeliveryError("invalid pull request number")
    sha(pull, "tip")
    required_text(pull, "title")
    body = required_text(pull, "body")
    expected = {line[7:] for line in issue_reference_lines(plan)
                if body == plan["body"] and line.startswith("Closes ")}
    links = pull.get("closingIssuesReferences")
    if (not isinstance(links, list) or len(links) != len(expected)
            or any(not isinstance(issue, str) for issue in links) or set(links) != expected):
        raise DeliveryError("live closing issue associations differ from approved content")


def next_remote_action(plan: dict, remote: dict, auto_batch: str | None = None) -> str:
    for key in ("repository", "remote", "branch"):
        if remote.get(key) != plan[key]:
            raise DeliveryError(f"remote {key} differs from plan")
    tip = sha(remote, "tip", nullable=True)
    target = plan["tip"]
    previous = plan["previousRemoteTip"]
    pull = remote["pullRequest"]
    if auto_batch and pull and pull.get("state") == "MERGED":
        verify_pr(plan, pull, "MERGED")
        receipt = remote["merge"]
        sha(receipt, "mergeCommit")
        expected_number = plan.get("repairNumber") or plan["draftNumber"]
        if (receipt.get("batchHash") != auto_batch or receipt.get("resultVerified") is not True
                or tip not in (target, None) or pull["draft"]
                or expected_number not in (None, pull["number"])
                or any(pull[k] != plan[k] for k in ("title", "body", "tip"))):
            raise DeliveryError("unverified auto merge result")
        return "complete"
    if tip not in (previous, target):
        raise DeliveryError("remote branch tip drift")
    if plan.get("repairNumber") is not None:
        verify_pr(plan, pull)
        if (pull["number"] != plan["repairNumber"] or pull["draft"]
                or any(pull[k] != plan[k] for k in ("title", "body"))
                or pull["tip"] not in (previous, tip)):
            raise DeliveryError("CI repair PR drift")
        if tip == previous:
            return "push"
        return "complete" if pull["tip"] == target else "wait-for-pr-tip"
    if previous is None:
        if pull is None:
            return "push" if tip is None else "create-pr"
        verify_pr(plan, pull)
        if (tip != target or pull["tip"] != target or pull["draft"] is not False
                or (pull["title"], pull["body"]) != (plan["title"], plan["body"])):
            raise DeliveryError("existing pull request differs from approved formal PR")
        return "complete"
    if pull is None:
        raise DeliveryError("previously approved draft is missing")
    verify_pr(plan, pull)
    if pull["number"] != plan["draftNumber"]:
        raise DeliveryError("different pull request number")
    old = (plan["previousTitle"], plan["previousBody"])
    final = (plan["title"], plan["body"])
    observed = (pull["title"], pull["body"])
    if tip != target:
        if pull["tip"] != previous or pull["draft"] is not True or observed != old:
            raise DeliveryError("draft drift before approved final push")
        return "push"
    if pull["tip"] != target:
        if pull["tip"] == previous and pull["draft"] is True and observed == old:
            return "wait-for-pr-tip"
        raise DeliveryError("pull request head differs from approved final tip")
    if observed not in (old, final):
        raise DeliveryError("pull request metadata drift")
    if pull["draft"] is False:
        if observed != final:
            raise DeliveryError("unexpected ready pull request")
        return "complete"
    return "update-draft" if observed != final else "mark-ready"


def evaluate(instance: dict, *, auto_batch: str | None = None) -> dict:
    plan = instance["plan"]
    validate_plan(plan)
    verify_evidence(plan, instance["evidence"])
    action = next_remote_action(plan, instance["remote"], auto_batch)
    plan_hash = digest(plan)
    approval = instance.get("approval")
    if approval is None:
        return {"planHash": plan_hash, "action": "approval-required"}
    required_text(approval, "reference")
    if approval.get("planHash") != plan_hash:
        raise DeliveryError("approval refers to different delivery plan")
    return {"planHash": plan_hash, "action": action}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(evaluate(json.loads(args.instance.read_text())), sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise SystemExit(f"PR delivery validation failed: {error}")
