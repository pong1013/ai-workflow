"""Validate combined revision evidence and a single Final PR Gate."""

import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
from draft_delivery_acceptance import approved, final_instance, pull_request


ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "skills/ai-workflow/scripts/feature_delivery.py"
MODEL = ROOT / "skills/ai-workflow/references/state-machine.json"
VALIDATOR = ROOT / "scripts/validate_state_machine.py"


def hash_text(value):
    return "sha256:" + hashlib.sha256(value.encode()).hexdigest()


def repository_scope(name, *, changed=True):
    delivery = final_instance() if changed else None
    tip = "b" * 40 if changed else "c" * 40
    if changed:
        for section in ("plan", "evidence", "remote"):
            delivery[section]["repository"] = name
        delivery["evidence"]["acceptedIntegratedTicket"] = f"{name}#22"
        delivery["remote"]["pullRequest"]["repository"] = name
        delivery["plan"]["mergePolicy"] = {
            "method": "squash", "requiredMethod": None, "allowedMethods": ["squash", "merge"],
            "ciConfigured": True, "repairs": 0,
        }
        for field in ("plan", "evidence"):
            delivery[field]["issueReferences"][0].update(issue=f"{name}#22", requiredRepositories=[name])
        delivery["evidence"]["approvedIssues"] = [f"{name}#22"]
        for field in ("body", "previousBody"):
            delivery["plan"][field] = delivery["plan"][field].replace("example/backend", name)
        delivery["remote"]["pullRequest"]["body"] = delivery["plan"]["previousBody"]
        delivery["approval"] = None
    review = ({"outcome": "pass"} if changed else
              {"outcome": "not-applicable", "reason": "Pinned revision has no owned diff"})
    scope = {
        "repository": name,
        "tip": tip,
        "diffHash": hash_text(f"{name} diff" if changed else ""),
        "changed": changed,
        "configurationReconciled": True,
        "featureVerified": True,
        "verificationEvidence": hash_text(f"{name} exact verification"),
        "standardsReview": dict(review),
        "specReview": dict(review),
        "delivery": delivery,
    }
    if not changed:
        scope["unchangedVerified"] = True
    return scope


def instance():
    repositories = [repository_scope("example/backend"),
                    repository_scope("example/frontend")]
    data = {
        "requirements": ["Accept valid tokens", "Reject expired tokens"],
        "selectedRepositories": [x["repository"] for x in repositories],
        "repositories": repositories,
        "integration": {
            "revisions": [{k: x[k] for k in ("repository", "tip", "diffHash", "verificationEvidence")}
                          for x in repositories],
            "checks": [{"command": "make integration",
                        "outcome": "pass", "evidence": "integration-output"}],
            "independentReview": True,
        },
    }
    accept(data)
    return data


def accept(data):
    fields = ("repository", "tip", "diffHash", "verificationEvidence",
              "changed", "standardsReview", "specReview")
    candidate = {
        "requirements": data["requirements"],
        "repositories": [{k: scope[k] for k in fields}
                         for scope in sorted(data["repositories"], key=lambda x: x["repository"])],
        "checks": data["integration"]["checks"],
        "independentReview": True,
    }
    candidate_hash = hash_text(json.dumps(candidate, sort_keys=True, separators=(",", ":")))
    data["acceptance"] = {
        role: {"agent": agent, "candidateHash": candidate_hash,
               "results": [{"requirement": requirement, "outcome": "pass",
                            "evidence": f"{agent} report {index}"}
                           for index, requirement in enumerate(data["requirements"])]}
        for role, agent in (("implementation", "alice"), ("quality", "bob"))
    }


def ready(scope):
    delivery = scope["delivery"]
    delivery["remote"]["tip"] = scope["tip"]
    delivery["remote"]["pullRequest"] = pull_request(delivery["plan"], draft=False)


