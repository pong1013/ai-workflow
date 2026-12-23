"""Prove commit-relative hunks and deferred Grill ownership with real Git history."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "skills/ai-workflow/references/state-machine.json"
VALIDATOR = ROOT / "scripts/validate_state_machine.py"


def sha(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


class CommitHistoryAcceptance(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.repo = self.folder / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Acceptance Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.sample = self.repo / "sample.txt"
        self.sample.write_text("line one\nline two\nline three\n")
        (self.repo / ".gitignore").write_text(".agents/runs/\n")
        self.git("add", ".")
        self.git("commit", "-qm", "baseline")
        self.base = self.git("rev-parse", "HEAD")
        empty = sha(b"")
        self.data = {
            "workspaceBaseline": {"baseCommit": self.base, "entries": [],
                                 "pendingDiffHashes": dict.fromkeys(
                                     ("staged", "unstaged", "untracked"), empty)},
            "mutationLedger": [], "setupReceiptImports": [], "approvedAlternatives": [],
            "commitHistory": [], "roundLedger": [], "knowledgeBindings": [],
            "delivery": {"configurationReconciled": True, "residualBaselineEntries": []},
        }
        self.sample.write_text("new heading\nline one\nline two\nline three\n")
        self.commit(12)
        self.sample.write_text("new heading\nline one\nline two revised\nline three\n")
        self.commit(13)

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.repo), *args], text=True, stderr=subprocess.PIPE
        ).strip()

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, str(VALIDATOR), str(MODEL), "--repository-root",
             str(self.repo), *args], capture_output=True, text=True,
        )

    def commit(self, ticket):
        parent = self.git("rev-parse", "HEAD")
        self.git("add", ".")
        proc = self.cli("--baseline", parent, "--emit-reconciliation-view")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        entries = json.loads(proc.stdout)["entries"]
        self.git("commit", "-qm", f"verified ticket #{ticket}")
        tip = self.git("rev-parse", "HEAD")
        for entry in entries:
            self.data["mutationLedger"].append({
                "sequence": len(self.data["mutationLedger"]) + 1,
                "stage": "ticket-work", "ticket": f"#{ticket}", "provenance": "ticket-owned",
                "baseline": parent, "commit": tip,
                **{key: entry[key] for key in ("path", "hunk", "beforeHash", "afterHash")}
            })
        seq = len(self.data["roundLedger"]) + 1
        self.data["roundLedger"].append({
            "sequence": seq, "roundNumber": 1, "scope": "ticket", "ticket": ticket,
            "baseline": parent, "commit": tip,
            "checks": [{"command": "fixture verification", "outcome": "pass"}],
            "standardsReview": "pass: fixture Standards",
            "specReview": "pass: fixture Spec", "outcome": "pass",
        })
        self.data["commitHistory"].append({
            "baseline": parent, "commit": tip, "ticket": f"#{ticket}",
            "approvalReference": f"fixture approval for #{ticket}", "roundSequence": seq,
        })

    def validate(self, data=None, *, accepted=True, delivery=False):
        path = self.folder / "instance.json"
        raw = json.dumps(self.data if data is None else data).encode()
        path.write_bytes(raw)
        result = self.cli("--delivery" if delivery else "--reconciliation", str(path))
        self.assertEqual(result.returncode == 0, accepted, result.stdout + result.stderr)
        self.assertEqual(path.read_bytes(), raw)
        self.assertNotIn("Traceback", result.stderr)

    def test_deferred_axes_require_independent_focused_ticket_evidence(self):
        # Keep the first commit's historical two-axis pass intact.
        attempt = self.data["roundLedger"][1]
        attempt.update(standardsReview="deferred-to-feature-review",
                       specReview="deferred-to-feature-review")
        self.validate(accepted=False)
        attempt["checks"][0].update(kind="focused", assessor="quality", evidence="fixture report")
        self.validate()
        for change in ({"assessor": "implementation"}, {"kind": "complete"},
                       {"outcome": "fail"}, {"evidence": " "}, {"command": " "}):
            with self.subTest(change=change):
                altered = copy.deepcopy(self.data)
                altered["roundLedger"][1]["checks"][0].update(change)
                self.validate(altered, accepted=False)
        for key in ("standardsReview", "specReview"):
            for value in (None, "pass", "fail", "not-applicable"):
                with self.subTest(key=key, value=value):
                    altered = copy.deepcopy(self.data)
                    altered["roundLedger"][1][key] = value
                    self.validate(altered, accepted=False)

    def test_shifted_commit_relative_hunks_reconcile_and_deliver(self):
        self.assertEqual(self.data["mutationLedger"][0]["hunk"], "@@ -0,0 +1 @@")
        self.assertEqual(self.data["mutationLedger"][1]["hunk"], "@@ -3 +3 @@ line one")
        self.validate()
        self.validate(delivery=True)

    def add_intermediate_repair(self):
        parent = self.git("rev-parse", "HEAD")
        self.sample.write_text("new heading\nline one\nline two draft\nline three\n")
        proc = self.cli("--baseline", parent, "--emit-reconciliation-view")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        entries = json.loads(proc.stdout)["entries"]
        self.assertEqual(len(entries), 1)
        draft = entries[0]
        first = len(self.data["mutationLedger"])
        self.sample.write_text("new heading\nline one\nline two accepted\nline three\n")
        self.commit(14)
        final = self.data["mutationLedger"][first]
        self.assertEqual(draft["hunk"], final["hunk"])
        self.assertEqual(draft["beforeHash"], final["beforeHash"])
        self.assertNotEqual(draft["afterHash"], final["afterHash"])
        self.data["mutationLedger"].insert(first, {
            "sequence": final["sequence"], "stage": "ticket-work", "ticket": "#14",
            "provenance": "ticket-owned", "baseline": parent,
            **{key: draft[key] for key in ("path", "hunk", "beforeHash", "afterHash")},
        })
        final["sequence"] += 1
        final["beforeHash"] = draft["afterHash"]
        self.data["commitHistory"][-1]["eventSequences"] = [
            first + 1, first + 2,
        ]
        self.sample.write_text("another heading\n" + self.sample.read_text())
        self.commit(15)
        return first

    def test_intermediate_repair_chain_survives_later_ticket_shift(self):
        self.add_intermediate_repair()
        self.validate()
        self.validate(delivery=True)

    def test_intermediate_repair_binding_and_chain_fail_closed(self):
        first = self.add_intermediate_repair()
        first_seq = first + 1
        final_seq = first + 2
        for mutation in (
            lambda d: d["commitHistory"][2].pop("eventSequences"),
            lambda d: d["commitHistory"][2].update(eventSequences=[first_seq]),
            lambda d: d["commitHistory"][2].update(eventSequences=[final_seq]),
            lambda d: d["commitHistory"][2].update(eventSequences=[final_seq, first_seq]),
            lambda d: d["commitHistory"][2].update(eventSequences=[first_seq, first_seq, final_seq]),
            lambda d: d["commitHistory"][2].update(eventSequences=[True, first_seq, final_seq]),
            lambda d: d["commitHistory"][3].update(eventSequences=[first_seq, final_seq + 1]),
            lambda d: d["mutationLedger"][first].update(ticket="#13"),
            lambda d: d["mutationLedger"][first].update(commit=d["commitHistory"][1]["commit"]),
            lambda d: d["mutationLedger"][first].update(baseline=self.base),
            lambda d: d["mutationLedger"][first].update(stage="feature-review"),
            lambda d: d["mutationLedger"][first].update(provenance="project knowledge"),
            lambda d: d["mutationLedger"][first].update(beforeHash=sha(b"forged parent")),
            lambda d: d["mutationLedger"][first].update(afterHash=sha(b"broken intermediate")),
            lambda d: d["mutationLedger"][first + 1].update(afterHash=sha(b"forged commit")),
            lambda d: d["mutationLedger"][first].update(hunk="@@ -1 +1 @@"),
        ):
            with self.subTest(mutation=mutation):
                changed = copy.deepcopy(self.data)
                mutation(changed)
                self.validate(changed, accepted=False)

    def test_grill_snapshot_binding_accepts_explicit_untagged_commit_actions(self):
        self.add_knowledge()
        changed = copy.deepcopy(self.data)
        record = changed["commitHistory"][-1]
        selected = [event for event in changed["mutationLedger"]
                    if event.get("commit") == record["commit"]]
        record["eventSequences"] = [event["sequence"] for event in selected]
        for event in selected:
            del event["commit"]
            del event["baseline"]
        self.validate(changed)
        self.validate(changed, delivery=True)

    def test_omitted_commit_or_forged_hunk_and_approval_fail_closed(self):
        for mutation in (
            lambda d: d["commitHistory"].pop(),
            lambda d: d["mutationLedger"].pop(),
            lambda d: d["mutationLedger"][0].update(afterHash=sha(b"forgery")),
            lambda d: d["mutationLedger"][1].update(ticket="#12"),
            lambda d: d["mutationLedger"][1].update(stage="delivery"),
            lambda d: d["commitHistory"][1].update(roundSequence=1),
            lambda d: d["commitHistory"][1].update(approvalReference=""),
            lambda d: d["commitHistory"][1].update(approvalReference="  "),
            lambda d: d["roundLedger"][1].update(scope="feature"),
            lambda d: d["roundLedger"][1].update(specReview="fail: blocker"),
            lambda d: d["roundLedger"][1]["checks"][0].update(outcome="fail"),
        ):
            with self.subTest(mutation=mutation):
                altered = copy.deepcopy(self.data)
                mutation(altered)
                self.validate(altered, accepted=False)

    def test_pending_change_cannot_hide_in_clean_commit_history(self):
        self.sample.write_text("unpinned working tree modification\n")
        self.validate(accepted=False)
        self.validate(accepted=False, delivery=True)

    def test_hidden_index_changes_are_not_clean_history_evidence(self):
        for flag in ("assume-unchanged", "skip-worktree"):
            with self.subTest(flag=flag):
                self.git("update-index", "--" + flag, "sample.txt")
                self.sample.write_text("hidden local edit\n")
                self.assertEqual(self.git("status", "--porcelain"), "")
                self.validate(accepted=False)
                self.sample.write_text("new heading\nline one\nline two revised\nline three\n")
                self.git("update-index", "--no-" + flag, "sample.txt")

    def test_file_mode_and_binary_changes_bind_both_hunk_sides(self):
        binary = self.repo / "artifact.bin"
        binary.write_bytes(bytes(range(32)))
        binary.chmod(0o755)
        self.commit(14)
        self.validate()
        forged = copy.deepcopy(self.data)
        mode_event = next(event for event in forged["mutationLedger"]
                          if event["path"] == "artifact.bin" and event["hunk"] == "file-mode")
        mode_event["afterHash"] = sha(b"100644")
        self.validate(forged, accepted=False)

    def add_knowledge(self):
        docs = self.repo / "docs"
        docs.mkdir()
        knowledge = b"approved study notes\n"
        (docs / "README.md").write_bytes(knowledge)
        snapshot = self.repo / ".agents/runs/grill.snapshot"
        snapshot.parent.mkdir(parents=True)
        snapshot.write_bytes(knowledge)
        self.commit(14)
        history = [
            {"sequence": 1, "stage": "grill", "ticket": None,
             "provenance": "project knowledge", "path": "docs/README.md",
             "hunk": "whole-file", "beforeHash": sha(b""), "afterHash": sha(b"first draft\n")},
            {"sequence": 2, "stage": "grill", "ticket": None,
             "provenance": "project knowledge", "path": "docs/README.md",
             "hunk": "whole-file", "beforeHash": sha(b"first draft\n"), "afterHash": sha(knowledge)},
        ]
        # All mutation events keep the exact chronological order.
        for event in self.data["mutationLedger"]:
            event["sequence"] += len(history)
        self.data["mutationLedger"] = history + self.data["mutationLedger"]
        self.data["knowledgeBindings"] = [{
            "path": "docs/README.md", "eventSequences": [1, 2], "ticket": "#14",
            "commit": self.git("rev-parse", "HEAD"),
            "snapshotPath": ".agents/runs/grill.snapshot",
            "approvalReference": "fixture approval for #14",
        }]
        return snapshot

    def test_knowledge_path_cannot_have_intervening_committed_history(self):
        docs = self.repo / "docs"
        docs.mkdir()
        old = docs / "README.md"
        old.write_text("previous tracked file\n")
        self.commit(10)
        old.unlink()
        docs.rmdir()
        self.commit(11)
        self.add_knowledge()
        self.validate(accepted=False)

    def test_deferred_knowledge_binding_requires_exact_snapshot_and_commit(self):
        snapshot = self.add_knowledge()
        self.validate()
        self.validate(delivery=True)
        for mutation in (
            lambda d: d["knowledgeBindings"].clear(),
            lambda d: d["knowledgeBindings"][0].update(ticket="#13"),
            lambda d: d["knowledgeBindings"][0].update(eventSequences=[2]),
            lambda d: d["knowledgeBindings"][0].update(snapshotPath="docs/README.md"),
            lambda d: d["knowledgeBindings"][0].update(approvalReference=""),
            lambda d: d["mutationLedger"][1].update(beforeHash=sha(b"forged draft")),
        ):
            with self.subTest(mutation=mutation):
                changed = copy.deepcopy(self.data)
                mutation(changed)
                self.validate(changed, accepted=False)
        snapshot.write_text("tampered evidence\n")
        self.validate(accepted=False)


if __name__ == "__main__":
    unittest.main()
