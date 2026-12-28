#!/usr/bin/env python3
"""Validate the complete workflow graph, reconciliation, and authorization boundaries."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

EXPECTED_EDGES = {
    ("repository-setup", "setup-configured", "contract", None, True),
    ("contract", "contract-established", "workspace", None, True),
    ("workspace", "reuse-clean-workspace", "intake", None, True),
    ("workspace", "approve-workspace-change", "intake", "workspace", False),
    ("intake", "start-new-feature", "grill", "invocation", True),
    ("intake", "resume-artifact", "resume", None, True),
    ("resume", "approve-resumed-specification", "ticketing", "resume", False),
    ("resume", "approve-resumed-tickets", "ticket-work", "resume", False),
    ("resume", "revise-artifact", "specification", None, False),
    ("grill", "decisions-settled", "specification", None, True),
    ("specification", "approve-and-publish-specification", "ticketing", "specification", False),
    ("ticketing", "approve-and-publish-tickets", "ticket-work", "ticket-breakdown", False),
    ("ticket-work", "workers-joined", "ticket-quality", None, True),
    ("ticket-quality", "owned-findings", "ticket-work", None, True),
    ("ticket-quality", "ticket-quality-passed", "ticket-commit", None, True),
    ("ticket-commit", "integration-candidate-invalidated", "ticket-work", "integration-candidate-invalidated", True),
    ("ticket-commit", "ticket-committed-more-ready", "ticket-work", "ticket-integrated", True),
    ("ticket-commit", "ticket-committed-all-done", "configuration-reconciliation", "ticket-integrated", True),
    ("configuration-reconciliation", "owned-findings", "ticket-work", None, True),
    (
        "configuration-reconciliation",
        "configuration-reconciled",
        "feature-review",
        "configuration-reconciled",
        True,
    ),
    ("feature-review", "owned-findings", "ticket-work", None, True),
    ("feature-review", "feature-review-passed", "delivery", "feature-integration-verified", True),
    ("delivery", "approve-delivery", "delivery-approved", "delivery", False),
    ("delivery", "defer-delivery", "delivery", "delivery", False),
    ("delivery", "delivery-no-changes", "complete", "delivery-operations-succeeded", True),
    ("delivery-approved", "repair-ci", "ticket-work", "ci-repair-eligible", True),
    ("delivery-approved", "delivery-succeeded", "complete", "delivery-operations-succeeded", True),
    ("exception", "decision-received", "$resume", "exception", False),
}
EXPECTED_OPERATIONS = {
    ("persist-setup-configuration", "repository-setup", "setup-confirmation"),
    ("persist-project-contract", "repository-setup", "contract-bootstrap-authority"),
    ("create-or-switch-feature-branch", "workspace", "workspace"),
    ("create-or-switch-feature-worktree", "workspace", "workspace"),
    ("configure-checkpoint-ignore", "workspace", "workspace"),
    (
        "write-run-checkpoint",
        (
            "intake",
            "resume",
            "grill",
            "specification",
            "ticketing",
            "ticket-work",
            "ticket-quality",
            "ticket-commit",
            "configuration-reconciliation",
            "feature-review",
            "exception",
            "delivery",
            "delivery-approved",
        ),
        "feature-request-and-workspace",
    ),
    ("write-project-knowledge", "ticket-work", "approved-work-scope"),
    ("create-parent-specification-issue", "specification", "specification"),
    ("create-ticket-sub-issues", "ticketing", "ticket-breakdown"),
    ("write-repository", "ticket-work", "approved-work-scope"),
    ("create-ticket-worktree", "ticket-work", "ticket-workspace-authority"),
    ("synchronize-ticket-worktree", "ticket-work", "ticket-workspace-authority"),
    ("stage-ticket", "ticket-commit", "ticket-commit-authority"),
    ("commit-ticket", "ticket-commit", "ticket-commit-authority"),
    ("integrate-ticket-fast-forward", "ticket-commit", "ticket-integration-authority"),
    ("push-feature-branch", "delivery-approved", "delivery"),
    ("create-pull-request", "delivery-approved", "delivery"),
    ("update-pull-request", "delivery-approved", "delivery"),
    ("mark-pull-request-ready", "delivery-approved", "delivery"),
    ("publish-issue-repair-grant", "delivery-approved", "repair-grant-authority"),
    ("mirror-issue-repair-grant", "delivery-approved", "repair-grant-authority"),
    ("repair-merged-issue", ("delivery-approved", "resume", "complete"), "issue-repair-authority"),
    ("activate-product-release", "delivery-approved", "product-activation-authority"),
    ("advance-product-release", "delivery-approved", "product-release-authority"),
    ("merge-pull-request", "delivery-approved", "auto-merge-authority"),
    ("create-deferred-configuration-follow-up", "exception", "exception"),
}
TERMINAL = {"complete", "cancelled", "blocked"}
EXPECTED_STATES = {
    "repository-setup",
    "contract",
    "workspace",
    "intake",
    "resume",
    "grill",
    "specification",
    "ticketing",
    "ticket-work",
    "ticket-quality",
    "ticket-commit",
    "configuration-reconciliation",
    "feature-review",
    "exception",
    "delivery",
    "delivery-approved",
    "complete",
    "cancelled",
    "blocked",
}
EXPECTED_AUTHORITIES = {
    "invocation": ("invocation-directive", ()),
    "feature-request": ("invocation-scope", ()),
    "setup-confirmation": ("human-gate", ()),
    "bootstrap-workspace": ("human-gate", ()),
    "contract-persistence": ("human-gate", ()),
    "workspace": ("human-gate", ()),
    "workspace-established": ("state-evidence", ()),
    "specification": ("human-gate", ()),
    "ticket-breakdown": ("human-gate", ()),
    "resume": ("human-gate", ()),
    "ticket-quality-passed": ("state-evidence", ()),
    "ticket-integrated": ("state-evidence", ()),
    "integration-candidate-invalidated": ("state-evidence", ()),
    "configuration-reconciled": ("state-evidence", ()),
    "exception": ("human-gate", ()),
    "delivery": ("human-gate", ()),
    "push-succeeded": ("state-evidence", ()),
    "pull-request-created": ("state-evidence", ()),
    "pull-request-ready": ("state-evidence", ()),
    "ci-repair-eligible": ("state-evidence", ()),
    "repair-scope-approved": ("state-evidence", ()),
    "required-merges-verified": ("state-evidence", ()),
    "repair-grant-authority": ("composite", ("delivery", "feature-integration-verified", "repair-scope-approved")),
    "stable-release-and-activation-plan-verified": ("state-evidence", ()),
    "product-activation-authority": ("composite", ("product-release-authority", "stable-release-and-activation-plan-verified")),
    "product-release-verified-step": ("state-evidence", ()),
    "product-release-authority": ("composite", ("delivery", "feature-integration-verified", "product-release-verified-step")),
    "issue-repair-authority": ("composite", ("repair-grant-authority", "required-merges-verified")),
    "auto-merge-verified": ("state-evidence", ()),
    "auto-merge-authority": ("composite", ("delivery", "feature-integration-verified", "auto-merge-verified")),
    "feature-integration-verified": ("state-evidence", ()),
    "all-required-repository-deliveries-verified": ("state-evidence", ()),
    "delivery-operations-succeeded": (
        "composite",
        ("feature-integration-verified", "all-required-repository-deliveries-verified"),
    ),
    "contract-bootstrap-authority": (
        "composite",
        ("setup-confirmation", "bootstrap-workspace", "contract-persistence"),
    ),
    "feature-request-and-workspace": (
        "composite",
        ("feature-request", "workspace-established"),
    ),
    "approved-work-scope": (
        "alternative",
        ("ticket-breakdown", "resume"),
    ),
    "ticket-commit-authority": (
        "composite",
        ("approved-work-scope", "ticket-quality-passed"),
    ),
    "ticket-workspace-authority": (
        "composite",
        ("workspace", "approved-work-scope"),
    ),
    "ticket-integration-authority": (
        "composite",
        ("workspace", "ticket-commit-authority"),
    ),
}
EXPECTED_STAGE_SKILLS = {
    "repository-setup": ("setup-matt-pocock-skills",),
    "grill": ("grill-with-docs", "grilling", "domain-modeling"),
    "specification": ("to-spec",),
    "ticketing": ("to-tickets",),
    "ticket-work": ("implement-spec", "tdd"),
    "ticket-quality": ("tdd",),
    "feature-review": ("code-review",),
}
EXPECTED_QUALITY_POLICY = {
    "verification": {
        "ticket": "focused-only", "completeStage": "feature-review",
        "reviewStage": "feature-review", "ticketAcceptance": "independent-quality",
    },
    "topLevelWorkers": ["implementation", "quality"],
    "dispatch": "concurrent-before-await",
    "overlapFallback": "quality-patch-or-test-design-only",
    "reviewMutation": "read-only",
    "findingRoutes": {
        "production": "implementation",
        "test-or-coverage": "quality",
        "specification-or-architecture": "exception",
    },
    "reviewLoop": {
        "newEvidence": "continue",
        "sameBlockerWithoutNewEvidence": "exception",
    },
}
EXPECTED_SCHEDULING_POLICY = {
    "helper": "scripts/schedule_tickets.py",
    "order": "approved-ticket-order",
    "blockers": "verified-current-run-completion",
    "capacity": "observed-free-slots",
    "slotsPerTicket": 2,
    "ownership": "disjoint-repository-relative-path-claims",
    "workspace": "independently-established-isolation",
    "waiting": "recompute-after-live-change",
    "activeRounds": "per-ticket-ticket-transitions"
}
EXPECTED_MULTI_REPOSITORY_POLICY = {
    "helper": "scripts/resolve_feature.py",
    "session": "single-feature-controller",
    "selection": "explicit-authorized-home-paths-or-standalone",
    "issueRouting": "single-scope-target-otherwise-deepest-common-home",
    "issueIdentity": "qualified-owner-repository-number",
    "relationshipFallback": "approved-qualified-references",
    "workspace": "repository-qualified-scopes-and-baselines",
    "acceptance": "all-affected-repository-evidence",
    "review": "repository-independent-preview-final-combined",
    "checkpoint": "one-home-checkpoint-with-per-repository-evidence",
    "fastScope": "one-writable-repository",
}
EXPECTED_HOME_PERMISSION_POLICY = {
    "helper": 'scripts/permission_guard.py',
    "configurationCheck": '../setup-home-repo-permissions/scripts/check_permissions.py',
    "scope": 'selected-repository-or-verified-tracker-route',
    "blocking": 'affected-operation-only',
    "authority": 'existing-gates-and-current-host',
    "operations": {
        "persist-setup-configuration": {'action': 'write', 'target': 'content'},
        "persist-project-contract": {'action': 'write', 'target': 'content'},
        "create-or-switch-feature-branch": {'action': 'branch', 'target': 'content'},
        "create-or-switch-feature-worktree": {'action': 'worktree', 'target': 'content'},
        "configure-checkpoint-ignore": {'action': 'write', 'target': 'content'},
        "write-run-checkpoint": {'action': 'write', 'target': 'checkpoint'},
        "write-project-knowledge": {'action': 'write', 'target': 'content'},
        "create-parent-specification-issue": {'action': 'read', 'target': 'tracker'},
        "create-ticket-sub-issues": {'action': 'read', 'target': 'tracker'},
        "write-repository": {'action': 'write', 'target': 'content'},
        "create-ticket-worktree": {'action': 'worktree', 'target': 'content'},
        "synchronize-ticket-worktree": {'action': 'worktree', 'target': 'content'},
        "stage-ticket": {'action': 'commit', 'target': 'content'},
        "commit-ticket": {'action': 'commit', 'target': 'content'},
        "integrate-ticket-fast-forward": {'action': 'commit', 'target': 'content'},
        "push-feature-branch": {'action': 'push', 'target': 'content'},
        "create-pull-request": {'action': 'pr', 'target': 'content'},
        "update-pull-request": {'action': 'pr', 'target': 'content'},
        "mark-pull-request-ready": {'action': 'pr', 'target': 'content'},
        "publish-issue-repair-grant": {"action": "pr", "target": "content"},
        "mirror-issue-repair-grant": {"action": "pr", "target": "tracker"},
        "repair-merged-issue": {"action": "pr", "target": "tracker"},
        "activate-product-release": {"action": "read", "target": "content"},
        "advance-product-release": {"action": "pr", "target": "content"},
        "merge-pull-request": {'action': 'pr', 'target': 'content'},
        "create-deferred-configuration-follow-up": {'action': 'read', 'target': 'tracker'},
        "read-repository": {'action': 'read', 'target': 'content'},
        "test-repository": {'action': 'test', 'target': 'content'},
        "read-tracker": {'action': 'read', 'target': 'tracker'},
        "link-tracker-relationships": {'action': 'read', 'target': 'tracker'},
        "apply-ticket-handoff": {'action': 'write', 'target': 'content'},
        "replace-ticket-worktree": {'action': 'worktree', 'target': 'content'},
    },
}
EXPECTED_TICKET_WORKSPACE_POLICY = {
    "helper": "scripts/ticket_workspace.py",
    "handoffHelper": "scripts/ticket_handoff.py",
    "integrationBranch": "one-approved-local-branch-per-changed-repository",
    "ticketWorkspace": "independent-approved-local-branch-and-worktree",
    "synchronization": "fast-forward-ticket-base-then-reverify",
    "integration": "controller-only-fast-forward-one-accepted-commit",
    "completion": "verified-integration-tip",
    "protectedBranches": "never-mutate",
}
EXPECTED_CONFLICT_POLICY = {
    "helper": "scripts/ticket_conflict.py",
    "classification": "live-git-and-dry-run-patch",
    "mergerAgent": "read-only-advice",
    "resolutionAuthority": "approved-ticket-intent-and-owned-paths",
    "stalledOrUnapproved": "exception",
    "staleCandidate": "retain-and-approved-replacement",
    "retry": "existing-scope-and-budget",
    "integration": "controller-only-fast-forward"
}
EXPECTED_RETRY_POLICY = {
    "maximumAutomaticRetries": 3,
    "scopes": ["ticket", "feature", "fast"],
    "counter": "derive-from-ordered-history",
    "noProgress": "exception",
    "resume": "verify-live-evidence-and-current-authority",
    "helper": "scripts/retry_state.py",
}
EXPECTED_ROUND_LEDGER_POLICY = {
    "ordered": True,
    "scopes": ["ticket", "feature"],
    "roundRequiredFields": [
        "sequence",
        "roundNumber",
        "scope",
        "ticket",
        "implementationChanges",
        "checks",
        "standardsReview",
        "specReview",
        "outcome",
        "nextAction",
    ],
    "checkRequiredFields": ["command", "outcome"],
    "outcomes": ["pass", "fail", "not-applicable"],
    "notApplicableRequiresReason": True,
    "preserveFailedRounds": True,
    "reportSurfaces": ["checkpoint", "stopped-run", "delivery-gate", "final"],
}
EXPECTED_WORKSPACE_BASELINE_POLICY = {
    "granularity": "path-hunk-hash",
    "requiredFields": ["path", "hunk", "contentHash"],
}
EXPECTED_MUTATION_LEDGER_POLICY = {
    "appendOnly": True,
    "eventRequiredFields": [
        "sequence",
        "stage",
        "ticket",
        "provenance",
        "path",
        "hunk",
        "beforeHash",
        "afterHash",
    ],
    "provenanceCategories": [
        "ticket-owned",
        "setup/configuration",
        "project knowledge",
        "pre-existing unrelated",
    ],
    "hashChain": {"beforeMatchesPreviousAfter": True},
    "currentView": {
        "derivedFromLedger": True,
        "validateAgainstLiveDiff": True,
        "cancelledChains": "retain-history-and-prove-base-and-live-restoration",
    },
    "receiptImport": {
        "evidenceOnly": True,
        "approvalAuthority": False,
        "validateLiveDiff": True,
        "requiredFields": [
            "eventSequence",
            "evidenceOnly",
            "approvalAuthority",
            "terminalHash",
            "receiptPath",
            "receiptChecksum",
        ],
    },
}
EXPECTED_RECONCILIATION_POLICY = {
    "state": "configuration-reconciliation",
    "setupRouting": {
        "mechanical": "first-blocker-ticket",
        "semanticOrScopeOrContractConflict": "exception",
    },
    "projectKnowledge": "approved-ticket-or-explicit-alternative",
    "commitHistory": {"scope": "clean-baseline-and-live-surfaces",
                      "evidence": "contiguous-single-parent-commits-and-exact-approved-round-hunks",
                      "actionChains": "ordered-event-sequences-with-git-anchored-endpoints",
                      "knowledge": "bound-ticket-and-ignored-terminal-snapshot",
                      "handoff": "retained-source-exact-file-and-receipt-evidence"},
    "legacyCheckpointWithoutEvidence": "unverified",
    "blocksOn": [
        "invalid-provenance",
        "broken-hash-chain",
        "missing-event",
        "changed-baseline-hunk",
        "unexplained-mutation",
    ],
}
EXPECTED_BRANCH_NAMING_POLICY = {
    "generated": "repository-convention",
    "automaticCodexPrefix": False,
    "userProvided": "verbatim",
    "checkout": "exact-approved-name",
}

EXPECTED_INTERACTION_POLICY = {
    "workflowReply": {
        "requiredFields": ["stage", "progress", "pendingDecisionOrBlocker", "nextStep"],
        "nameActiveGate": True,
        "reportActualStateBeforeTransition": True,
    },
    "grill": {
        "maxConsequentialQuestionsPerReply": 1,
        "showQuestionNumber": True,
        "showPrerequisite": True,
        "showKnownQueuedDecisions": True,
        "recomputeAfterEachAnswer": True,
        "includeDomainModelingQuestions": True,
    },
}

EXPECTED_PULL_REQUEST_POLICY = {
    "helper": "scripts/draft_delivery.py",
    "scope": "per-changed-repository",
    "trigger": "delivery-approved",
    "ticketDelivery": "local-only",
    "approval": "exact-repository-branch-tip-and-pr-content",
    "completion": "verified-ready-pull-request",
    "recovery": "observe-before-retrying",
    "issueReferences": "exact-live-links-for-covered-local-default-branch-issues",
}
EXPECTED_FEATURE_DELIVERY_POLICY = {
    "helper": "scripts/feature_delivery.py",
    "verification": "exact-all-selected-repository-revisions",
    "acceptance": "independent-implementation-and-quality-per-requirement",
    "approval": "single-batch-plans-and-integration-hash",
    "choices": ["manual", "auto", "defer"],
    "recovery": "preserve-proven-effects-and-revalidate",
    "completion": "manual-ready-auto-merged-or-verified-no-change",
    "autoMerge": {"method": "repository-policy-or-squash", "maxCiRepairs": 3},
    "issueReferences": "consistent-approved-issue-scopes",
}
EXPECTED_DELIVERY_POLICY = {
    "requiresReconciliation": True,
    "pendingChanges": "clean-or-exact-unchanged-baseline-unrelated",
    "residualDisclosure": "path-hunk-hash-in-existing-delivery-gate",
    "residualApproval": "delivery",
    "baselineDriftRoute": "configuration-reconciliation-or-exception",
    "deferredFollowUp": {
        "authority": "exception",
        "artifact": "standalone-github-issue",
        "inParentChildGraph": False,
        "automaticPostMergeBranch": False,
        "laterRun": "origin-pr-merged-and-new-workspace-gate",
    },
}

SHA256 = re.compile(r"^sha256:[0-9a-f]{64}$")
HUNK_HEADER = re.compile(
    rb"^@@ -(?:\d+)(?:,(?:\d+))? \+(?:\d+)(?:,(?:\d+))? @@"
)
SURFACE_ORDER = ("committed", "staged", "unstaged")


class ReconciliationError(Exception):
    """A concrete Feature Run reconciliation instance is invalid."""


def sha256_bytes(value: bytes) -> str:
    return "sha256:" + hashlib.sha256(value).hexdigest()


def git(root: Path, *arguments: str) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(root), *arguments],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise ReconciliationError(f"git {' '.join(arguments)} failed: {detail}")
    return result.stdout


def nul_paths(value: bytes) -> set[str]:
    return {
        item.decode("utf-8", errors="surrogateescape")
        for item in value.split(b"\0")
        if item
    }


def repository_file_bytes(root: Path, relative: str) -> bytes:
    target = root / relative
    try:
        target.lstat()
    except FileNotFoundError:
        return b""
    if target.is_symlink():
        return os.readlink(target).encode("utf-8", errors="surrogateescape")
    if not target.is_file():
        raise ReconciliationError(f"unsupported non-file worktree entry: {relative}")
    return target.read_bytes()


def commit_file_bytes(root: Path, commit: str, relative: str) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(root), "show", f"{commit}:{relative}"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode:
        return b""
    return result.stdout


def path_surfaces(root: Path, base_commit: str) -> dict[str, set[str]]:
    surfaces: dict[str, set[str]] = {}
    commands = {
        "committed": ("diff", "--name-only", "-z", "--no-renames", base_commit, "HEAD", "--"),
        "staged": ("diff", "--cached", "--name-only", "-z", "--no-renames", "HEAD", "--"),
        "unstaged": ("diff", "--name-only", "-z", "--no-renames", "--"),
    }
    for surface, command in commands.items():
        for relative in nul_paths(git(root, *command)):
            surfaces.setdefault(relative, set()).add(surface)
    for relative in nul_paths(git(root, "ls-files", "--others", "--exclude-standard", "-z")):
        surfaces.setdefault(relative, set()).add("untracked")
    return surfaces


def patch_records(value: bytes) -> list[bytes]:
    # Git separates patch records with LF; a bare CR belongs to source content.
    records = value.split(b"\n")
    return [record + b"\n" for record in records[:-1]] + (
        [records[-1]] if records[-1] else []
    )


def hunk_sides(body: bytes) -> tuple[bytes, bytes]:
    before = bytearray()
    after = bytearray()
    previous_prefix = b""
    for line in patch_records(body):
        if line.startswith(b"\\ No newline at end of file"):
            # Git adds a patch-record LF even when the source line has none.
            # The marker applies only to the immediately preceding side(s).
            if previous_prefix in {b" ", b"-"} and before.endswith(b"\n"):
                del before[-1:]
            if previous_prefix in {b" ", b"+"} and after.endswith(b"\n"):
                del after[-1:]
            previous_prefix = b""
            continue
        previous_prefix = line[:1]
        if line.startswith(b" "):
            before.extend(line[1:])
            after.extend(line[1:])
        elif line.startswith(b"-"):
            before.extend(line[1:])
        elif line.startswith(b"+"):
            after.extend(line[1:])
    return bytes(before), bytes(after)


def text_hunks(patch: bytes) -> list[tuple[str, bytes, bytes, bytes]]:
    lines = patch_records(patch)
    results: list[tuple[str, bytes, bytes, bytes]] = []
    index = 0
    occurrence: dict[str, int] = {}
    while index < len(lines):
        match = HUNK_HEADER.match(lines[index])
        if not match:
            index += 1
            continue
        header = lines[index].decode("utf-8", errors="replace").rstrip("\r\n")
        index += 1
        body_start = index
        while index < len(lines) and not HUNK_HEADER.match(lines[index]):
            index += 1
        body = b"".join(lines[body_start:index])
        occurrence[header] = occurrence.get(header, 0) + 1
        identifier = header
        if occurrence[header] > 1:
            identifier = f"{header} #{occurrence[header]}"
        before, after = hunk_sides(body)
        results.append((identifier, body, before, after))
    return results


def origin_fields(origins: set[str]) -> dict[str, Any]:
    ordered = [name for name in (*SURFACE_ORDER, "untracked") if name in origins]
    if len(ordered) == 1:
        return {"surface": ordered[0]}
    return {"surface": "mixed", "origins": ordered}


def git_file_modes(root: Path, base_commit: str) -> dict[str, tuple[bytes, bytes]]:
    records = git(root, "diff", "--raw", "-z", "--no-renames", base_commit, "--").split(b"\0")
    modes: dict[str, tuple[bytes, bytes]] = {}
    for index in range(0, len(records) - 1, 2):
        fields = records[index].split()
        relative = records[index + 1].decode("utf-8", errors="surrogateescape")
        modes[relative] = (fields[0][1:], fields[1])
    return modes


def whole_file_content_hash(mode: bytes, content: bytes) -> str:
    return sha256_bytes(b"git-mode\0" + mode + b"\0" + content)


def file_mode_entry(relative: str, before: bytes, after: bytes) -> dict[str, Any]:
    return {
        "path": relative,
        "hunk": "file-mode",
        "contentHash": sha256_bytes(before + b"\0" + after),
        "beforeHash": sha256_bytes(before),
        "afterHash": sha256_bytes(after),
    }


def emit_reconciliation_view(root: Path, base_commit: str) -> dict[str, Any]:
    root = root.resolve()
    actual_root = Path(
        git(root, "rev-parse", "--show-toplevel").decode().strip()
    ).resolve()
    if actual_root != root:
        raise ReconciliationError(
            f"repository root mismatch: expected {root}, found {actual_root}"
        )
    resolved_base = (
        git(root, "rev-parse", "--verify", f"{base_commit}^{{commit}}").decode().strip()
    )
    git(root, "merge-base", "--is-ancestor", resolved_base, "HEAD")
    surfaces = path_surfaces(root, resolved_base)
    tracked_modes = git_file_modes(root, resolved_base)
    entries: list[dict[str, Any]] = []
    for relative in sorted(tracked_modes):
        before_mode, after_mode = tracked_modes[relative]
        patch = git(
            root,
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-renames",
            "--binary",
            "--unified=0",
            resolved_base,
            "--",
            relative,
        )
        hunks = text_hunks(patch)
        if hunks and b"GIT binary patch" not in patch and b"Binary files " not in patch:
            for identifier, body, before, after in hunks:
                entry = {
                    "path": relative,
                    "hunk": identifier,
                    "contentHash": sha256_bytes(body),
                    "beforeHash": sha256_bytes(before),
                    "afterHash": sha256_bytes(after),
                }
                entry.update(origin_fields(surfaces.get(relative, set())))
                entries.append(entry)
        else:
            before = commit_file_bytes(root, resolved_base, relative)
            after = repository_file_bytes(root, relative)
            entry = {
                "path": relative,
                "hunk": "whole-file",
                "contentHash": whole_file_content_hash(after_mode, after),
                "beforeHash": sha256_bytes(before),
                "afterHash": sha256_bytes(after),
            }
            entry.update(origin_fields(surfaces.get(relative, set())))
            entries.append(entry)
        if before_mode != after_mode:
            entry = file_mode_entry(relative, before_mode, after_mode)
            entry.update(origin_fields(surfaces.get(relative, set())))
            entries.append(entry)
    for relative in sorted(path for path, kinds in surfaces.items() if "untracked" in kinds):
        after = repository_file_bytes(root, relative)
        target = root / relative
        after_mode = (
            b"120000" if target.is_symlink()
            else b"100755" if target.stat().st_mode & 0o111
            else b"100644"
        )
        entries.append(
            {
                "path": relative,
                "hunk": "whole-file",
                "contentHash": whole_file_content_hash(after_mode, after),
                "beforeHash": sha256_bytes(b""),
                "afterHash": sha256_bytes(after),
                "surface": "untracked",
            }
        )
        if after_mode != b"100644":
            entry = file_mode_entry(relative, b"100644", after_mode)
            entry.update(origin_fields({"untracked"}))
            entries.append(entry)
    entries.sort(key=lambda item: (item["path"], item["hunk"]))
    return {"baseCommit": resolved_base, "entries": entries}


def require_mapping(value: object, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ReconciliationError(f"{name} must be an object")
    return value


def require_list(value: object, name: str) -> list[Any]:
    if not isinstance(value, list):
        raise ReconciliationError(f"{name} must be an array")
    return value


def require_string(value: object, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ReconciliationError(f"{name} must be a non-empty string")
    return value


def require_hash(value: object, name: str) -> str:
    digest = require_string(value, name)
    if not SHA256.fullmatch(digest):
        raise ReconciliationError(f"{name} must be a sha256 digest")
    return digest


def reconciliation_entry(value: object, name: str) -> dict[str, Any]:
    entry = require_mapping(value, name)
    require_string(entry.get("path"), f"{name}.path")
    require_string(entry.get("hunk"), f"{name}.hunk")
    require_hash(entry.get("contentHash"), f"{name}.contentHash")
    if "beforeHash" in entry:
        require_hash(entry.get("beforeHash"), f"{name}.beforeHash")
    if "afterHash" in entry:
        require_hash(entry.get("afterHash"), f"{name}.afterHash")
    return entry


def entry_key(entry: dict[str, Any]) -> tuple[str, str]:
    return (entry["path"], entry["hunk"])


def cancelled_chain_anchor(
    root: Path, base_commit: str, key: tuple[str, str],
    live_entries: dict[tuple[str, str], dict[str, Any]],
    baseline_entries: dict[tuple[str, str], dict[str, Any]],
    initial_hash: str,
) -> str:
    """Prove an absent hunk's original and restored sides from repository bytes."""
    relative, identifier = key
    path = Path(relative)
    if (path.is_absolute() or path.as_posix() != relative
            or ".." in path.parts or not path.parts
            or path.parts[0] == ".git"
            or not (root.resolve() / path).parent.resolve().is_relative_to(root.resolve())):
        raise ReconciliationError(f"unsafe cancelled mutation path: {key}")
    tree = git(root, "ls-tree", "-z", base_commit, "--", f":(literal){relative}")
    base_mode = tree.split(b" ", 1)[0] if tree else b"000000"
    if tree and base_mode not in {b"100644", b"100755", b"120000"}:
        raise ReconciliationError(f"unsupported cancelled mutation base entry: {key}")
    before = commit_file_bytes(root, base_commit, relative)
    after = repository_file_bytes(root, relative)
    live_mode = git_file_modes(root, base_commit).get(relative, (base_mode, base_mode))[1]
    target = root / relative
    if base_mode == b"000000" and (target.exists() or target.is_symlink()):
        # An ignored/untracked entry is not a restored absence, even if empty.
        raise ReconciliationError(f"cancelled mutation path was not restored to absence: {key}")
    if identifier == "file-mode":
        if live_mode != base_mode:
            raise ReconciliationError(f"cancelled mutation mode was not restored: {key}")
        # Executable/symlink untracked views use the regular-file default as
        # their initial mode, rather than emitting a creation mode of 000000.
        if base_mode == b"000000" and initial_hash == sha256_bytes(b"100644"):
            return initial_hash
        return sha256_bytes(base_mode)
    if live_mode != base_mode:
        raise ReconciliationError(f"cancelled mutation mode was not restored: {key}")
    if identifier == "whole-file":
        if before != after:
            raise ReconciliationError(f"cancelled whole-file mutation was not restored: {key}")
        return sha256_bytes(before)
    match = re.fullmatch(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: .*)?", identifier)
    if match is None or base_mode not in {b"100644", b"100755"}:
        raise ReconciliationError(f"unanchored or ambiguous cancelled mutation hunk: {key}")
    start, count = int(match[1]), int(match[2] or "1")
    new_start, new_count = int(match[3]), int(match[4] or "1")
    if ((count > 0 and start < 1) or (new_count > 0 and new_start < 1)
            or count == new_count == 0):
        raise ReconciliationError(f"invalid cancelled mutation hunk range: {key}")
    offset = start if count == 0 else start - 1
    end = offset + count
    # A fully restored file anchors the original side even for insertion or
    # deletion. Canonical old/new boundary alignment still excludes shifted
    # identities whose prior coordinate changes are not independently known.
    new_offset = new_start if new_count == 0 else new_start - 1
    if before == after and offset == new_offset:
        lines = patch_records(before)
        if offset > len(lines) or end > len(lines):
            raise ReconciliationError(f"cancelled mutation hunk is outside repository bytes: {key}")
        return sha256_bytes(b"".join(lines[offset:end]))
    # With other live changes, hashes alone cannot map a count-changing or
    # shifted historical identity back to its original coordinates safely.
    if count < 1 or (start, count) != (new_start, new_count):
        raise ReconciliationError(f"shifted cancelled mutation hunk requires independent evidence: {key}")
    for other_key in set(live_entries) | set(baseline_entries):
        if other_key[0] != relative or other_key[1] == "file-mode":
            continue
        other = re.fullmatch(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: .*)?", other_key[1])
        if other is None:
            raise ReconciliationError(f"ambiguous same-file cancelled mutation: {key}")
        other_start, other_count = int(other[1]), int(other[2] or "1")
        other_new_count = int(other[4] or "1")
        other_offset = other_start if other_count == 0 else other_start - 1
        if (other_offset < end and other_offset + other_count > offset
                or other_count == 0 and offset <= other_offset < end
                or other_offset < offset and other_count != other_new_count):
            raise ReconciliationError(f"overlapping or shifted cancelled mutation hunk: {key}")
    before_lines, after_lines = patch_records(before), patch_records(after)
    if end > len(before_lines) or end > len(after_lines):
        raise ReconciliationError(f"cancelled mutation hunk is outside repository bytes: {key}")
    original, restored = b"".join(before_lines[offset:end]), b"".join(after_lines[offset:end])
    if original != restored:
        raise ReconciliationError(f"cancelled mutation hunk was not restored: {key}")
    return sha256_bytes(original)