class FeatureDeliveryAcceptance(unittest.TestCase):
    def invoke(self, data, valid=True):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "instance.json"
            path.write_text(json.dumps(data))
            before = path.read_bytes()
            result = subprocess.run([sys.executable, str(HELPER), str(path)],
                                    capture_output=True, text=True)
            self.assertEqual(path.read_bytes(), before)
            self.assertNotIn("Traceback", result.stderr)
            self.assertEqual(result.returncode == 0, valid, result.stdout + result.stderr)
            return json.loads(result.stdout) if valid else None

    def authorize(self, data, mode="manual"):
        preview = self.invoke(data)
        data["decision"] = {"mode": mode, "reference": "explicit batch decision",
                            "batchHash": preview["decisionHashes"][mode]}
        return preview["integrationHash"]

    def test_issue_grant_needs_explicit_approved_scope_and_verified_ready_prs(self):
        data = self.shared_issue_instance()
        for scope in data["repositories"]:
            scope["delivery"]["plan"]["issueRepair"] = {
                "parent": "example/home#22", "ids": {"example/home#22": 10,
                    "example/backend#22": 11, "example/frontend#22": 12}}
        self.authorize(data)
        self.assertIsNone(self.invoke(data).get("issueGrant"))
        for scope in data["repositories"]:
            ready(scope)
        grant = self.invoke(data)["issueGrant"]
        self.assertEqual(grant["issues"]["example/home#22"]["required"], ["example/backend", "example/frontend"])
        self.assertEqual(grant["issues"]["example/frontend#22"]["id"], 12)
        data["repositories"][0]["delivery"]["plan"]["issueRepair"]["ids"]["example/home#22"] = 999
        self.assertIsNone(self.invoke(data).get("issueGrant"))

    def shared_issue_instance(self):
        data = instance()
        for scope in data["repositories"]:
            name = scope["repository"]
            delivery = scope["delivery"]
            refs = [
                {"issue": "example/home#22",
                 "requiredRepositories": ["example/backend", "example/frontend"],
                 "coveredByTip": True},
                {"issue": f"{name}#22", "requiredRepositories": [name], "coveredByTip": True},
            ]
            delivery["plan"]["issueReferences"] = refs
            delivery["plan"]["body"] = (
                f"Verified scope\n\n## Issue references\n\nRefs example/home#22\nCloses {name}#22")
            delivery["evidence"]["issueReferences"] = copy.deepcopy(refs)
            delivery["evidence"]["approvedIssues"] = [r["issue"] for r in refs]
        return data

    def test_shared_issue_required_on_every_changed_repository(self):
        data = self.shared_issue_instance()
        data["repositories"][1] = repository_scope("example/frontend")
        self.invoke(data, valid=False)

    def test_final_aggregate_requires_consistent_shared_issue_scope(self):
        data = self.shared_issue_instance()
        self.authorize(data)
        for scope in data["repositories"]:
            ready(scope)
        self.assertTrue(self.invoke(data)["complete"])

        for mutation in ("contradictory", "unselected", "unsafe-body"):
            with self.subTest(mutation=mutation):
                changed = self.shared_issue_instance()
                delivery = changed["repositories"][1]["delivery"]
                if mutation == "contradictory":
                    delivery["plan"]["issueReferences"][0]["requiredRepositories"] = ["example/frontend"]
                    delivery["plan"]["body"] = delivery["plan"]["body"].replace(
                        "Refs example/home#22", "Closes example/home#22")
                elif mutation == "unselected":
                    delivery["plan"]["issueReferences"][0]["requiredRepositories"].append("example/other")
                else:
                    delivery["plan"]["body"] = delivery["plan"]["body"].replace(
                        "Refs example/home#22", "Fixes example/home#22")
                delivery["evidence"]["issueReferences"] = copy.deepcopy(delivery["plan"]["issueReferences"])
                if mutation == "unsafe-body":
                    initial = self.invoke(changed)
                    self.assertFalse(initial["complete"])
                    self.assertEqual(initial["repositories"]["example/frontend"]["action"], "exception")
                else:
                    self.invoke(changed, valid=False)

    def test_conflicting_verified_scope_blocks_every_repository_delivery(self):
        data = self.shared_issue_instance()
        backend, frontend = data["repositories"]
        for scope in (backend, frontend):
            delivery = scope["delivery"]
            delivery["plan"]["issueReferences"][0]["requiredRepositories"] = ["example/backend"]
        backend_delivery = backend["delivery"]
        backend_delivery["plan"]["body"] = backend_delivery["plan"]["body"].replace(
            "Refs example/home#22", "Closes example/home#22")
        backend_delivery["evidence"]["issueReferences"] = copy.deepcopy(
            backend_delivery["plan"]["issueReferences"])
        # The frontend's independent evidence still proves the shared obligation,
        # even though its plan is invalid. No backend action should be available.
        self.invoke(data, valid=False)

    def test_missing_independent_requirement_acceptance_blocks_delivery(self):
        data = instance()
        data.pop("acceptance", None)
        self.invoke(data, valid=False)

    def test_both_agents_must_pass_each_original_requirement_independently(self):
        for role in ("implementation", "quality"):
            for change in ("absent", "same-agent", "blank", "omitted", "duplicate",
                           "wrong", "failed", "no-evidence", "stale"):
                with self.subTest(role=role, change=change):
                    data = instance()
                    reports = data["acceptance"]
                    report = reports[role]
                    results = report["results"]
                    if change == "absent":
                        del reports[role]
                    elif change == "same-agent":
                        reports["quality"]["agent"] = " Alice "
                    elif change == "blank":
                        report["agent"] = " "
                    elif change == "omitted":
                        results.pop()
                    elif change == "duplicate":
                        results.append(results[0].copy())
                    elif change == "wrong":
                        results[1]["requirement"] = "Unapproved"
                    elif change == "failed":
                        results[1]["outcome"] = "fail"
                    elif change == "no-evidence":
                        results[0]["evidence"] = ""
                    else:
                        report["candidateHash"] = hash_text("old candidate")
                    self.invoke(data, valid=False)

    def test_requirements_and_both_reports_are_pinned_to_integration(self):
        for invalid in ([], [" "], ["A", "A"], [None]):
            data = instance()
            data["requirements"] = invalid
            accept(data)
            self.invoke(data, valid=False)
        data = instance()
        self.authorize(data)
        data["requirements"][0] = "Different requirement"
        self.invoke(data, valid=False)
        data = instance()
        data["repositories"].reverse()
        accept(data)
        before = self.authorize(data)
        data["acceptance"]["quality"]["results"][0]["evidence"] = "fresh evidence"
        result = self.invoke(data)
        self.assertNotEqual(before, result["integrationHash"])
        for action in result["repositories"].values():
            self.assertEqual(action["action"], "exception")

    def test_outstanding_ticket_in_one_repository_blocks_all_delivery(self):
        data = instance()
        self.authorize(data)
        evidence = data["repositories"][1]["delivery"]["evidence"]
        evidence["allTicketsIntegrated"] = False
        self.invoke(data, valid=False)
        del evidence["allTicketsIntegrated"]
        self.invoke(data, valid=False)

    def auto_batch(self):
        data = instance()
        for scope in data["repositories"]:
            ready(scope)
            delivery = scope["delivery"]
            delivery["remote"]["merge"] = {
                "repository": scope["repository"], "number": delivery["remote"]["pullRequest"]["number"],
                "tip": scope["tip"], "checks": "passed", "reviews": "approved",
                "mergeable": True, "policy": copy.deepcopy(delivery["plan"]["mergePolicy"]),
                "withinScope": True,
            }
        self.authorize(data, "auto")
        return data

    def test_auto_requires_exact_live_merge_checks(self):
        data = self.auto_batch()
        result = self.invoke(data)
        self.assertFalse(result["complete"])
        self.assertEqual(result["repositories"]["example/backend"]["action"], "merge")
        self.assertEqual(result["repositories"]["example/backend"]["method"], "squash")
        for key, value in (("checks", "pending"), ("reviews", "pending"), ("mergeable", False)):
            changed = copy.deepcopy(data)
            changed["repositories"][0]["delivery"]["remote"]["merge"][key] = value
            self.assertEqual(self.invoke(changed)["repositories"]["example/backend"]["action"],
                             "wait-for-checks")
        for key, value in (("number", 999), ("tip", "a" * 40), ("repository", "example/other"),
                           ("checks", "not-configured"), ("reviews", "unknown"), ("withinScope", False),
                           ("batchHash", "invalid"), ("resultVerified", True), ("mergeCommit", "c" * 40)):
            changed = copy.deepcopy(data)
            changed["repositories"][0]["delivery"]["remote"]["merge"][key] = value
            result = self.invoke(changed)
            self.assertEqual(result["mode"], None)
            self.assertTrue(all(s["action"] == "exception" for s in result["repositories"].values()))

    def test_auto_method_and_no_ci_require_batch_bound_policy(self):
        data = self.auto_batch()
        del data["decision"]
        delivery = data["repositories"][0]["delivery"]
        policy = delivery["plan"]["mergePolicy"]
        for change in ({"method": "merge"}, {"requiredMethod": "merge"},
                       {"allowedMethods": []}, {"allowedMethods": ["squash", "squash"]},
                       {"ciConfigured": None}, {"repairs": True}, {"repairs": 4}):
            invalid = copy.deepcopy(data)
            invalid["repositories"][0]["delivery"]["plan"]["mergePolicy"].update(change)
            choices = self.invoke(invalid)["decisionHashes"]
            self.assertNotIn("auto", choices)
            self.assertIn("manual", choices)
        policy.update(method="merge", requiredMethod="merge", ciConfigured=False)
        live = delivery["remote"]["merge"]
        live.update(policy=copy.deepcopy(policy), checks="not-configured", reviews="not-required")
        self.authorize(data, "auto")
        self.assertEqual(self.invoke(data)["repositories"]["example/backend"]["method"], "merge")
        policy.update(method="squash", requiredMethod=None)
        self.assertIsNone(self.invoke(data)["mode"])

    def test_failed_ci_pauses_batch_and_caps_repairs_at_three(self):
        for attempts in range(4):
            data = self.auto_batch()
            del data["decision"]
            delivery = data["repositories"][0]["delivery"]
            delivery["plan"]["mergePolicy"]["repairs"] = attempts
            live = delivery["remote"]["merge"]
            live.update(checks="failed", mergeable=False)
            live["policy"]["repairs"] = attempts
            self.authorize(data, "auto")
            result = self.invoke(data)
            self.assertFalse(result["complete"])
            self.assertEqual(result["repositories"]["example/backend"]["action"],
                             "repair-ci" if attempts < 3 else "exception")
            self.assertNotEqual(result["repositories"]["example/frontend"]["action"], "merge")

    def test_auto_completion_requires_verified_merge_readback(self):
        data = self.auto_batch()
        for scope in data["repositories"]:
            remote = scope["delivery"]["remote"]
            remote["tip"] = None
            remote["pullRequest"]["state"] = "MERGED"
            remote["merge"].update(mergeCommit="c" * 40, resultVerified=True,
                                   batchHash=data["decision"]["batchHash"])
        self.assertTrue(self.invoke(data)["complete"])
        for key, value in (("resultVerified", False), ("mergeCommit", "missing"), ("batchHash", ""),
                           ("number", 42), ("tip", "d" * 40)):
            changed = copy.deepcopy(data)
            changed["repositories"][1]["delivery"]["remote"]["merge"][key] = value
            self.assertFalse(self.invoke(changed)["complete"])

    def test_repair_reuses_ready_pr_only_under_new_approval(self):
        data = self.auto_batch()
        delivery = data["repositories"][0]["delivery"]
        plan = delivery["plan"]
        plan.update(repairNumber=17, draftNumber=None, previousBody=None, previousTitle=None)
        plan["mergePolicy"]["repairs"] = 1
        remote = delivery["remote"]
        remote["tip"] = remote["pullRequest"]["tip"] = plan["previousRemoteTip"]
        self.assertIsNone(self.invoke(data)["mode"])
        del data["decision"]
        self.authorize(data, "auto")
        self.assertEqual(self.invoke(data)["repositories"]["example/backend"]["action"], "push")
        remote["pullRequest"] = None
        self.assertIsNone(self.invoke(data)["mode"])

    def test_one_final_gate_controls_all_changed_repositories(self):
        for mode, action in (("manual", "push"), ("auto", "push"), ("defer", "deferred")):
            data = instance()
            initial = self.invoke(data)
            self.assertFalse(initial["complete"])
            for result in initial["repositories"].values():
                self.assertEqual(result["action"], "approval-required")
            self.authorize(data, mode)
            result = self.invoke(data)
            self.assertFalse(result["complete"])
            self.assertEqual(result["mode"], mode)
            for scope in result["repositories"].values():
                self.assertEqual(scope["action"], action)

    def test_gate_rejects_stale_batches_and_cannot_escalate_on_resume(self):
        data = instance()
        self.authorize(data)
        for mutation in ("mode", "plan", "selection"):
            with self.subTest(mutation=mutation):
                changed = copy.deepcopy(data)
                if mutation == "mode":
                    changed["decision"]["mode"] = "auto"
                elif mutation == "plan":
                    changed["repositories"][0]["delivery"]["plan"]["title"] = "New plan"
                else:
                    changed["selectedRepositories"].reverse()
                result = self.invoke(changed)
                for scope in result["repositories"].values():
                    self.assertEqual(scope["action"], "exception")
        for field, value in (("reference", " "), ("mode", "unknown")):
            changed = copy.deepcopy(data)
            changed["decision"][field] = value
            self.invoke(changed, valid=False)
        delivery = data["repositories"][0]["delivery"]
        delivery["approval"] = approved(delivery["plan"])
        self.invoke(data, valid=False)

    def test_drift_cannot_authorize_even_an_unaffected_new_push(self):
        data = instance()
        self.authorize(data)
        data["repositories"][1]["delivery"]["remote"]["tip"] = "f" * 40
        result = self.invoke(data)
        self.assertEqual(result["decisionHashes"], {})
        for scope in result["repositories"].values():
            self.assertEqual(scope["action"], "exception")

    def test_successful_backend_delivery_is_retained_while_frontend_recovers(self):
        data = instance()
        self.authorize(data)
        backend, frontend = data["repositories"]
        ready(backend)
        frontend["delivery"]["remote"]["tip"] = frontend["tip"]
        result = self.invoke(data)
        self.assertEqual(result["repositories"]["example/backend"]["action"], "complete")
        self.assertEqual(result["repositories"]["example/frontend"]["action"], "wait-for-pr-tip")
        self.assertFalse(result["complete"])
        frontend["delivery"]["remote"]["pullRequest"]["tip"] = frontend["tip"]
        self.assertEqual(self.invoke(data)["repositories"]["example/frontend"]["action"], "update-draft")
        ready(frontend)
        self.assertTrue(self.invoke(data)["complete"])

    def test_remote_drift_in_one_repository_preserves_other_observed_success(self):
        data = instance()
        self.authorize(data)
        backend, frontend = data["repositories"]
        ready(backend)
        frontend["delivery"]["remote"]["tip"] = "f" * 40
        result = self.invoke(data)
        self.assertEqual(result["repositories"]["example/backend"]["action"], "complete")
        self.assertEqual(result["repositories"]["example/frontend"]["action"], "exception")
        self.assertFalse(result["complete"])

    def test_integration_evidence_pins_each_selected_repository(self):
        for key, value in (("tip", "d" * 40), ("diffHash", hash_text("another diff")),
                           ("verificationEvidence", hash_text("another test evidence"))):
            with self.subTest(key=key):
                data = instance()
                self.authorize(data)
                data["repositories"][1][key] = value
                self.invoke(data, valid=False)
        for change in ("omitted", "duplicate", "unselected"):
            with self.subTest(revision=change):
                data = instance()
                revisions = data["integration"]["revisions"]
                if change == "omitted":
                    revisions.pop()
                elif change == "duplicate":
                    revisions[1] = revisions[0].copy()
                else:
                    revisions[1]["repository"] = "example/unselected"
                self.invoke(data, valid=False)

    def test_failing_or_incomplete_integrated_checks_and_reviews_block_delivery(self):
        for field, changed in (("configurationReconciled", False), ("featureVerified", False),
                               ("standardsReview", {"outcome": "fail"}),
                               ("specReview", {"outcome": "fail"})):
            data = instance()
            data["repositories"][0][field] = changed
            with self.subTest(field=field):
                self.invoke(data, valid=False)
        for mutation in ("failed", "no-evidence", "no-check", "no-independent-review"):
            data = instance()
            integrated = data["integration"]
            if mutation == "failed":
                integrated["checks"][0]["outcome"] = "fail"
            elif mutation == "no-evidence":
                integrated["checks"][0]["evidence"] = ""
            elif mutation == "no-check":
                integrated["checks"] = []
            else:
                integrated["independentReview"] = False
            with self.subTest(integration=mutation):
                self.invoke(data, valid=False)

    def test_recomputed_integration_check_invalidates_old_delivery_approval(self):
        data = instance()
        digest = self.authorize(data)
        data["integration"]["checks"][0]["evidence"] = "new-output"
        self.invoke(data, valid=False)
        accept(data)
        result = self.invoke(data)
        self.assertNotEqual(result["integrationHash"], digest)
        self.assertFalse(result["complete"])
        for repository in data["selectedRepositories"]:
            self.assertIn(result["repositories"][repository]["action"], ("exception", "approval-required"))

    def test_no_change_repository_requires_pinned_evidence_and_no_remote_delivery(self):
        data = instance()
        data["repositories"][1] = repository_scope("example/frontend", changed=False)
        frontend = data["repositories"][1]
        data["integration"]["revisions"][1].update(
            {field: frontend[field] for field in ("tip", "diffHash", "verificationEvidence")}
        )
        accept(data)
        self.authorize(data)
        ready(data["repositories"][0])
        self.assertTrue(self.invoke(data)["complete"])
        for key, value in (("unchangedVerified", False), ("delivery", final_instance()),
                           ("standardsReview", {"outcome": "not-applicable"}),
                           ("specReview", {"outcome": "fail"})):
            changed = copy.deepcopy(data)
            changed["repositories"][1][key] = value
            with self.subTest(key=key):
                self.invoke(changed, valid=False)

    def test_selected_scopes_are_exact_and_unique(self):
        for mutation in ("missing", "duplicate", "alias", "unexpected"):
            data = instance()
            if mutation == "missing":
                data["repositories"].pop()
            elif mutation == "duplicate":
                data["repositories"][1] = data["repositories"][0].copy()
            elif mutation == "alias":
                data["selectedRepositories"].append("Example/Backend")
            else:
                data["repositories"].append(repository_scope("example/unselected"))
            with self.subTest(mutation=mutation):
                self.invoke(data, valid=False)

    def test_model_requires_aggregate_evidence_and_single_final_gate(self):
        model = json.loads(MODEL.read_text())
        self.assertEqual(model["featureDeliveryPolicy"], {
            "helper": "scripts/feature_delivery.py",
            "verification": "exact-all-selected-repository-revisions",
            "acceptance": "independent-implementation-and-quality-per-requirement",
            "approval": "single-batch-plans-and-integration-hash",
            "choices": ["manual", "auto", "defer"],
            "recovery": "preserve-proven-effects-and-revalidate",
            "completion": "manual-ready-auto-merged-or-verified-no-change",
            "autoMerge": {"method": "repository-policy-or-squash", "maxCiRepairs": 3},
            "issueReferences": "consistent-approved-issue-scopes",
        })

        def validate(payload, success):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "model.json"
                path.write_text(json.dumps(payload))
                result = subprocess.run([sys.executable, str(VALIDATOR), str(path)],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)

        validate(model, True)
        changed = copy.deepcopy(model)
        changed["featureDeliveryPolicy"]["autoMerge"]["maxCiRepairs"] = 4
        validate(changed, False)
        changed = copy.deepcopy(model)
        del changed["featureDeliveryPolicy"]["acceptance"]
        validate(changed, False)
        for event, gate in (("feature-review-passed", "feature-integration-verified"),
                            ("delivery-succeeded", "delivery-operations-succeeded"),
                            ("defer-delivery", "delivery"),
                            ("delivery-no-changes", "delivery-operations-succeeded")):
            changed = copy.deepcopy(model)
            transition = next(x for x in changed["transitions"] if x["event"] == event)
            self.assertEqual(transition["gate"], gate)
            transition["gate"] = None
            with self.subTest(event=event):
                validate(changed, False)

        changed = copy.deepcopy(model)
        changed["featureDeliveryPolicy"]["approval"] = "approve-all-repositories"
        validate(changed, False)
        changed = copy.deepcopy(model)
        changed["featureDeliveryPolicy"]["issueReferences"] = "allow-inconsistent-repositories"
        validate(changed, False)


    def test_all_no_change_scopes_require_no_remote_approval(self):
        data = instance()
        data["repositories"] = [repository_scope(name, changed=False)
                                for name in data["selectedRepositories"]]
        data["integration"]["revisions"] = [
            {k: x[k] for k in ("repository", "tip", "diffHash", "verificationEvidence")}
            for x in data["repositories"]
        ]
        accept(data)
        self.assertTrue(self.invoke(data)["complete"])


if __name__ == "__main__":
    unittest.main()
