"""Validate repository-qualified formal PR creation and legacy draft recovery without network writes."""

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


def new_pr_instance():
    plan = {
        "phase": "final", "repository": "example/backend", "remote": "origin",
        "branch": "feature/oauth", "base": "main", "tip": FIRST,
        "title": "OAuth", "body": "Initial verified scope",
        "previousRemoteTip": None, "draftNumber": None,
        "previousTitle": None, "previousBody": None,
    }
    plan["defaultBranch"] = "main"
    plan["issueReferences"] = [
        {"issue": "example/backend#22", "requiredRepositories": ["example/backend"], "coveredByTip": True}
    ]
    plan["body"] += "\n\n## Issue references\n\nCloses example/backend#22"
    return {
        "plan": plan,
        "approval": approved(plan),
        "evidence": {
            "repository": plan["repository"], "branch": plan["branch"],
            "tip": FIRST, "acceptedIntegratedTicket": "example/backend#22",
            "acceptedCommit": FIRST, "acceptedReachable": True,
            "nonClosingCommitMessages": True, "defaultBranch": "main",
            "approvedIssues": ["example/backend#22"],
            "issueReferences": copy.deepcopy(plan["issueReferences"]),
            "cleanOrExactBaseline": True, "configurationReconciled": True,
            "featureVerified": True, "allTicketsIntegrated": True,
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
        "closingIssuesReferences": [line[7:] for line in plan["body"].splitlines()
                                    if line.startswith("Closes ")],
    }


def final_instance():
    instance = new_pr_instance()
    old = instance["plan"].copy()
    old["body"] = old["body"].replace("Closes ", "Refs ")
    instance["plan"].update(
        phase="final", tip=FINAL, title="OAuth completed",
        body="Final verified scope\n\n## Issue references\n\nCloses example/backend#22", previousRemoteTip=FIRST, draftNumber=17,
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

    def issue_scope(self, mode):
        instance = new_pr_instance() if mode == "new" else final_instance()
        plan = instance["plan"]
        plan["issueReferences"] = [
            {"issue": "example/home#22",
             "requiredRepositories": ["example/backend", "example/frontend"], "coveredByTip": True},
            {"issue": "example/backend#22",
             "requiredRepositories": ["example/backend"], "coveredByTip": True},
            {"issue": "example/backend#23",
             "requiredRepositories": ["example/backend"], "coveredByTip": False},
        ]
        plan["body"] = ("Verified scope\n\n## Issue references\n\n"
                        "Refs example/home#22\nCloses example/backend#22\nRefs example/backend#23")
        instance["evidence"]["issueReferences"] = copy.deepcopy(plan["issueReferences"])
        instance["evidence"]["approvedIssues"] = [r["issue"] for r in plan["issueReferences"]]
        instance["approval"] = approved(plan)
        return instance

    def test_same_tip_draft_requires_all_seven_actual_links(self):
        data = final_instance()
        plan, pull = data["plan"], data["remote"]["pullRequest"]
        issues = [f"example/backend#{n}" for n in range(13, 20)]
        plan["issueReferences"] = [
            {"issue": issue, "requiredRepositories": [plan["repository"]], "coveredByTip": True}
            for issue in issues
        ]
        data["evidence"].update(acceptedIntegratedTicket=issues[1], approvedIssues=issues,
                                issueReferences=copy.deepcopy(plan["issueReferences"]))
        plan["previousRemoteTip"] = data["remote"]["tip"] = pull["tip"] = FINAL
        plan["draftNumber"] = pull["number"] = 20
        plan["previousBody"] = pull["body"] = "Accepted\n\n## Issue references\n\n" + "\n".join(
            "Refs " + issue for issue in issues)
        plan["body"] = plan["previousBody"].replace("Refs ", "Closes ")
        data["approval"] = approved(plan)
        self.invoke(data, "update-draft")
        pull["closingIssuesReferences"] = [issues[0]]
        self.invoke(data, valid=False)
        pull.update(title=plan["title"], body=plan["body"])
        for links in (None, [], issues[1:], issues + issues[:1], issues + ["example/home#13"]):
            pull["closingIssuesReferences"] = links
            self.invoke(data, valid=False)
        pull["closingIssuesReferences"] = issues[::-1]
        self.invoke(data, "mark-ready")
        pull["draft"] = False
        self.invoke(data, "complete")
        del pull["closingIssuesReferences"]
        self.invoke(data, valid=False)

    def test_graph_omissions_prior_draft_drift_and_untyped_evidence_block(self):
        for mutation in ("missing", "empty", "ticket", "coverage", "prior", "default"):
            with self.subTest(mutation=mutation):
                data = final_instance()
                plan, evidence = data["plan"], data["evidence"]
                if mutation == "missing":
                    evidence["approvedIssues"].append("example/backend#23")
                elif mutation == "empty":
                    plan["issueReferences"] = evidence["issueReferences"] = evidence["approvedIssues"] = []
                    plan["body"] = "No references"
                elif mutation == "ticket":
                    evidence["acceptedIntegratedTicket"] = "example/other#22"
                elif mutation == "coverage":
                    evidence["issueReferences"][0]["coveredByTip"] = 1
                elif mutation == "prior":
                    plan["previousBody"] += "\nRefs example/backend#23"
                    data["remote"]["pullRequest"]["body"] = plan["previousBody"]
                else:
                    evidence["defaultBranch"] = "trunk"
                data["approval"] = approved(plan)
                self.invoke(data, valid=False)

    def test_foreign_tracker_and_nondefault_base_stay_nonclosing(self):
        for foreign in (True, False):
            data = self.issue_scope("new")
            plan = data["plan"]
            if foreign:
                plan["issueReferences"][2].update(issue="example/other#23", coveredByTip=True)
                plan["body"] = plan["body"].replace("example/backend#23", "example/other#23")
                issue = "example/other#23"
            else:
                plan["defaultBranch"] = data["evidence"]["defaultBranch"] = "trunk"
                issue = "example/backend#22"
                plan["body"] = plan["body"].replace("Closes ", "Refs ")
            data["evidence"]["issueReferences"] = copy.deepcopy(plan["issueReferences"])
            data["evidence"]["approvedIssues"] = [r["issue"] for r in plan["issueReferences"]]
            data["approval"] = approved(plan)
            self.invoke(data, "push")
            plan["body"] = plan["body"].replace("Refs " + issue, "Closes " + issue)
            data["approval"] = approved(plan)
            self.invoke(data, valid=False)

    def test_final_closes_only_fully_covered_single_pr_scope(self):
        final = self.issue_scope("legacy")
        self.invoke(final, "push")
        for old, new in (("Refs example/home#22", "Closes example/home#22"),
                         ("Refs example/backend#23", "Fixes example/backend#23"),
                         ("Closes example/backend#22", "Closes #22"),
                         ("Closes example/backend#22", "Closes example/frontend#22"),
                         ("Refs example/home#22", "Resolves https://github.com/example/home/issues/22")):
            with self.subTest(new=new):
                changed = copy.deepcopy(final)
                changed["plan"]["body"] = changed["plan"]["body"].replace(old, new)
                changed["approval"] = approved(changed["plan"])
                self.invoke(changed, valid=False)

    def test_old_draft_approval_cannot_trigger_publication(self):
        data = new_pr_instance()
        data["plan"]["phase"] = "draft"
        data["approval"] = approved(data["plan"])
        self.invoke(data, valid=False)

    def test_final_recovers_late_legacy_draft_even_at_same_tip(self):
        data = final_instance()
        data["plan"]["previousRemoteTip"] = FINAL
        data["remote"]["tip"] = data["remote"]["pullRequest"]["tip"] = FINAL
        data["approval"] = None
        self.invoke(data, "approval-required")
        data["approval"] = approved(data["plan"])
        self.invoke(data, "update-draft")

    def test_extra_and_legacy_closing_text_is_rejected_even_when_exactly_approved(self):
        for mode in ("new", "legacy"):
            base = self.issue_scope(mode)
            for key, text in (("title", "OAuth resolves #22"),
                              ("body", "Fixes https://github.com/example/home/issues/22\n\n" + base["plan"]["body"]),
                              ("body", "Closes example/home#22")):
                with self.subTest(mode=mode, key=key, text=text):
                    changed = copy.deepcopy(base)
                    changed["plan"][key] = text
                    changed["approval"] = approved(changed["plan"])
                    self.invoke(changed, valid=False)
        final = self.issue_scope("legacy")
        final["plan"]["previousBody"] = "Older draft resolves example/home#22"
        final["remote"]["pullRequest"]["body"] = final["plan"]["previousBody"]
        final["approval"] = approved(final["plan"])
        self.invoke(final, valid=False)

    def test_untyped_duplicate_or_missing_reference_scope_fails(self):
        base = self.issue_scope("legacy")
        for mutation in ("missing", "duplicate", "scope-empty", "scope-duplicate",
                         "unqualified", "boolean-string", "wrong-repo"):
            with self.subTest(mutation=mutation):
                changed = copy.deepcopy(base)
                refs = changed["plan"]["issueReferences"]
                if mutation == "missing":
                    del changed["plan"]["issueReferences"]
                elif mutation == "duplicate":
                    refs.append(refs[0].copy())
                elif mutation == "scope-empty":
                    refs[1]["requiredRepositories"] = []
                elif mutation == "scope-duplicate":
                    refs[1]["requiredRepositories"].append("example/backend")
                elif mutation == "unqualified":
                    refs[1]["issue"] = "#22"
                elif mutation == "boolean-string":
                    refs[1]["coveredByTip"] = "true"
                else:
                    refs[1]["requiredRepositories"] = ["example/frontend"]
                changed["evidence"]["issueReferences"] = copy.deepcopy(changed["plan"].get("issueReferences", []))
                changed["approval"] = approved(changed["plan"])
                self.invoke(changed, valid=False)

    def test_new_and_legacy_require_verified_nonclosing_commit_messages(self):
        for mode in ("new", "legacy"):
            for value in (False, None, "true"):
                with self.subTest(mode=mode, value=value):
                    changed = self.issue_scope(mode)
                    if value is None:
                        del changed["evidence"]["nonClosingCommitMessages"]
                    else:
                        changed["evidence"]["nonClosingCommitMessages"] = value
                    self.invoke(changed, valid=False)

    def test_reference_scope_must_match_verified_issue_graph(self):
        final = self.issue_scope("legacy")
        final["evidence"]["issueReferences"][1]["coveredByTip"] = False
        self.invoke(final, valid=False)
        for value in (None, []):
            with self.subTest(omittedScope=value):
                changed = self.issue_scope("legacy")
                if value is None:
                    del changed["plan"]["issueReferences"]
                else:
                    changed["plan"]["issueReferences"] = value
                changed["plan"]["body"] = "Final verified scope"
                changed["approval"] = approved(changed["plan"])
                self.invoke(changed, valid=False)


    def test_first_push_requires_final_approval_and_all_tickets(self):
        instance = new_pr_instance()
        instance["approval"] = None
        self.invoke(instance, "approval-required")
        instance["approval"] = approved(instance["plan"])
        self.invoke(instance, "push")
        for name, value in (
            ("allTicketsIntegrated", False), ("featureVerified", False),
            ("configurationReconciled", False), ("acceptedReachable", False), ("acceptedIntegratedTicket", ""),
            ("cleanOrExactBaseline", False), ("tip", FINAL),
            ("repository", "example/frontend"), ("branch", "feature/other"),
        ):
            with self.subTest(name=name):
                changed = copy.deepcopy(instance)
                changed["evidence"][name] = value
                self.invoke(changed, valid=False)

    def test_approval_binds_repository_branch_tip_and_exact_body(self):
        base = new_pr_instance()
        for name, value in (
            ("repository", "example/frontend"), ("remote", "upstream"),
            ("branch", "feature/different"), ("base", "release"),
            ("tip", FINAL), ("title", "Edited title"), ("body", "Edited body"),
        ):
            with self.subTest(name=name):
                changed = copy.deepcopy(base)
                changed["plan"][name] = value
                self.invoke(changed, valid=False)

    def test_partial_push_resumes_and_prevents_duplicate_formal_pr(self):
        instance = new_pr_instance()
        instance["remote"]["tip"] = FIRST
        self.invoke(instance, "create-pr")
        instance["remote"]["pullRequest"] = pull_request(instance["plan"], draft=False)
        self.invoke(instance, "complete")
        for name, value in (
            ("draft", True), ("state", "MERGED"), ("branch", "feature/different"),
            ("base", "release"), ("title", "Other"), ("body", "Other"),
        ):
            with self.subTest(name=name):
                changed = copy.deepcopy(instance)
                changed["remote"]["pullRequest"][name] = value
                self.invoke(changed, valid=False)

    def test_unknown_remote_changes_fail_even_when_plan_hash_matches(self):
        instance = new_pr_instance()
        for name, value in (
            ("tip", FINAL), ("repository", "example/frontend"),
            ("remote", "upstream"), ("branch", "feature/different"),
        ):
            with self.subTest(name=name):
                changed = copy.deepcopy(instance)
                changed["remote"][name] = value
                self.invoke(changed, valid=False)

    def test_incomplete_remote_observation_cannot_authorize_a_creation(self):
        instance = new_pr_instance()
        for key in ("tip", "pullRequest"):
            changed = copy.deepcopy(instance)
            del changed["remote"][key]
            with self.subTest(missing=key):
                self.invoke(changed, valid=False)

    def test_final_delivery_requires_fresh_approval_and_final_evidence(self):
        instance = final_instance()
        instance["approval"] = new_pr_instance()["approval"]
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
            title=instance["plan"]["title"], body=instance["plan"]["body"],
            closingIssuesReferences=["example/backend#22"]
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

    def test_model_keeps_ticket_work_local_and_rejects_early_publication(self):
        model = json.loads(MODEL.read_text())
        self.assertNotIn("draft-pr", {row["id"] for row in model["authorities"]})
        self.assertNotIn("draftDeliveryPolicy", model)
        operations = {row["operation"]: row for row in model["externalOperations"]}
        self.assertNotIn("push-draft-branch", operations)
        for name in ("push-feature-branch", "create-pull-request", "update-pull-request",
                     "mark-pull-request-ready"):
            self.assertEqual(operations[name]["state"], "delivery-approved")
            self.assertEqual(operations[name]["authorizedBy"], "delivery")
        for mutation in ("restore-draft-policy", "early-creation", "unsafe-links"):
            invalid = copy.deepcopy(model)
            if mutation == "restore-draft-policy":
                invalid["draftDeliveryPolicy"] = {"trigger": "first-accepted-integrated-ticket"}
            elif mutation == "early-creation":
                create = next(row for row in invalid["externalOperations"]
                              if row["operation"] == "create-pull-request")
                create.update(state="ticket-commit", authorizedBy="ticket-breakdown")
            else:
                invalid["pullRequestPolicy"]["issueReferences"] = "close-multi-repo-parent"
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "model.json"
                path.write_text(json.dumps(invalid))
                result = subprocess.run([sys.executable, str(VALIDATOR), str(path)],
                                        capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