def committed_entries(root: Path, parent: str, commit: str) -> dict[tuple[str, str], tuple[str, str]]:
    """Read exactly one commit's Git-canonical changed hunk sides and modes."""
    common = ("--no-ext-diff", "--no-textconv", "--no-renames")
    records = git(root, "diff", *common, "--raw", "-z", parent, commit, "--").split(b"\0")
    result = {}
    for index in range(0, len(records) - 1, 2):
        fields = records[index].split()
        relative = records[index + 1].decode("utf-8", errors="surrogateescape")
        before_mode, after_mode = fields[0][1:], fields[1]
        if {before_mode, after_mode} - {b"000000", b"100644", b"100755", b"120000"}:
            raise ReconciliationError("unsupported commit-history path mode")
        patch = git(root, "diff", *common, "--binary", "--unified=0", parent, commit,
                    "--", f":(literal){relative}")
        hunks = text_hunks(patch)
        if hunks and b"GIT binary patch" not in patch and b"Binary files " not in patch:
            for identifier, _, before, after in hunks:
                result[relative, identifier] = (sha256_bytes(before), sha256_bytes(after))
        else:
            before = commit_file_bytes(root, parent, relative)
            after = commit_file_bytes(root, commit, relative)
            result[relative, "whole-file"] = (sha256_bytes(before), sha256_bytes(after))
        if before_mode != after_mode:
            result[relative, "file-mode"] = (sha256_bytes(before_mode), sha256_bytes(after_mode))
    return result


