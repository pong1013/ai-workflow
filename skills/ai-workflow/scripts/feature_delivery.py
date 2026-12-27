#!/usr/bin/env python3
"""Evaluate a single Final PR Gate against one verified feature snapshot.

This checks consistency of observations only. The controller must independently
verify all evidence and approval references before performing any operation.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

from issue_repair import validate_grant
from run_version import check_binding
from workflow_version import InstallationError
from draft_delivery import DeliveryError, digest, evaluate as evaluate_delivery, repo_name, required_text, sha


def records_by_repository(records: object, field: str) -> dict:
    if not isinstance(records, list) or not records:
        raise DeliveryError(f"{field} must be a nonempty list")
    result = {}
    seen = set()
    for record in records:
        if not isinstance(record, dict):
            raise DeliveryError(f"invalid {field} record")
        name = required_text(record, "repository")
        if not repo_name(name) or name.casefold() in seen:
            raise DeliveryError(f"invalid or duplicate {field} repository")
        seen.add(name.casefold())
        result[name] = record
    return result


def hash_field(record: dict, name: str) -> str:
    value = required_text(record, name)
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", value):
        raise DeliveryError(f"invalid {name} hash")
    return value


def snapshot(scope: dict) -> dict:
    name = required_text(scope, "repository")
    tip = sha(scope, "tip")
    for key in ("configurationReconciled", "featureVerified"):
        if scope.get(key) is not True:
            raise DeliveryError(f"{name}: missing verified {key}")
    changed = scope.get("changed")
    if type(changed) is not bool:
        raise DeliveryError(f"{name}: missing changed status")
    result = {
        "repository": name,
        "tip": tip,
        "diffHash": hash_field(scope, "diffHash"),
        "verificationEvidence": hash_field(scope, "verificationEvidence"),
        "changed": changed,
    }
    expected = "pass" if changed else "not-applicable"
    for axis in ("standardsReview", "specReview"):
        review = scope.get(axis)
        if not isinstance(review, dict) or review.get("outcome") != expected:
            raise DeliveryError(f"{name}: missing {expected} {axis}")
        if not changed:
            required_text(review, "reason")
        result[axis] = review
    if changed:
        if scope["delivery"]["evidence"].get("allTicketsIntegrated") is not True:
            raise DeliveryError(f"{name}: outstanding or unverified tickets block every delivery")
    else:
        if scope.get("unchangedVerified") is not True or scope.get("delivery", False) is not None:
            raise DeliveryError(f"{name}: verified no-change evidence requires null delivery")
    return result


def verify_shared_issue_scopes(scopes: dict) -> None:
    """Reject contradictory issue scope evidence across approved PR bundles."""
    known = {}
    observed = {}
    for name, scope in scopes.items():
        delivery = scope.get("delivery")
        if not isinstance(delivery, dict):
            continue
        for field in ("plan", "evidence"):
            source = delivery.get(field)
            if not isinstance(source, dict):
                continue
            references = source.get("issueReferences", [])
            if not isinstance(references, list):
                continue  # The individual validator reports malformed records.
            for reference in references:
                if not isinstance(reference, dict):
                    continue
                issue = reference.get("issue")
                required = reference.get("requiredRepositories")
                if (not isinstance(issue, str) or not isinstance(required, list)
                        or any(not isinstance(repo, str) for repo in required)):
                    continue
                if not set(required) <= set(scopes):
                    raise DeliveryError("issue scope contains an unselected repository")
                key = issue.casefold()
                if key in known and known[key] != set(required):
                    raise DeliveryError("inconsistent required scope for the same issue")
                known[key] = set(required)
                observed.setdefault(key, set()).add(name)
    changed = {name for name, scope in scopes.items() if scope.get("changed") is True}
    for issue, required in known.items():
        if required & changed != observed[issue]:
            raise DeliveryError("issue absent from a required changed repository")


def verify_acceptance(candidate: dict, acceptance: dict) -> None:
    requirements = candidate["requirements"]
    if (not isinstance(requirements, list) or not requirements
            or any(not isinstance(item, str) or not item.strip() for item in requirements)
            or len(set(requirements)) != len(requirements)):
        raise DeliveryError("invalid approved requirements")
    if not isinstance(acceptance, dict) or set(acceptance) != {"implementation", "quality"}:
        raise DeliveryError("both requirement acceptance reports are required")
    expected = digest(candidate)
    agents = set()
    for role, report in acceptance.items():
        agent = required_text(report, "agent").strip().casefold()
        if agent in agents:
            raise DeliveryError("requirement acceptance agents must be independent")
        agents.add(agent)
        if report.get("candidateHash") != expected:
            raise DeliveryError(f"{role} accepted a different candidate")
        results = report.get("results")
        if not isinstance(results, list) or len(results) != len(requirements):
            raise DeliveryError(f"incomplete {role} acceptance")
        for requirement, result in zip(requirements, results):
            if result.get("requirement") != requirement or result.get("outcome") != "pass":
                raise DeliveryError(f"{role} has not passed every approved requirement")
            required_text(result, "evidence")


def supports_auto(policy: dict) -> bool:
    if not isinstance(policy, dict) or "requiredMethod" not in policy:
        return False
    allowed = policy.get("allowedMethods")
    if (not isinstance(allowed, list) or not allowed
            or any(value not in ("merge", "rebase", "squash") for value in allowed)
            or len(set(allowed)) != len(allowed)):
        return False
    required = policy["requiredMethod"]
    if required is None and "squash" in allowed:
        required = "squash"
    return (policy.get("method") in allowed and required in (None, policy["method"])
            and type(policy.get("ciConfigured")) is bool
            and type(policy.get("repairs")) is int and 0 <= policy["repairs"] <= 3)


def auto_merge(delivery: dict, result: dict) -> None:
    """Advance only after PR identity and batch acceptance were independently validated."""
    remote = delivery["remote"]
    pull = remote["pullRequest"]
    live = remote.get("merge")
    policy = delivery["plan"]["mergePolicy"]
    if (not isinstance(live, dict) or live.get("withinScope") is not True
            or type(live.get("number")) is not int
            or any(live.get(key) != pull[key] for key in ("repository", "number", "tip"))
            or digest(live.get("policy")) != digest(policy)):
        raise DeliveryError("unverified or stale merge observation")
    if pull["state"] == "OPEN" and any(live.get(key) is not None for key in
                                       ("batchHash", "mergeCommit", "resultVerified")):
        raise DeliveryError("open PR has contradictory merge receipt")
    checks = live.get("checks")
    reviews = live.get("reviews")
    valid = ("passed", "pending", "failed") if policy["ciConfigured"] else ("not-configured",)
    if (checks not in valid or reviews not in ("approved", "not-required", "pending")
            or type(live.get("mergeable")) is not bool):
        raise DeliveryError("unknown check or review state")
    if pull["state"] == "MERGED":
        if checks not in ("passed", "not-configured") or reviews == "pending" or not live["mergeable"]:
            raise DeliveryError("missing pre-merge checks")
        result.update(mergeCommit=live["mergeCommit"])
    elif checks == "failed":
        if policy["repairs"] >= 3:
            raise DeliveryError("CI repair limit reached")
        result.update(action="repair-ci", attempt=policy["repairs"] + 1)
    elif checks == "pending" or reviews == "pending" or not live["mergeable"]:
        result["action"] = "wait-for-checks"
    else:
        result.update(action="merge", method=policy["method"], number=pull["number"], tip=pull["tip"])


PRODUCT = "pong1013/ai-workflow"


def product_release(plan: dict) -> dict:
    release = plan["productRelease"]
    if (plan.get("repository") != PRODUCT or plan.get("base") != "main"
            or plan.get("defaultBranch") != "main" or plan.get("branch") == "changeset-release/main"
            or not isinstance(release, dict)
            or set(release) - {"localActivation"} != {"version", "changelog", "featureTree", "preparedTree"}
            or not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:[.](?:0|[1-9][0-9]*)){2}", release["version"])
            or sha(release, "featureTree") == sha(release, "preparedTree")):
        raise DeliveryError("expected a prepared stable product release on main")
    if "localActivation" in release:
        local = release["localActivation"]
        if (not isinstance(local, dict) or set(local) != {"codexHome", "previous"}
                or not Path(required_text(local, "codexHome")).is_absolute()):
            raise DeliveryError("missing exact USER home or previous installation")
        try:
            check_binding(local["previous"])
        except InstallationError as error:
            raise DeliveryError("invalid prior USER installation") from error
    required_text(release, "changelog")
    return release


def issue_grant(scopes, results, mode, decision, integration_hash):
    """Expose only the exact optional repair scope in a verified Final PR Gate."""
    deliveries = {name: scope["delivery"] for name, scope in scopes.items() if scope["changed"]}
    if mode not in ("auto", "manual") or not any(
            "issueRepair" in item["plan"] for item in deliveries.values()):
        return None
    if any(results[name]["action"] not in ("merge", "complete", "wait-for-checks", "wait-for-batch")
           for name in deliveries):
        return None
    repair = next(iter(deliveries.values()))["plan"]["issueRepair"]
    grant = dict(parent=repair["parent"], integrationHash=integration_hash,
                 batchHash=decision["batchHash"], mode=mode, pulls={}, issues={})
    for name, item in deliveries.items():
        plan = item["plan"]
        if digest(plan.get("issueRepair")) != digest(repair):
            raise DeliveryError("conflicting issue repair authorization")
        pull = item["remote"]["pullRequest"]
        if pull["state"] != "OPEN" or plan["base"] != plan["defaultBranch"]:
            return None
        grant["pulls"][name] = dict(number=pull["number"], tip=plan["tip"], base=plan["base"])
        for ref in plan["issueReferences"]:
            issue = ref["issue"]
            required = sorted(set(ref["requiredRepositories"]) & deliveries.keys())
            record = grant["issues"].setdefault(issue, dict(
                id=repair["ids"][issue], required=required, covered=True))
            record["covered"] &= ref["coveredByTip"]
    if set(repair["ids"]) != set(grant["issues"]):
        raise DeliveryError("repair identities differ from the approved graph")
    validate_grant(grant)
    return grant


def evaluate(instance: dict) -> dict:
    selected = instance["selectedRepositories"]
    if (not isinstance(selected, list) or not selected
            or any(not isinstance(name, str) or not repo_name(name) for name in selected)
            or len(set(name.casefold() for name in selected)) != len(selected)):
        raise DeliveryError("invalid selected repository set")
    scopes = records_by_repository(instance["repositories"], "repositories")
    if set(scopes) != set(selected):
        raise DeliveryError("repository scope differs from approved selection")
    verify_shared_issue_scopes(scopes)
    snapshots = {name: snapshot(scope) for name, scope in scopes.items()}
    integration = instance["integration"]
    if integration.get("independentReview") is not True:
        raise DeliveryError("missing independent integration review")
    revisions = records_by_repository(integration["revisions"], "integration revisions")
    expected = {
        name: {key: item[key] for key in ("repository", "tip", "diffHash", "verificationEvidence")}
        for name, item in snapshots.items()
    }
    if revisions != expected:
        raise DeliveryError("integration evidence does not bind all current repository revisions")
    checks = integration["checks"]
    if not isinstance(checks, list) or not checks:
        raise DeliveryError("missing integration checks")
    for check in checks:
        if not isinstance(check, dict) or check.get("outcome") != "pass":
            raise DeliveryError("integration check has not passed")
        required_text(check, "command")
        required_text(check, "evidence")
    candidate = {
        "repositories": [snapshots[name] for name in sorted(snapshots)],
        "checks": checks,
        "independentReview": True,
        "requirements": instance["requirements"],
    }
    acceptance = instance["acceptance"]
    verify_acceptance(candidate, acceptance)
    integration_hash = digest({"candidate": candidate, "acceptance": acceptance})
    release = None
    plans = {}
    for name in selected:
        if scopes[name]["changed"]:
            delivery = scopes[name]["delivery"]
            if delivery.get("approval") is not None:
                raise DeliveryError("per-repository approvals cannot replace the Final PR Gate")
            if "productRelease" in delivery["plan"]:
                if name != PRODUCT:
                    raise DeliveryError("release authorization applies only to AI Workflow")
                release = product_release(delivery["plan"])
            plans[name] = {"plan": delivery["plan"], "evidence": delivery["evidence"]}
    choices = {
        mode: digest({"selectedRepositories": selected, "integrationHash": integration_hash,
                      "plans": plans, "mode": mode})
        for mode in ("manual", "auto", "defer") if plans
    }
    if any(not supports_auto(item["plan"].get("mergePolicy")) for item in plans.values()):
        choices.pop("auto", None)
    decision = instance.get("decision")
    mode = None
    if decision is not None:
        mode = required_text(decision, "mode")
        reference = required_text(decision, "reference")
        if mode not in choices:
            raise DeliveryError("invalid Final PR Gate choice")
    results = {}
    for name in sorted(scopes):
        scope = scopes[name]
        if not scope["changed"]:
            results[name] = {"action": "no-change"}
            continue
        try:
            delivery = scope["delivery"]
            plan = delivery["plan"]
            if plan.get("phase") != "final" or plan.get("repository") != name or plan.get("tip") != scope["tip"]:
                raise DeliveryError("final delivery plan does not match verified repository revision")
            if decision is not None and decision.get("batchHash") != choices[mode]:
                raise DeliveryError("decision refers to a different batch")
            approval = None
            if mode in ("manual", "auto"):
                approval = {"reference": reference, "planHash": digest(plan)}
            result = evaluate_delivery({**delivery, "approval": approval},
                                       auto_batch=choices["auto"] if mode == "auto" else None)
            if mode == "auto" and result["action"] == "complete":
                auto_merge(delivery, result)
            if mode == "defer":
                result["action"] = "deferred"
            results[name] = result
        except (DeliveryError, KeyError, TypeError, AttributeError) as error:
            results[name] = {"action": "exception", "reason": str(error)}
    if any(result["action"] == "exception" for result in results.values()):
        choices = {}
        mode = None
        for name, result in results.items():
            if result["action"] not in ("complete", "no-change", "exception"):
                results[name] = {"action": "exception", "reason": "batch blocked by another repository"}
    elif mode == "auto":
        # Never merge one PR before its peers clear their checks. In particular,
        # pause the entire batch while repairing a candidate that must change.
        actions = {result["action"] for result in results.values()}
        for name, result in results.items():
            if "repair-ci" in actions and result["action"] not in ("repair-ci", "complete", "no-change"):
                results[name] = {"action": "wait-for-repair"}
            elif result["action"] == "merge" and actions - {"merge", "complete", "no-change"}:
                results[name] = {"action": "wait-for-batch"}
    grant = None
    if release and mode in ("auto", "manual") and all(
            result["action"] in ("complete", "merge", "no-change") for result in results.values()):
        pull = scopes[PRODUCT]["delivery"]["remote"]["pullRequest"]
        grant = dict(release, repository=PRODUCT, featureNumber=pull["number"],
                     featureTip=pull["tip"], batchHash=decision["batchHash"])
    return {
        "releaseGrant": grant,
        "integrationHash": integration_hash,
        "issueGrant": issue_grant(scopes, results, mode, decision, integration_hash),
        "decisionHashes": choices,
        "mode": mode,
        "repositories": results,
        "complete": all(result["action"] in ("complete", "no-change") for result in results.values()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(evaluate(json.loads(args.instance.read_text())), sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise SystemExit(f"Feature delivery validation failed: {error}")
