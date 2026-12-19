"""Derive bounded retry eligibility from a controller's ordered checkpoint history."""

import argparse
import json
from pathlib import Path
import re


MAX_ATTEMPTS = 4
SCOPES = ("ticket", "feature", "fast")
FINGERPRINT = re.compile(r"sha256:[0-9a-f]{64}")


def scope_key(scope, ticket):
    if scope not in SCOPES:
        raise ValueError("unknown attempt scope")
    if scope == "ticket":
        if type(ticket) not in (int, str) or not str(ticket).strip():
            raise ValueError("ticket scope requires a ticket identity")
        ticket = str(ticket).strip()
        if ticket.startswith("#") and ticket[1:].isdigit():
            ticket = ticket[1:]
        if ticket.isdigit():
            ticket = str(int(ticket))
        return scope, ticket
    if ticket is not None:
        raise ValueError("feature and fast scopes require null ticket")
    return scope, None


def next_action(rounds):
    if not rounds:
        return "initial"
    latest = rounds[-1]
    if latest["outcome"] == "pass":
        return "accepted"
    if latest.get("manualApprovalReference") is not None:
        return "exception"
    previous = rounds[:-1]
    if (
        len(rounds) >= MAX_ATTEMPTS
        or any(item.get("evidenceFingerprint") == latest["evidenceFingerprint"] for item in previous)
        or any(
            item.get("invalidatedAcceptance", {}).get("evidenceFingerprint") == latest["evidenceFingerprint"]
            for item in rounds
        )
    ):
        return "exception"
    return "retry"


def invalidation_action(rounds, fingerprint):
    if not rounds or rounds[-1]["outcome"] != "pass":
        raise ValueError("acceptance invalidation requires a preceding pass")
    if not isinstance(fingerprint, str) or not FINGERPRINT.fullmatch(fingerprint):
        raise ValueError("acceptance invalidation requires a normalized evidence fingerprint")
    if len(rounds) >= MAX_ATTEMPTS or any(
        item.get("manualApprovalReference") is not None
        or item.get("invalidatedAcceptance", {}).get("evidenceFingerprint") == fingerprint
        or item.get("evidenceFingerprint") == fingerprint
        for item in rounds
    ):
        return "exception"
    return "retry"


def validate_attempt(entry, history):
    if type(entry.get("roundNumber")) is not int or entry["roundNumber"] != len(history) + 1:
        raise ValueError("round number must be contiguous within its scope")
    manual_reference = entry.get("manualApprovalReference")
    if manual_reference is not None and (
        not isinstance(manual_reference, str) or not manual_reference.strip()
    ):
        raise ValueError("invalid manual approval reference")
    invalidation = entry.get("invalidatedAcceptance")
    if "invalidatedAcceptance" in entry:
        if not isinstance(invalidation, dict):
            raise ValueError("invalid acceptance invalidation")
        reason = invalidation.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("acceptance invalidation requires an evidence reason")
        if not history:
            raise ValueError("initial attempt cannot invalidate an acceptance")
        prior_action = invalidation_action(history, invalidation.get("evidenceFingerprint"))
    else:
        prior_action = next_action(history)
    if history:
        if manual_reference is not None:
            if prior_action != "exception":
                raise ValueError("manual retry must follow an Exception decision")
        elif prior_action != "retry":
            raise ValueError("automatic attempt follows a terminal round")
        if type(entry.get("retryOf")) is not int or entry["retryOf"] != history[-1]["sequence"]:
            raise ValueError("retry must link to the previous round in the same scope")
    elif entry.get("retryOf") is not None or manual_reference is not None:
        raise ValueError("initial attempt cannot retry another round")


def evaluate(checkpoint, scope, ticket=None, invalidation_fingerprint=None):
    if not isinstance(checkpoint, dict) or not isinstance(checkpoint.get("roundLedger"), list):
        raise ValueError("checkpoint requires an ordered roundLedger")
    if checkpoint.get("activeRound") is not None:
        raise ValueError("resolve the active attempt against live evidence before retrying")
    active_rounds = checkpoint.get("activeRounds", [])
    if not isinstance(active_rounds, list):
        raise ValueError("activeRounds must be an ordered list")
    requested = scope_key(scope, ticket)
    histories = {}
    for sequence, entry in enumerate(checkpoint["roundLedger"], 1):
        if not isinstance(entry, dict):
            raise ValueError("invalid round entry")
        if type(entry.get("sequence")) is not int or entry["sequence"] != sequence:
            raise ValueError("round sequence must be contiguous")
        if "ticket" not in entry:
            raise ValueError("round requires an explicit ticket identity or null")
        history = histories.setdefault(scope_key(entry.get("scope"), entry["ticket"]), [])
        validate_attempt(entry, history)
        outcome = entry.get("outcome")
        if outcome not in ("pass", "fail", "interrupted"):
            raise ValueError("unknown or unverified attempt outcome")
        fingerprint = entry.get("evidenceFingerprint")
        if outcome != "pass" or fingerprint is not None:
            if not isinstance(fingerprint, str) or not FINGERPRINT.fullmatch(fingerprint):
                raise ValueError("failed attempts require a normalized evidence fingerprint")
        history.append(entry)
    active_scopes = set()
    for sequence, entry in enumerate(active_rounds, len(checkpoint["roundLedger"]) + 1):
        if not isinstance(entry, dict) or type(entry.get("sequence")) is not int or entry["sequence"] != sequence:
            raise ValueError("outstanding round sequence must be contiguous")
        if entry.get("scope") != "ticket" or "ticket" not in entry:
            raise ValueError("concurrent outstanding rounds require ticket scopes")
        active_scope = scope_key(entry["scope"], entry["ticket"])
        if active_scope in active_scopes:
            raise ValueError("duplicate outstanding ticket attempt")
        history = histories.get(active_scope, [])
        validate_attempt(entry, history)
        active_scopes.add(active_scope)
    if active_scopes and (requested in active_scopes or requested[0] != "ticket"):
        raise ValueError("resolve outstanding attempts before retrying this scope")
    rounds = histories.get(requested, [])
    automatic_attempts = sum(item.get("manualApprovalReference") is None for item in rounds)
    return {
        "attempts": len(rounds),
        "remainingRetries": max(0, MAX_ATTEMPTS - max(1, automatic_attempts)),
        "nextAction": (next_action(rounds) if invalidation_fingerprint is None
                       else invalidation_action(rounds, invalidation_fingerprint)),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--scope", choices=SCOPES, required=True)
    parser.add_argument("--ticket")
    parser.add_argument("--invalidate-accepted", metavar="FINGERPRINT")
    args = parser.parse_args()
    try:
        checkpoint = json.loads(args.checkpoint.read_text())
        result = evaluate(checkpoint, args.scope, args.ticket, args.invalidate_accepted)
        print(json.dumps(result))
    except (OSError, ValueError, TypeError) as error:
        raise SystemExit(f"retry history unverified: {error}")