def validate_handoff_bindings(root: Path, instance: dict[str, Any], base: str,
                              events: dict[int, dict[str, Any]], consumed: set[int],
                              commits: list[str], scopes: dict, first_event_by_commit: dict[str, int]) -> None:
    """Bind pre-ticket changes in a retained source checkout to accepted transfers."""
    bindings = require_list(instance.get("handoffBindings", []), "handoffBindings")
    imports = require_list(instance.get("setupReceiptImports"), "setupReceiptImports")
    if not bindings:
        if imports:
            raise ReconciliationError("commit-history imports require a source handoff")
        return
    sys.dont_write_bytecode = True
    helper_dir = Path(__file__).resolve().parents[1] / "skills/ai-workflow/scripts"
    sys.path.insert(0, str(helper_dir))
    try:
        from ticket_handoff import absolute_path, live_file, overlaps, receipt_evidence, source_identity, tree_file
        from ticket_workspace import WorkspaceError, registered_worktrees
        if root not in registered_worktrees(root):
            raise ReconciliationError("handoff integration is not a registered Git worktree")
        common = Path(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
                      .decode().strip()).resolve(strict=True)
        by_sequence = {}
        for value in imports:
            record = require_mapping(value, "handoff receipt import")
            number = record.get("eventSequence")
            if type(number) is not int or number in by_sequence:
                raise ReconciliationError("duplicate or invalid handoff receipt event")
            by_sequence[number] = record
        used_imports = set()
        receipts = {}
        receipt_paths = {}
        receipt_scopes = {}
        bound_paths = {binding["path"].casefold() for binding in instance.get("knowledgeBindings", [])}
        for value in bindings:
            binding = require_mapping(value, "handoff binding")
            source = absolute_path(binding.get("sourceRoot"))
            path = require_string(binding.get("path"), "handoff path")
            ticket = require_string(binding.get("ticket"), "handoff ticket")
            approval = require_string(binding.get("approvalReference"), "handoff approval")
            commit = require_string(binding.get("commit"), "handoff commit")
            sequence = require_list(binding.get("eventSequences"), "handoff event sequences")
            if (binding.get("sourceHead") != base or overlaps(source, root)
                    or source_identity(source, base) != common):
                raise ReconciliationError("handoff source checkout identity/base drift")
            if (path.casefold() in bound_paths or not sequence
                    or any(type(n) is not int or n not in events or n in consumed for n in sequence)
                    or sequence != sorted(set(sequence))):
                raise ReconciliationError("invalid or duplicate handoff path/event")
            bound_paths.add(path.casefold())
            if commit not in scopes or scopes[commit][1:3] != (ticket, approval):
                raise ReconciliationError("handoff lacks matching accepted commit and approval")
            parent, _, _, diff = scopes[commit]
            if (not any(key[0] == path for key in diff)
                    or any(key[0] == path for previous in commits[:commits.index(commit)]
                           for key in scopes[previous][3])):
                raise ReconciliationError("handoff path changed before its approved transfer")
            before = tree_file(source, base, path)
            after = live_file(source, path)
            if (before == after or tree_file(root, parent, path) != before
                    or tree_file(root, commit, path) != after
                    or git(source, "diff", "--cached", "--name-only", "-z", "--", f":(literal){path}")):
                raise ReconciliationError("handoff bytes, mode, source index or commit drift")
            chain = [events[n] for n in sequence]
            first_commit_sequence = first_event_by_commit[commit]
            category = chain[0]["provenance"]
            if (sequence[-1] >= first_commit_sequence
                    or category not in {"project knowledge", "setup/configuration"}
                    or any(e["path"] != path or e["provenance"] != category
                           or e.get("ticket") not in (None, ticket) or e.get("commit") is not None
                           or e.get("baseline") is not None for e in chain)):
                raise ReconciliationError("handoff event path, provenance, authority or order mismatch")
            if category == "setup/configuration":
                if len(chain) != 1 or chain[0]["hunk"] != "whole-file" or chain[0]["stage"] != "repository-setup":
                    raise ReconciliationError("setup handoff must bind one receipt file mutation")
                record = by_sequence.get(sequence[0], {})
                token = require_string(binding.get("receiptPlanToken"), "handoff receipt plan token")
                key = source, record.get("receiptPath"), token
                if key not in receipts:
                    receipts[key] = receipt_evidence(source, record.get("receiptPath"), token)
                    receipt_paths[key] = set()
                    receipt_scopes[key] = (commit, ticket, approval)
                if receipt_scopes[key] != (commit, ticket, approval):
                    raise ReconciliationError("setup receipt must resolve in one accepted blocker commit")
                checksum, mutations = receipts[key]
                mutation = mutations.get(path, {})
                event = chain[0]
                if (record.get("evidenceOnly") is not True or record.get("approvalAuthority") is not False
                        or record.get("receiptChecksum") != checksum
                        or record.get("terminalHash") != event["afterHash"]
                        or mutation.get("existed") != (before[0] != "000000")
                        or after[0] != (before[0] if before[0] != "000000" else "100644")
                        or mutation.get("beforeHash") != event["beforeHash"]
                        or mutation.get("afterHash") != event["afterHash"]
                        or event["beforeHash"] != sha256_bytes(before[1])
                        or event["afterHash"] != sha256_bytes(after[1])):
                    raise ReconciliationError("setup handoff receipt and file hashes differ")
                receipt_paths[key].add(path)
                used_imports.add(sequence[0])
            else:
                if any(e["stage"] != "grill" for e in chain):
                    raise ReconciliationError("knowledge handoff requires Grill events")
                if any(n in by_sequence for n in sequence) or binding.get("receiptPlanToken") is not None:
                    raise ReconciliationError("knowledge handoff cannot claim a receipt")
                chains = {}
                for event in chain:
                    chains.setdefault(event["hunk"], []).append(event)
                if set(chains) == {"whole-file"}:
                    expected = {"whole-file": (sha256_bytes(before[1]), sha256_bytes(after[1]))}
                else:
                    expected = {e["hunk"]: (e["beforeHash"], e["afterHash"])
                                for e in emit_reconciliation_view(source, base)["entries"]
                                if e["path"] == path}
                if set(chains) != set(expected):
                    raise ReconciliationError("knowledge handoff does not cover exact source hunks")
                for hunk, history in chains.items():
                    if ((history[0]["beforeHash"], history[-1]["afterHash"]) != expected[hunk]
                            or any(a["afterHash"] != b["beforeHash"] for a, b in zip(history, history[1:]))):
                        raise ReconciliationError("knowledge handoff hash chain differs from source")
            consumed.update(sequence)
        if used_imports != set(by_sequence) or any(receipt_paths[key] != set(mutations)
                                                   for key, (_, mutations) in receipts.items()):
            raise ReconciliationError("handoff omitted a receipt import or mutation")
    except (WorkspaceError, OSError, ValueError, KeyError, TypeError) as error:
        raise ReconciliationError(f"invalid handoff evidence: {error}") from error
    finally:
        sys.path.remove(str(helper_dir))


