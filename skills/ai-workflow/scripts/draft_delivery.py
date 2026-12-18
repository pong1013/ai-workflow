#!/usr/bin/env python3
"""Check an approved delivery bundle against local and remote observations.

This helper is read-only. Its output cannot establish approval or Git evidence;
the controller independently obtains and verifies both before acting.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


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


def digest(plan: dict) -> str:
    encoded = json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def validate_plan(plan: dict) -> None:
    phase = plan.get("phase")
    if phase not in ("draft", "final"):
        raise DeliveryError("invalid delivery phase")
    if not repo_name(required_text(plan, "repository")):
        raise DeliveryError("invalid repository identity")
    for key in ("remote", "branch", "base"):
        value = required_text(plan, key)
        if value.startswith("-") or any(c.isspace() for c in value):
            raise DeliveryError(f"invalid {key}")
    if plan["branch"] == plan["base"]:
        raise DeliveryError("delivery cannot target its own base branch")
    sha(plan, "tip")
    required_text(plan, "title")
    required_text(plan, "body")
    previous_tip = sha(plan, "previousRemoteTip", nullable=True)
    number = plan.get("draftNumber")
    if phase == "draft":
        if previous_tip is not None or number is not None:
            raise DeliveryError("initial draft requires new remote branch and PR")
        if plan.get("previousTitle") is not None or plan.get("previousBody") is not None:
            raise DeliveryError("draft cannot replace previous metadata")
    else:
        if previous_tip is None or type(number) is not int or number < 1:
            raise DeliveryError("final delivery requires the existing approved draft")
        required_text(plan, "previousTitle")
        required_text(plan, "previousBody")


def verify_evidence(plan: dict, evidence: dict) -> None:
    for key in ("repository", "branch", "tip"):
        if evidence.get(key) != plan[key]:
            raise DeliveryError(f"live integration {key} differs from plan")
    ticket = required_text(evidence, "acceptedIntegratedTicket")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[1-9][0-9]*", ticket):
        raise DeliveryError("accepted ticket identity must be qualified")
    sha(evidence, "acceptedCommit")
    for key in ("acceptedReachable", "cleanOrExactBaseline"):
        if evidence.get(key) is not True:
            raise DeliveryError(f"missing verified {key}")
    if plan["phase"] == "final":
        for key in ("configurationReconciled", "featureVerified"):
            if evidence.get(key) is not True:
                raise DeliveryError(f"final delivery requires {key}")


def verify_pr(plan: dict, pull: dict) -> None:
    if not isinstance(pull, dict):
        raise DeliveryError("invalid pull request observation")
    for key in ("repository", "branch", "base"):
        if pull.get(key) != plan[key]:
            raise DeliveryError(f"pull request {key} drift")
    if pull.get("state") != "OPEN" or type(pull.get("draft")) is not bool:
        raise DeliveryError("pull request must be open with known draft status")
    number = pull.get("number")
    if type(number) is not int or number < 1:
        raise DeliveryError("invalid pull request number")
    sha(pull, "tip")
    required_text(pull, "title")
    required_text(pull, "body")


def next_remote_action(plan: dict, remote: dict) -> str:
    for key in ("repository", "remote", "branch"):
        if remote.get(key) != plan[key]:
            raise DeliveryError(f"remote {key} differs from plan")
    tip = sha(remote, "tip", nullable=True)
    target = plan["tip"]
    previous = plan["previousRemoteTip"]
    if tip not in (previous, target):
        raise DeliveryError("remote branch tip drift")
    if "pullRequest" not in remote:
        raise DeliveryError("missing pull request observation")
    pull = remote["pullRequest"]
    if plan["phase"] == "draft":
        if pull is None:
            return "push" if tip is None else "create-draft"
        verify_pr(plan, pull)
        if (tip != target or pull["tip"] != target or pull["draft"] is not True
                or (pull["title"], pull["body"]) != (plan["title"], plan["body"])):
            raise DeliveryError("existing pull request differs from approved draft")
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


def evaluate(instance: dict) -> dict:
    plan = instance["plan"]
    validate_plan(plan)
    verify_evidence(plan, instance["evidence"])
    action = next_remote_action(plan, instance["remote"])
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
        raise SystemExit(f"Draft delivery validation failed: {error}")
