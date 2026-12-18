"""Validate repository-qualified early Draft PR and final delivery plans without network writes."""

import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "skills/ai-workflow/scripts/draft_delivery.py"
MODEL = ROOT / "skills/ai-workflow/references/state-machine.json"
VALIDATOR = ROOT / "scripts/validate_state_machine.py"
FIRST = "a" * 40
FINAL = "b" * 40


def approved(plan):
    return {
        "reference": "current-task approved exact operation",
        "planHash": "sha256:" + hashlib.sha256(
            json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    }


def draft_instance():
    plan = {
        "phase": "draft", "repository": "example/backend", "remote": "origin",
        "branch": "feature/oauth", "base": "main", "tip": FIRST,
        "title": "OAuth", "body": "Initial verified scope",
        "previousRemoteTip": None, "draftNumber": None,
        "previousTitle": None, "previousBody": None,
    }
    return {
        "plan": plan,
        "approval": approved(plan),
        "evidence": {
            "repository": plan["repository"], "branch": plan["branch"],
            "tip": FIRST, "acceptedIntegratedTicket": "example/backend#22",
            "acceptedCommit": FIRST, "acceptedReachable": True,
            "cleanOrExactBaseline": True, "configurationReconciled": False,
            "featureVerified": False,
        },
        "remote": {
            "repository": plan["repository"], "remote": plan["remote"],
            "branch": plan["branch"], "tip": None, "pullRequest": None,
        },
    }


def pull_request(plan, number=17, draft=True):
    return {
        "number": number, "repository": plan["repository"],
        "branch": plan["branch"], "base": plan["base"], "tip": plan["tip"],
        "title": plan["title"], "body": plan["body"], "state": "OPEN",
        "draft": draft,
    }


def final_instance():
    instance = draft_instance()
    old = instance["plan"].copy()
    instance["plan"].update(
        phase="final", tip=FINAL, title="OAuth completed",
        body="Final verified scope", previousRemoteTip=FIRST, draftNumber=17,
        previousTitle=old["title"], previousBody=old["body"],
    )
    instance["approval"] = approved(instance["plan"])
    instance["evidence"].update(
        tip=FINAL, configurationReconciled=True, featureVerified=True
    )
    instance["remote"].update(tip=FIRST, pullRequest=pull_request(old))
    return instance


class DraftDeliveryAcceptance(unittest.TestCase):
    def invoke(self, instance, action=None, valid=True):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "instance.json"
            path.write_text(json.dumps(instance))
            before = path.read_bytes()
            result = subprocess.run(
                [sys.executable, str(HELPER), str(path)],
                capture_output=True, text=True,
            )
            self.assertEqual(path.read_bytes(), before)
            self.assertNotIn("Traceback", result.stderr)
            self.assertEqual(result.returncode == 0, valid, result.stdout + result.stderr)
            if valid:
                self.assertEqual(json.loads(result.stdout)["action"], action)

    def test_draft_requires_its_own_approval_and_accepted_integrated_ticket(self):
        instance = draft_instance()
        instance["approval"] = None
        self.invoke(instance, "approval-required")
        instance["approval"] = approved(instance["plan"])
        self.invoke(instance, "push")
        for name, value in (
            ("acceptedReachable", False), ("acceptedIntegratedTicket", ""),
            ("cleanOrExactBaseline", False), ("tip", FINAL),
            ("repository", "example/frontend"), ("branch", "feature/other"),
        ):
            with self.subTest(name=name):
                changed = copy.deepcopy(instance)
                changed["evidence"][name] = value
                self.invoke(changed, valid=False)

    def test_approval_binds_repository_branch_tip_and_exact_body(self):
        base = draft_instance()
        for name, value in (
            ("repository", "example/frontend"), ("remote", "upstream"),
            ("branch", "feature/different"), ("base", "release"),
            ("tip", FINAL), ("title", "Edited title"), ("body", "Edited body"),
        ):
            with self.subTest(name=name):
                changed = copy.deepcopy(base)
                changed["plan"][name] = value
                self.invoke(changed, valid=False)

    def test_partial_push_resumes_and_prevents_duplicate_draft(self):
        instance = draft_instance()
        instance["remote"]["tip"] = FIRST
        self.invoke(instance, "create-draft")
        instance["remote"]["pullRequest"] = pull_request(instance["plan"])
        self.invoke(instance, "complete")
        for name, value in (
            ("draft", False), ("state", "MERGED"), ("branch", "feature/different"),
            ("base", "release"), ("title", "Other"), ("body", "Other"),
        ):
            with self.subTest(name=name):
                changed = copy.deepcopy(instance)
                changed["remote"]["pullRequest"][name] = value
                self.invoke(changed, valid=False)

    def test_unknown_remote_changes_fail_even_when_plan_hash_matches(self):
        instance = draft_instance()
        for name, value in (
            ("tip", FINAL), ("repository", "example/frontend"),
            ("remote", "upstream"), ("branch", "feature/different"),
        ):
            with self.subTest(name=name):
                changed = copy.deepcopy(instance)
                changed["remote"][name] = value
                self.invoke(changed, valid=False)

    def test_incomplete_remote_observation_cannot_authorize_a_creation(self):
        instance = draft_instance()
        for key in ("tip", "pullRequest"):
            changed = copy.deepcopy(instance)
            del changed["remote"][key]
            with self.subTest(missing=key):
                self.invoke(changed, valid=False)

    def test_final_delivery_requires_fresh_approval_and_final_evidence(self):
        instance = final_instance()
        instance["approval"] = draft_instance()["approval"]
        self.invoke(instance, valid=False)
        instance["approval"] = None
        self.invoke(instance, "approval-required")
        instance["approval"] = approved(instance["plan"])
        self.invoke(instance, "push")
        for name in ("featureVerified", "configurationReconciled"):
            changed = copy.deepcopy(instance)
            changed["evidence"][name] = False
            self.invoke(changed, valid=False)

    def test_final_delivery_recovers_each_observed_operation(self):
        instance = final_instance()
        instance["remote"]["tip"] = FINAL
        self.invoke(instance, "wait-for-pr-tip")
        instance["remote"]["pullRequest"]["tip"] = FINAL
        self.invoke(instance, "update-draft")
        instance["remote"]["pullRequest"].update(
            title=instance["plan"]["title"], body=instance["plan"]["body"]
        )
        self.invoke(instance, "mark-ready")
        instance["remote"]["pullRequest"]["draft"] = False
        self.invoke(instance, "complete")

    def test_final_rejects_an_unapproved_draft_change_or_wrong_pr(self):
        instance = final_instance()
        for name, value in (
            ("number", 99), ("repository", "example/frontend"),
            ("body", "Unexpected edit"), ("title", "Unexpected edit"),
            ("base", "release"), ("draft", False),
        ):
            with self.subTest(name=name):
                changed = copy.deepcopy(instance)
                changed["remote"]["pullRequest"][name] = value
                self.invoke(changed, valid=False)

    def test_model_requires_distinct_draft_authority_from_final_delivery(self):
        model = json.loads(MODEL.read_text())
        draft_operations = [
            item for item in model["externalOperations"]
            if item["authorizedBy"] == "draft-pr"
        ]
        self.assertGreaterEqual(len(draft_operations), 2)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.json"
            for authority in ("ticket-breakdown", "delivery"):
                modified = copy.deepcopy(model)
                for item in modified["externalOperations"]:
                    if item["authorizedBy"] == "draft-pr":
                        item["authorizedBy"] = authority
                path.write_text(json.dumps(modified))
                result = subprocess.run(
                    [sys.executable, str(VALIDATOR), str(path)],
                    capture_output=True, text=True,
                )
                self.assertNotEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