def validate_ticket_quality(attempt: dict, checks: list) -> None:
    axes = [attempt.get(key) for key in ("standardsReview", "specReview")]
    if axes == ["deferred-to-feature-review"] * 2:
        for check in checks:
            if (check.get("kind") == "focused" and check.get("assessor") == "quality"
                    and check["command"].strip() and check["outcome"] == "pass"
                    and isinstance(check.get("evidence"), str) and check["evidence"].strip()):
                return
        raise ReconciliationError("deferred review requires independent focused Quality evidence")

    # Preserve historical ticket records only when both original reviews passed.
    for review in axes:
        passed = (review == "pass" or isinstance(review, str) and review.startswith("pass:"))
        if isinstance(review, dict):
            passed = review.get("outcome") == "pass"
        if not passed:
            raise ReconciliationError("commit-history requires a consistent ticket review pair")


def validate_committed_history(root: Path, instance: dict[str, Any], base: str,
                               baseline: dict[str, Any], events: dict[int, dict[str, Any]]) -> None:
    """Prove shifted commit-relative identities without changing their recorded coordinates."""
    root = root.resolve()
    empty_hashes = dict.fromkeys(("staged", "unstaged", "untracked"), sha256_bytes(b""))
    if (baseline["entries"] or baseline.get("pendingDiffHashes") != empty_hashes
            or pending_diff_hashes(root) != empty_hashes):
        raise ReconciliationError("commit-history evidence requires clean baseline and live surfaces")
    # Imported receipt events require explicit retained-source handoff evidence.
    if instance.get("approvedAlternatives", []):
        raise ReconciliationError("commit-history evidence does not cover Exception alternatives")
    flags = git(root, "ls-files", "-v", "-z").split(b"\0")
    if any(flag and (flag[:1].islower() or flag[:1] == b"S") for flag in flags):
        raise ReconciliationError("commit-history evidence requires visible tracked files")
    if git(root, "replace", "-l"):
        raise ReconciliationError("commit-history evidence cannot use Git replacement objects")

    history = require_list(instance.get("commitHistory"), "commitHistory")
    rounds = require_list(instance.get("roundLedger"), "roundLedger")
    commits = git(root, "rev-list", "--reverse", "--first-parent", f"{base}..HEAD").decode().splitlines()
    if len(commits) != len(history):
        raise ReconciliationError("commit-history coverage must match every commit")
    parent = base
    consumed: set[int] = set()
    scopes = {}
    first_event_by_commit = {}
    previous_event = 0
    for actual, value in zip(commits, history):
        record = require_mapping(value, "commitHistory record")
        ticket = require_string(record.get("ticket"), "commitHistory.ticket")
        approval = require_string(record.get("approvalReference"), "commitHistory.approvalReference")
        if not approval.strip():
            raise ReconciliationError("commit-history approval reference is blank")
        require_string(record.get("commit"), "commitHistory.commit")
        require_string(record.get("baseline"), "commitHistory.baseline")
        parents = git(root, "rev-list", "--parents", "-n", "1", actual).decode().split()
        if (record["commit"] != actual or record["baseline"] != parent
                or parents != [actual, parent]):
            raise ReconciliationError("commit-history must bind exact contiguous single-parent commits")
        matching = [v for v in rounds if isinstance(v, dict)
                    and v.get("sequence") == record.get("roundSequence")]
        if len(matching) != 1 or type(record.get("roundSequence")) is not int:
            raise ReconciliationError("commit-history requires a unique accepted round")
        attempt = matching[0]
        round_ticket = str(attempt.get("ticket"))
        if round_ticket.isdecimal():
            round_ticket = "#" + round_ticket
        # Historical rounds may omit outcome. Concrete accepted commit, check
        # and review evidence below still must verify independently.
        if (attempt.get("scope") != "ticket" or round_ticket != ticket
                or attempt.get("baseline") != parent
                or attempt.get("commit") != actual or attempt.get("outcome", "pass") != "pass"):
            raise ReconciliationError("commit-history approval and accepted round do not bind the commit")
        checks = require_list(attempt.get("checks"), "accepted round checks")
        if not any(isinstance(c, dict) and c.get("outcome") == "pass" for c in checks):
            raise ReconciliationError("commit-history accepted round has no passing check")
        for check in checks:
            check = require_mapping(check, "accepted round check")
            require_string(check.get("command"), "accepted round check command")
            if check.get("outcome") == "not-applicable":
                require_string(check.get("reason"), "accepted round check reason")
            elif check.get("outcome") != "pass":
                raise ReconciliationError("commit-history accepted round has failing checks")
        validate_ticket_quality(attempt, checks)
        expected = committed_entries(root, parent, actual)
        # Existing records are implicit groups of commit-tagged events. An
        # accepted commit can also bind already-recorded worker actions by
        # their original sequence numbers, without editing the prior events.
        tagged = [sequence for sequence, event in events.items() if event.get("commit") == actual]
        sequences = require_list(record.get("eventSequences", tagged), "commit-history event sequences")
        if (not sequences or any(type(seq) is not int or seq not in events for seq in sequences)
                or sequences != sorted(set(sequences)) or set(tagged) - set(sequences)):
            raise ReconciliationError("commit-history event sequences are missing, unordered or duplicated")
        actual_events = {}
        for sequence in sequences:
            event = events[sequence]
            event_commit = event.get("commit")
            event_parent = event.get("baseline")
            if (event_commit not in (None, actual) or event_parent not in (None, parent)
                    or (event_commit == actual and event_parent != parent)
                    or event.get("ticket") != ticket
                    or event["provenance"] != "ticket-owned" or event["stage"] != "ticket-work"
                    or sequence <= previous_event or sequence in consumed):
                raise ReconciliationError("commit-history event authority, order or baseline mismatch")
            key = entry_key(event)
            before, after = event["beforeHash"], event["afterHash"]
            if key in actual_events:
                initial, terminal = actual_events[key]
                if terminal != before:
                    raise ReconciliationError("commit-history action hash chain is broken")
                actual_events[key] = (initial, after)
            else:
                actual_events[key] = (before, after)
            consumed.add(sequence)
            previous_event = sequence
        if not expected or expected != actual_events:
            raise ReconciliationError("commit-history diff and mutation ledger do not match")
        first_event_by_commit[actual] = sequences[0]
        scopes[actual] = (parent, ticket, approval, expected)
        parent = actual

    bindings = require_list(instance.get("knowledgeBindings", []), "knowledgeBindings")
    bound_paths = set()
    for value in bindings:
        binding = require_mapping(value, "knowledge binding")
        path = require_string(binding.get("path"), "knowledge binding path")
        commit = require_string(binding.get("commit"), "knowledge binding commit")
        ticket = require_string(binding.get("ticket"), "knowledge binding ticket")
        approval = require_string(binding.get("approvalReference"), "knowledge binding approval")
        snapshot = Path(require_string(binding.get("snapshotPath"), "knowledge binding snapshot"))
        sequences = require_list(binding.get("eventSequences"), "knowledge binding sequences")
        if (path in bound_paths or not sequences
                or any(type(seq) is not int or seq not in events or seq in consumed for seq in sequences)
                or sequences != sorted(set(sequences))):
            raise ReconciliationError("invalid or duplicate knowledge binding sequence")
        bound_paths.add(path)
        if commit not in scopes or scopes[commit][1:3] != (ticket, approval):
            raise ReconciliationError("knowledge binding lacks matching approved commit")
        parent, _, _, diff = scopes[commit]
        # A pending whole-file Grill artifact cannot share its path with
        # intervening committed history, even if a later commit removed it.
        previous_commits = commits[:commits.index(commit)]
        if any(key[0] == path for previous in previous_commits for key in scopes[previous][3]):
            raise ReconciliationError("knowledge binding path changed before its approved addition")
        if (not any(key[0] == path for key in diff)
                or git(root, "ls-tree", "-z", base, "--", f":(literal){path}")
                or git(root, "ls-tree", "-z", parent, "--", f":(literal){path}")
                or not git(root, "ls-tree", "-z", commit, "--", f":(literal){path}")):
            raise ReconciliationError("knowledge binding must name a newly added path")
        if (snapshot.is_absolute() or ".." in snapshot.parts
                or snapshot.parts[:2] != (".agents", "runs")):
            raise ReconciliationError("knowledge snapshot must be repository-local ignored runtime evidence")
        target = root / snapshot
        if (target.resolve() != target or not target.is_file()
                or git(root, "ls-files", "-z", "--", f":(literal){snapshot.as_posix()}")):
            raise ReconciliationError("missing, tracked or unsafe knowledge snapshot")
        git(root, "check-ignore", "--", snapshot.as_posix())
        chain = [events[sequence] for sequence in sequences]
        if any(event["path"] != path or event["hunk"] != "whole-file"
               or event["stage"] != "grill" or event["provenance"] != "project knowledge"
               or event.get("ticket") not in (None, ticket) or event.get("commit") is not None
               or event.get("baseline") is not None for event in chain):
            raise ReconciliationError("knowledge binding does not cover whole-file Grill history")
        first_commit_sequence = first_event_by_commit[commit]
        if (sequences[-1] >= first_commit_sequence
                or chain[0]["beforeHash"] != sha256_bytes(b"")
                or any(a["afterHash"] != b["beforeHash"] for a, b in zip(chain, chain[1:]))
                or chain[-1]["afterHash"] != sha256_bytes(target.read_bytes())):
            raise ReconciliationError("knowledge snapshot does not anchor the complete historical hash chain")
        consumed.update(sequences)
    validate_handoff_bindings(root, instance, base, events, consumed, commits, scopes, first_event_by_commit)
    if consumed != set(events):
        raise ReconciliationError("unexplained commit-history or knowledge mutation event")


def validate_reconciliation_instance(root: Path, instance_path: Path) -> None:
    try:
        instance = require_mapping(
            json.loads(instance_path.read_text(encoding="utf-8")), "reconciliation"
        )
    except (OSError, json.JSONDecodeError) as error:
        raise ReconciliationError(f"cannot read reconciliation instance: {error}") from error
    baseline = require_mapping(instance.get("workspaceBaseline"), "workspaceBaseline")
    base_commit = require_string(baseline.get("baseCommit"), "workspaceBaseline.baseCommit")
    live = emit_reconciliation_view(root, base_commit)
    resolved_instance_base = (
        git(root, "rev-parse", "--verify", f"{base_commit}^{{commit}}").decode().strip()
    )
    if live["baseCommit"] != resolved_instance_base:
        raise ReconciliationError("workspace baseline commit does not resolve consistently")

    baseline_entries: dict[tuple[str, str], dict[str, Any]] = {}
    baseline_values = require_list(baseline.get("entries"), "workspaceBaseline.entries")
    for index, value in enumerate(baseline_values):
        entry = reconciliation_entry(value, f"workspaceBaseline.entries[{index}]")
        key = entry_key(entry)
        if key in baseline_entries:
            raise ReconciliationError(f"duplicate workspace baseline entry: {key}")
        baseline_entries[key] = entry

    live_entries: dict[tuple[str, str], dict[str, Any]] = {}
    for value in live["entries"]:
        key = entry_key(value)
        if key in live_entries:
            raise ReconciliationError(f"duplicate live current-view entry: {key}")
        live_entries[key] = value

    events = require_list(instance.get("mutationLedger"), "mutationLedger")
    event_by_sequence: dict[int, dict[str, Any]] = {}
    chains: dict[tuple[str, str], list[dict[str, Any]]] = {}
    required_fields = set(EXPECTED_MUTATION_LEDGER_POLICY["eventRequiredFields"])
    categories = set(EXPECTED_MUTATION_LEDGER_POLICY["provenanceCategories"])
    for index, value in enumerate(events, start=1):
        event = require_mapping(value, f"mutationLedger[{index - 1}]")
        missing = required_fields - set(event)
        if missing:
            raise ReconciliationError(
                f"mutation event {index} is missing fields: {sorted(missing)}"
            )
        if event.get("sequence") != index:
            raise ReconciliationError(
                "mutation ledger sequence must be contiguous, ordered, and start at 1"
            )
        if event.get("provenance") not in categories:
            raise ReconciliationError(f"mutation event {index} has invalid provenance")
        stage = require_string(event.get("stage"), f"mutationLedger[{index - 1}].stage")
        if stage not in EXPECTED_STATES:
            raise ReconciliationError(f"mutation event {index} references an unknown stage")
        ticket = event.get("ticket")
        if ticket is not None and (not isinstance(ticket, str) or not ticket):
            raise ReconciliationError(f"mutation event {index} has an invalid ticket")
        require_string(event.get("path"), f"mutationLedger[{index - 1}].path")
        require_string(event.get("hunk"), f"mutationLedger[{index - 1}].hunk")
        require_hash(event.get("beforeHash"), f"mutationLedger[{index - 1}].beforeHash")
        require_hash(event.get("afterHash"), f"mutationLedger[{index - 1}].afterHash")
        event_by_sequence[index] = event
        chains.setdefault(entry_key(event), []).append(event)

    if "commitHistory" in instance:
        validate_committed_history(root, instance, resolved_instance_base, baseline, event_by_sequence)
        return

    alternatives = require_list(instance.get("approvedAlternatives", []), "approvedAlternatives")
    alternative_sequences: set[int] = set()
    for index, value in enumerate(alternatives):
        alternative = require_mapping(value, f"approvedAlternatives[{index}]")
        sequence = alternative.get("eventSequence")
        if not isinstance(sequence, int) or sequence not in event_by_sequence:
            raise ReconciliationError(f"approved alternative {index} references an unknown event")
        if sequence in alternative_sequences:
            raise ReconciliationError(f"duplicate approved alternative event: {sequence}")
        if alternative.get("authority") != "exception":
            raise ReconciliationError("approved alternative requires Exception authority")
        require_string(
            alternative.get("approvalReference"),
            f"approvedAlternatives[{index}].approvalReference",
        )
        event = event_by_sequence[sequence]
        if event["provenance"] not in {"setup/configuration", "project knowledge"}:
            raise ReconciliationError(
                "approved alternative applies only to setup/configuration or project knowledge"
            )
        if event["ticket"] is not None:
            raise ReconciliationError("approved alternative is only needed when ticket is null")
        alternative_sequences.add(sequence)

    for event in events:
        provenance = event["provenance"]
        sequence = event["sequence"]
        if provenance == "ticket-owned" and event["ticket"] is None:
            raise ReconciliationError("ticket-owned mutation requires an approved ticket")
        if (
            provenance in {"setup/configuration", "project knowledge"}
            and event["ticket"] is None
            and sequence not in alternative_sequences
        ):
            raise ReconciliationError(
                f"{provenance} mutation requires a ticket or approved Exception alternative"
            )
        if provenance == "pre-existing unrelated":
            key = entry_key(event)
            baseline_entry = baseline_entries.get(key)
            live_entry = live_entries.get(key)
            if event["ticket"] is not None:
                raise ReconciliationError("pre-existing unrelated mutation cannot claim a ticket")
            if (
                baseline_entry is None
                or live_entry is None
                or baseline_entry["contentHash"] != live_entry["contentHash"]
                or event["beforeHash"] != live_entry["afterHash"]
                or event["afterHash"] != live_entry["afterHash"]
            ):
                raise ReconciliationError(
                    "pre-existing unrelated provenance must bind an unchanged baseline hunk"
                )

    imports = require_list(instance.get("setupReceiptImports"), "setupReceiptImports")
    imported_sequences: set[int] = set()
    for index, value in enumerate(imports):
        receipt = require_mapping(value, f"setupReceiptImports[{index}]")
        sequence = receipt.get("eventSequence")
        if not isinstance(sequence, int) or sequence not in event_by_sequence:
            raise ReconciliationError(f"setup receipt import {index} references an unknown event")
        if sequence in imported_sequences:
            raise ReconciliationError(f"duplicate setup receipt import event: {sequence}")
        imported_sequences.add(sequence)
        if receipt.get("evidenceOnly") is not True:
            raise ReconciliationError("setup receipt import must be evidence-only")
        if receipt.get("approvalAuthority") is not False:
            raise ReconciliationError("setup receipt import cannot grant approval authority")
        receipt_path_value = require_string(
            receipt.get("receiptPath"), f"setupReceiptImports[{index}].receiptPath"
        )
        receipt_path = Path(receipt_path_value)
        if (
            receipt_path.is_absolute()
            or ".." in receipt_path.parts
            or receipt_path.parts[:2] != (".agents", "setup")
        ):
            raise ReconciliationError(
                "setup receipt import must reference a repository-local .agents/setup path"
            )
        setup_root = (root.resolve() / ".agents" / "setup").resolve()
        target = (root.resolve() / receipt_path).resolve()
        if setup_root not in target.parents or not target.is_file():
            raise ReconciliationError("setup receipt import references a missing or unsafe file")
        receipt_checksum = require_hash(
            receipt.get("receiptChecksum"),
            f"setupReceiptImports[{index}].receiptChecksum",
        )
        if receipt_checksum != sha256_bytes(target.read_bytes()):
            raise ReconciliationError("setup receipt reference checksum drift")
        terminal_hash = require_hash(
            receipt.get("terminalHash"), f"setupReceiptImports[{index}].terminalHash"
        )
        event = event_by_sequence[sequence]
        if event["provenance"] != "setup/configuration":
            raise ReconciliationError("setup receipt import must bind a setup/configuration event")
        if terminal_hash != event["afterHash"]:
            raise ReconciliationError(
                "setup receipt terminal hash does not bind the imported event"
            )

    setup_sequences = {
        event["sequence"]
        for event in events
        if event["provenance"] == "setup/configuration"
    }
    if setup_sequences != imported_sequences:
        raise ReconciliationError("every setup/configuration event requires one receipt import")

    for key, chain in chains.items():
        live_entry = live_entries.get(key)
        baseline_entry = baseline_entries.get(key)
        if live_entry is None:
            if baseline_entry is not None:
                raise ReconciliationError(f"baseline hunk is missing or changed: {key}")
            if len(chain) < 2:
                raise ReconciliationError(f"mutation chain has no live current-view hunk: {key}")
            anchor = cancelled_chain_anchor(
                root, resolved_instance_base, key, live_entries, baseline_entries,
                chain[0]["beforeHash"],
            )
            # Retain every historical event; only its net-zero current view is
            # absent. Endpoint equality alone cannot establish this anchor.
            live_entry = {"beforeHash": anchor, "afterHash": anchor}
        expected_initial = (
            baseline_entry.get("afterHash", baseline_entry["contentHash"])
            if baseline_entry is not None
            else live_entry["beforeHash"]
        )
        anchored = chain[0]["beforeHash"] == expected_initial
        if baseline_entry is not None and not anchored:
            # Imported setup can predate capture: bind its terminal state to the
            # baseline, then continue any later events without replaying setup.
            for event in chain:
                if event["sequence"] not in imported_sequences:
                    break
                if event["afterHash"] == expected_initial:
                    anchored = True
                    break
        if not anchored:
            raise ReconciliationError(
                f"mutation chain is not anchored at the Feature Run baseline: {key}"
            )
        for previous, current in zip(chain, chain[1:]):
            if previous["afterHash"] != current["beforeHash"]:
                raise ReconciliationError(f"broken mutation hash chain: {key}")
        if chain[-1]["afterHash"] != live_entry["afterHash"]:
            raise ReconciliationError(
                f"mutation terminal hash does not match live current view: {key}"
            )

    for key, baseline_entry in baseline_entries.items():
        live_entry = live_entries.get(key)
        if live_entry is None:
            raise ReconciliationError(f"baseline hunk is missing or changed: {key}")
        if key not in chains and baseline_entry["contentHash"] != live_entry["contentHash"]:
            raise ReconciliationError(f"unchanged baseline hunk drifted: {key}")

    for key in live_entries:
        if key not in baseline_entries and key not in chains:
            raise ReconciliationError(f"unexplained live hunk has no mutation event: {key}")


def pending_diff_hashes(root: Path) -> dict[str, str]:
    """Bind index and worktree separately, including cancelling staged changes."""
    if git(root, "ls-files", "--unmerged", "-z"):
        raise ReconciliationError("Delivery requires a resolved index without merge conflicts")
    common = ("--no-ext-diff", "--no-textconv", "--no-renames", "--binary", "--unified=0")
    untracked = bytearray()
    for path in sorted(nul_paths(git(root, "ls-files", "--others", "--exclude-standard", "-z"))):
        target = root / path
        mode = b"120000" if target.is_symlink() else (
            b"100755" if target.stat().st_mode & 0o111 else b"100644"
        )
        content = repository_file_bytes(root, path)
        untracked.extend(path.encode("utf-8", errors="surrogateescape") + b"\0" + mode + b"\0")
        untracked.extend(str(len(content)).encode() + b"\0" + content)
    return {
        "staged": sha256_bytes(git(root, "diff", "--cached", *common, "HEAD", "--")),
        "unstaged": sha256_bytes(git(root, "diff", *common, "--")),
        "untracked": sha256_bytes(bytes(untracked)),
    }


def emit_delivery_view(root: Path) -> dict[str, Any]:
    view = emit_reconciliation_view(root, "HEAD")
    view["pendingDiffHashes"] = pending_diff_hashes(root)
    return view


def validate_delivery_instance(root: Path, instance_path: Path) -> None:
    # A caller's cached success flag never replaces live reconciliation.
    validate_reconciliation_instance(root, instance_path)
    instance = json.loads(instance_path.read_text(encoding="utf-8"))
    delivery = require_mapping(instance.get("delivery"), "delivery")
    if delivery.get("configurationReconciled") is not True:
        raise ReconciliationError("Delivery requires successful configuration reconciliation")
    baseline = instance["workspaceBaseline"]
    baseline_entries = {entry_key(item): item for item in baseline["entries"]}
    pending = emit_delivery_view(root)
    disclosure = require_list(delivery.get("residualBaselineEntries"), "delivery.residualBaselineEntries")
    disclosed: dict[tuple[str, str], dict[str, Any]] = {}
    for index, value in enumerate(disclosure):
        entry = reconciliation_entry(value, f"delivery.residualBaselineEntries[{index}]")
        if entry_key(entry) in disclosed:
            raise ReconciliationError("duplicate Delivery residual disclosure")
        disclosed[entry_key(entry)] = entry
    pending_entries = {entry_key(item): item for item in pending["entries"]}
    if set(disclosed) != set(pending_entries):
        raise ReconciliationError("Delivery residual disclosure must match every pending hunk")
    for key, entry in pending_entries.items():
        original = baseline_entries.get(key)
        if original is None or original["contentHash"] != entry["contentHash"]:
            raise ReconciliationError("Delivery pending mutation is not unchanged baseline unrelated work")
        if disclosed[key]["contentHash"] != entry["contentHash"]:
            raise ReconciliationError("Delivery residual disclosure hash drift")
        if any(entry_key(event) == key and event["provenance"] != "pre-existing unrelated"
               for event in instance["mutationLedger"]):
            raise ReconciliationError("Delivery residual mutation has run-owned provenance")
    empty_hash = sha256_bytes(b"")
    dirty = any(value != empty_hash for value in pending["pendingDiffHashes"].values())
    if dirty:
        original_hashes = require_mapping(baseline.get("pendingDiffHashes"), "workspaceBaseline.pendingDiffHashes")
        if original_hashes != pending["pendingDiffHashes"]:
            raise ReconciliationError("Delivery index/worktree surfaces changed from baseline")
        if not pending_entries:
            raise ReconciliationError("Delivery has cancelling staged/unstaged mutations without baseline hunks")


def validate_deferred_follow_up(instance_path: Path) -> None:
    try:
        follow_up = require_mapping(json.loads(instance_path.read_text(encoding="utf-8")), "deferredFollowUp")
    except (OSError, json.JSONDecodeError) as error:
        raise ReconciliationError(f"cannot read deferred follow-up: {error}") from error
    for field, expected in {
        "state": "exception", "authority": "exception",
        "artifact": "standalone-github-issue", "inParentChildGraph": False,
        "automaticPostMergeBranch": False,
        "laterRun": "origin-pr-merged-and-new-workspace-gate",
    }.items():
        if follow_up.get(field) != expected or (
            isinstance(expected, bool) and follow_up.get(field) is not expected
        ):
            raise ReconciliationError(f"deferred follow-up has invalid {field}")
    for field in ("approvalReference", "originatingFeature", "reason"):
        require_string(follow_up.get(field), f"deferredFollowUp.{field}")
    mutations = require_list(follow_up.get("mutations"), "deferredFollowUp.mutations")
    if not mutations:
        raise ReconciliationError("deferred follow-up requires exact mutation evidence")
    keys: set[tuple[str, str]] = set()
    for index, value in enumerate(mutations):
        entry = reconciliation_entry(value, f"deferredFollowUp.mutations[{index}]")
        if entry.get("provenance") not in {"setup/configuration", "project knowledge"}:
            raise ReconciliationError("deferred follow-up requires configuration provenance")
        if entry_key(entry) in keys:
            raise ReconciliationError("duplicate deferred follow-up mutation")
        keys.add(entry_key(entry))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    parser.add_argument("--repository-root", type=Path)
    parser.add_argument("--baseline")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--emit-reconciliation-view", action="store_true")
    actions.add_argument("--reconciliation", type=Path)
    actions.add_argument("--emit-delivery-view", action="store_true")
    actions.add_argument("--delivery", type=Path)
    actions.add_argument("--deferred-follow-up", type=Path)
    args = parser.parse_args()
    model = json.loads(args.model.read_text(encoding="utf-8"))
    errors: list[str] = []
    raw_states = model.get("states", [])
    states = set(raw_states)
    terminal = set(model.get("terminalStates", []))
    if model.get("version") != 3:
        errors.append("state model version must be 3")
    if model.get("initialState") != "repository-setup":
        errors.append("initial state must be repository-setup")
    if states != EXPECTED_STATES:
        errors.append("state inventory differs from the v1 contract")
    if len(states) != len(raw_states):
        errors.append("state inventory contains duplicates")
    if terminal != TERMINAL or not terminal <= states:
        errors.append("terminal states must be complete, cancelled, and blocked")

    raw_stage_skills = model.get("stageSkills", {})
    if not isinstance(raw_stage_skills, dict):
        errors.append("stageSkills must be an object")
        stage_skills = {}
    else:
        stage_skills = {
            state: tuple(skills) if isinstance(skills, list) else ()
            for state, skills in raw_stage_skills.items()
        }
    if stage_skills != EXPECTED_STAGE_SKILLS:
        errors.append("stage-Skill registry differs from the workflow contract")
    unknown_skill_states = set(stage_skills) - states
    if unknown_skill_states:
        errors.append(f"stage Skills reference unknown states: {sorted(unknown_skill_states)}")
    invalid_skill_names = sorted({
        repr(skill)
        for skills in stage_skills.values()
        for skill in skills
        if not isinstance(skill, str) or not skill
    })
    if invalid_skill_names:
        errors.append(f"stage Skills contain invalid names: {invalid_skill_names}")

    transition_items = model.get("transitions", [])
    edges = {
        (item.get("from"), item.get("event"), item.get("to"), item.get("gate"), item.get("automatic"))
        for item in transition_items
    }
    if len(edges) != len(transition_items):
        errors.append("transition graph contains duplicate edges")
    if edges != EXPECTED_EDGES:
        errors.append(f"transition graph differs from v1 contract; missing={sorted(EXPECTED_EDGES - edges, key=str)} extra={sorted(edges - EXPECTED_EDGES, key=str)}")
    if any(source in terminal for source, *_ in edges):
        errors.append("terminal states must not have outgoing transitions")

    interruptions = model.get("interruptions", {})
    expected_interrupt_sources = states - terminal - {"exception"}
    if set(interruptions.get("from", [])) != expected_interrupt_sources or interruptions.get("to") != "exception":
        errors.append("every nonterminal work state must be interruptible to exception")

    termination = model.get("termination", {})
    if termination != {
        "from": "any-nonterminal-state",
        "events": ["cancel", "genuine-blocker"],
        "to": ["cancelled", "blocked"],
    }:
        errors.append("termination policy differs from v1 contract")

    if model.get("qualityPolicy") != EXPECTED_QUALITY_POLICY:
        errors.append("quality policy differs from the v1 contract")
    if json.dumps(model.get("schedulingPolicy"), sort_keys=True) != json.dumps(EXPECTED_SCHEDULING_POLICY, sort_keys=True):
        errors.append("ticket scheduling policy differs from the workflow contract")
    if model.get("multiRepositoryPolicy") != EXPECTED_MULTI_REPOSITORY_POLICY:
        errors.append("multi-repository policy differs from the workflow contract")
    if model.get("homePermissionPolicy") != EXPECTED_HOME_PERMISSION_POLICY:
        errors.append("Home operation permission policy differs from the workflow contract")
    if model.get("ticketWorkspacePolicy") != EXPECTED_TICKET_WORKSPACE_POLICY:
        errors.append("ticket workspace policy differs from the workflow contract")
    if model.get("conflictPolicy") != EXPECTED_CONFLICT_POLICY:
        errors.append("conflict resolution policy differs from the workflow contract")
    if json.dumps(model.get("retryPolicy"), sort_keys=True) != json.dumps(EXPECTED_RETRY_POLICY, sort_keys=True):
        errors.append("retry policy differs from the workflow contract")
    if model.get("roundLedgerPolicy") != EXPECTED_ROUND_LEDGER_POLICY:
        errors.append("round ledger policy differs from the workflow contract")
    if model.get("workspaceBaselinePolicy") != EXPECTED_WORKSPACE_BASELINE_POLICY:
        errors.append("workspace baseline policy differs from the workflow contract")
    if model.get("mutationLedgerPolicy") != EXPECTED_MUTATION_LEDGER_POLICY:
        errors.append("mutation ledger policy differs from the workflow contract")
    if model.get("reconciliationPolicy") != EXPECTED_RECONCILIATION_POLICY:
        errors.append("reconciliation policy differs from the workflow contract")
    if model.get("projectResolver") != "../setup-matt-pocock-skills/scripts/resolve_project.py":
        errors.append("project resolver must use the bundled Setup helper")
    if model.get("projectPolicy") != {
        "helper": "../setup-matt-pocock-skills/scripts/discover_project_policy.py",
        "selectionField": "projectPolicies",
        "source": "agents-with-legacy-contract-compatibility",
        "authorization": "evidence-only",
    }:
        errors.append("project policy must use the bundled read-only discovery helper")
    if not (Path(__file__).resolve().parent.parent /
            "skills/setup-matt-pocock-skills/scripts/discover_project_policy.py").is_file():
        errors.append("project policy discovery helper is missing")
    if model.get("runVersionPolicy") != {
        "helper": "scripts/run_version.py", "checkpointField": "workflowVersion",
        "selection": "complete-retained-package", "newRunPreflight": "preflight",
        "authorization": "evidence-only",
    }:
        errors.append("Run version policy differs from the workflow contract")
    if not (Path(__file__).resolve().parent.parent / "skills/ai-workflow/scripts/run_version.py").is_file():
        errors.append("Run version helper is missing")
    evidence_helper = "scripts/verification_evidence.py"
    if model.get("verificationEvidence") != {
        "helper": evidence_helper, "scope": "same-run", "release": "always-fresh"
    } or not (Path(__file__).resolve().parent.parent / "skills/ai-workflow" / evidence_helper).is_file():
        errors.append("missing or invalid verification evidence policy")
    if model.get("sharedHarness") != "references/harness.md":
        errors.append("shared harness must resolve to references/harness.md")
    if model.get("branchNamingPolicy") != EXPECTED_BRANCH_NAMING_POLICY:
        errors.append("branch naming policy differs from the workflow contract")
    if model.get("interactionPolicy") != EXPECTED_INTERACTION_POLICY:
        errors.append("interaction policy differs from the workflow contract")
    if "draftDeliveryPolicy" in model or model.get("pullRequestPolicy") != EXPECTED_PULL_REQUEST_POLICY:
        errors.append("pull request policy differs from the workflow contract")
    recovery_helper = "scripts/downstream_recovery.py"
    if model.get("downstreamRecoveryPolicy") != {
        "helper": recovery_helper, "maxRetries": 3, "rollback": "repository-only-reviewed-pr",
        "failedChecks": "evidenced-run-retry", "versionSelection": "verified-repository-binding",
    } or not (Path(__file__).resolve().parent.parent / "skills/ai-workflow" / recovery_helper).is_file():
        errors.append("missing or invalid downstream recovery policy")
    downstream_helper = "scripts/downstream_delivery.py"
    if model.get("downstreamDeliveryPolicy") != {
        "helper": downstream_helper, "trigger": "approved", "authority": "one-exact-batch",
        "recovery": "observe-each-repository", "completion": "verified-merge",
    } or not (Path(__file__).resolve().parent.parent / "skills/ai-workflow" / downstream_helper).is_file():
        errors.append("missing or invalid downstream delivery policy")
    plan_helper = "scripts/downstream_plan.py"
    if model.get("downstreamPlanPolicy") != {
        "helper": plan_helper, "trigger": "activation-verified", "approval": "one-exact-batch",
        "empty": "no-pr", "readOnly": True,
    } or not (Path(__file__).resolve().parent.parent / "skills/ai-workflow" / plan_helper).is_file():
        errors.append("missing or invalid downstream batch planner")
    inventory_helper = "scripts/home_migration.py"
    if model.get("downstreamInventoryPolicy") != {
        "helper": inventory_helper, "argument": "--inventory", "trigger": "activation-verified",
        "scope": "launch-home-and-registered-authorized-descendants", "readOnly": True,
    } or not (Path(__file__).resolve().parent.parent / "skills/ai-workflow" / inventory_helper).is_file():
        errors.append("missing or invalid downstream inventory policy")
    activation_helper = "scripts/product_activation.py"
    if model.get("productActivationPolicy") != {
        "helper": activation_helper, "trigger": "release-verified",
        "authority": "product-activation-authority", "retainRunBindings": True,
    } or not (Path(__file__).resolve().parent.parent / "skills/ai-workflow" / activation_helper).is_file():
        errors.append("missing or invalid product activation policy")
    release_helper = "scripts/product_release.py"
    if model.get("productReleasePolicy") != {
        "helper": release_helper, "repository": "pong1013/ai-workflow",
        "authority": "product-release-authority", "verification": "always-fresh"
    } or not (Path(__file__).resolve().parent.parent / "skills/ai-workflow" / release_helper).is_file():
        errors.append("missing or invalid product release policy")
    if model.get("issueRepairPolicy") != {"helper": "scripts/issue_repair.py", "trigger": ["merged", "resume"], "authority": "issue-repair-authority"}:
        errors.append("issue repair policy differs from the workflow contract")
    if model.get("featureDeliveryPolicy") != EXPECTED_FEATURE_DELIVERY_POLICY:
        errors.append("feature delivery policy differs from the workflow contract")
    if model.get("deliveryPolicy") != EXPECTED_DELIVERY_POLICY:
        errors.append("delivery policy differs from the workflow contract")

    authorities = {}
    for item in model.get("authorities", []):
        identifier = item.get("id")
        if identifier in authorities:
            errors.append(f"duplicate authority: {identifier}")
        authorities[identifier] = (item.get("kind"), tuple(item.get("requires", [])))
    if authorities != EXPECTED_AUTHORITIES:
        errors.append("authority registry differs from v1 contract")
    authority_ids = set(authorities)
    dangling_gates = {edge[3] for edge in edges if edge[3] is not None} - authority_ids
    if dangling_gates:
        errors.append(f"transition gates do not resolve: {sorted(dangling_gates)}")
    for identifier, (kind, requires) in authorities.items():
        if kind in {"composite", "alternative"} and (
            not requires or set(requires) - authority_ids or identifier in requires
        ):
            errors.append(f"{kind} authority does not resolve: {identifier}")
        if kind == "alternative" and len(set(requires)) < 2:
            errors.append(f"alternative authority needs at least two choices: {identifier}")

    operation_items = model.get("externalOperations", [])
    operations = set()
    operation_states: set[str] = set()
    for item in operation_items:
        has_state = "state" in item
        has_states = "states" in item
        if has_state == has_states:
            errors.append(
                f"external operation must declare exactly one of state or states: {item.get('operation')}"
            )
            continue
        if has_states:
            raw_states = item.get("states")
            if (
                not isinstance(raw_states, list)
                or not raw_states
                or any(not isinstance(state, str) or not state for state in raw_states)
            ):
                errors.append(f"external operation states must be a non-empty list: {item.get('operation')}")
                continue
            normalized_state: str | tuple[str, ...] = tuple(raw_states)
            operation_states.update(raw_states)
        else:
            normalized_state = item.get("state")
            if not isinstance(normalized_state, str) or not normalized_state:
                errors.append(f"external operation state must be a non-empty string: {item.get('operation')}")
                continue
            operation_states.add(normalized_state)
        operations.add((item.get("operation"), normalized_state, item.get("authorizedBy")))
    if len(operations) != len(operation_items):
        errors.append("external operations contain duplicates")
    if operations != EXPECTED_OPERATIONS:
        errors.append("external-operation authorization differs from v1 contract")
    dangling_operation_states = operation_states - states
    if dangling_operation_states:
        errors.append(f"external operations reference unknown states: {sorted(dangling_operation_states)}")
    dangling_operation_authorities = {authority for _, _, authority in operations} - authority_ids
    if dangling_operation_authorities:
        errors.append(f"operation authorities do not resolve: {sorted(dangling_operation_authorities)}")
    if errors:
        for error in errors:
            print(f"State model validation error: {error}")
        raise SystemExit(1)
    try:
        if args.deferred_follow_up is not None:
            if args.repository_root is not None or args.baseline is not None:
                parser.error("--deferred-follow-up validates a publication draft without repository options")
            validate_deferred_follow_up(args.deferred_follow_up)
            print("Deferred configuration follow-up structure validation passed; approval must be resolved by controller")
            return
        if args.emit_reconciliation_view:
            if args.repository_root is None or args.baseline is None:
                parser.error(
                    "--emit-reconciliation-view requires --repository-root and --baseline"
                )
            print(
                json.dumps(
                    emit_reconciliation_view(args.repository_root, args.baseline),
                    indent=2,
                    sort_keys=True,
                )
            )
            return
        if args.emit_delivery_view:
            if args.repository_root is None or args.baseline is not None:
                parser.error("--emit-delivery-view requires --repository-root and uses HEAD")
            print(json.dumps(emit_delivery_view(args.repository_root), indent=2, sort_keys=True))
            return
        if args.delivery is not None:
            if args.repository_root is None or args.baseline is not None:
                parser.error("--delivery requires --repository-root; baseline comes from instance")
            validate_delivery_instance(args.repository_root, args.delivery)
            print("Feature Run reconciled Delivery validation passed")
            return
        if args.reconciliation is not None:
            if args.repository_root is None:
                parser.error("--reconciliation requires --repository-root")
            if args.baseline is not None:
                parser.error("--baseline is read from the reconciliation instance")
            validate_reconciliation_instance(args.repository_root, args.reconciliation)
            print("Feature Run configuration reconciliation passed")
            return
        if args.repository_root is not None or args.baseline is not None:
            parser.error(
                "--repository-root/--baseline require --emit-reconciliation-view or --reconciliation"
            )
    except ReconciliationError as error:
        print(f"Configuration reconciliation error: {error}", file=sys.stderr)
        raise SystemExit(1) from error
    print("Workflow state model validation passed")


if __name__ == "__main__":
    main()
