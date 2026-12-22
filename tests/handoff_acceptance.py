"""Exercise pre-ticket handoff and final evidence with disposable Git checkouts."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PLANNER = ROOT / "skills/ai-workflow/scripts/ticket_handoff.py"
SETUP = ROOT / "skills/setup-matt-pocock-skills/scripts"
VALIDATOR = ROOT / "scripts/validate_state_machine.py"
MODEL = ROOT / "skills/ai-workflow/references/state-machine.json"


def sha(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


class HandoffAcceptance(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        self.source = self.folder / "source"
        self.source.mkdir()
        self.git(self.source, "init", "-q", "-b", "main")
        self.git(self.source, "config", "user.name", "Fixture")
        self.git(self.source, "config", "user.email", "fixture@example.invalid")
        self.git(self.source, "remote", "add", "origin", "git@github.com:fixture/handoff.git")
        self.put(self.source, "CONTEXT.md", b"# Terms\n\nAccount: existing concept\n")
        self.put(self.source, "docs/adr/0001.md", b"# Existing ADR\nKeep this decision\n")
        self.put(self.source, "AGENTS.md", b"# Custom instructions\nRetain my rules\n")
        self.put(self.source, "user.txt", b"base\n")
        self.put(self.source, ".gitignore", b".agents/runs/\n")
        self.git(self.source, "add", ".")
        self.git(self.source, "commit", "-qm", "fixture baseline")
        self.base = self.git(self.source, "rev-parse", "HEAD")
        self.integration = self.folder / "integration"
        self.ticket = self.folder / "ticket"
        self.git(self.source, "worktree", "add", "-qb", "feature/integration", str(self.integration), self.base)
        self.git(self.source, "worktree", "add", "-qb", "feature/ticket", str(self.ticket), self.base)
        empty = sha(b"")
        self.instance = {
            "workspaceBaseline": {
                "baseCommit": self.base, "entries": [],
                "pendingDiffHashes": dict.fromkeys(("staged", "unstaged", "untracked"), empty),
            },
            "mutationLedger": [], "setupReceiptImports": [], "approvedAlternatives": [],
            "commitHistory": [], "roundLedger": [], "knowledgeBindings": [], "handoffBindings": [],
            "delivery": {"configurationReconciled": True, "residualBaselineEntries": []},
        }

    def git(self, root, *args):
        return subprocess.check_output(["git", "-C", str(root), *args],
                                       text=True, stderr=subprocess.PIPE).strip()

    def put(self, root, path, raw):
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)

    def snapshot(self, files, *, receipt=None, **overrides):
        result = {
            "sourceRoot": str(self.source), "ticketRoot": str(self.ticket),
            "sourceHead": self.base, "ticketHead": self.base,
            "ownedPaths": [item["path"] for item in files],
            "files": files, "receiptPath": receipt,
            "receiptPlanToken": json.loads((self.source / receipt).read_bytes())["planToken"] if receipt else None,
            "approvalReference": "fixture exact ticket scope approval",
        }
        result.update(overrides)
        return result

    def surfaces(self, root):
        # Observe both index and worktree, refs, and the exact fixture file bytes.
        return (
            self.git(root, "status", "--porcelain", "--untracked-files=all"),
            self.git(root, "diff", "--binary"), self.git(root, "diff", "--cached", "--binary"),
            self.git(root, "show-ref"),
            {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*")
             if p.is_file() and ".git" not in p.relative_to(root).parts},
        )

    def plan(self, data, *, accepted=True):
        path = self.folder / "handoff.json"
        raw = json.dumps(data, indent=2).encode()
        path.write_bytes(raw)
        before = (self.surfaces(self.source), self.surfaces(self.integration),
                  self.surfaces(self.ticket))
        result = subprocess.run([sys.executable, str(PLANNER), str(path)],
                                text=True, capture_output=True)
        self.assertEqual(path.read_bytes(), raw)
        self.assertEqual((self.surfaces(self.source), self.surfaces(self.integration),
                          self.surfaces(self.ticket)), before)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode == 0, accepted, result.stdout + result.stderr)
        return json.loads(result.stdout) if accepted else None

    def knowledge_files(self):
        changes = {
            "CONTEXT.md": b"# Terms\n\nAccount: approved additional meaning\n",
            "docs/adr/0001.md": b"# Existing ADR\nKeep this decision\nApproved clarification\n",
        }
        files = []
        for path, data in changes.items():
            before = (self.source / path).read_bytes()
            self.put(self.source, path, data)
            files.append({"path": path, "beforeHash": sha(before), "afterHash": sha(data),
                          "provenance": "project knowledge"})
        self.put(self.source, "user.txt", b"unrelated source modification\n")
        self.put(self.source, "private.txt", b"unrelated untracked file\n")
        self.git(self.source, "add", "user.txt")
        return files

    def setup_files(self):
        draft = self.folder / "contract.md"
        draft.write_bytes((ROOT / "tests/fixtures/legacy-project-contract.md").read_bytes())
        args = [sys.executable, str(SETUP / "configure_repository.py"), str(self.source),
                "--github-repository", "fixture/handoff", "--remote-name", "origin",
                "--instruction-file", "AGENTS.md", "--contract-file", str(draft)]
        preview = subprocess.check_output(args, text=True)
        token = next(line.split(": ", 1)[1] for line in preview.splitlines()
                     if line.startswith("Setup plan token: "))
        subprocess.run([*args, "--apply", "--plan-token", token, "--confirmed",
                        "--workspace-confirmed", "--contract-confirmed"], check=True, capture_output=True)
        subprocess.run([sys.executable, str(SETUP / "validate_setup_receipt.py"),
                        str(self.source), "--plan-token", token], check=True, capture_output=True)
        receipt_path = ".agents/setup/receipt.json"
        receipt = json.loads((self.source / receipt_path).read_bytes())
        self.put(self.source, "user.txt", b"retain user work\n")
        files = [{key: mutation[key] for key in ("path", "beforeHash", "afterHash", "provenance")}
                 for mutation in receipt["mutations"]]
        return files, receipt_path

    def transfer(self, files):
        for item in files:
            path = item["path"]
            self.put(self.ticket, path, (self.source / path).read_bytes())
        self.assertEqual((self.ticket / "user.txt").read_bytes(), b"base\n")
        self.assertFalse((self.ticket / "private.txt").exists())

    def validate(self, data=None, *, accepted=True, delivery=False):
        path = self.folder / "instance.json"
        raw = json.dumps(self.instance if data is None else data).encode()
        path.write_bytes(raw)
        before = (self.surfaces(self.source), self.surfaces(self.integration), self.surfaces(self.ticket))
        result = subprocess.run([sys.executable, str(VALIDATOR), str(MODEL), "--repository-root",
                                 str(self.integration), "--delivery" if delivery else "--reconciliation",
                                 str(path)], capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, accepted, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(path.read_bytes(), raw)
        self.assertEqual((self.surfaces(self.source), self.surfaces(self.integration),
                          self.surfaces(self.ticket)), before)

    def ticket_event(self, item):
        seq = len(self.instance["mutationLedger"]) + 1
        self.instance["mutationLedger"].append({
            "sequence": seq, "stage": "grill" if item["provenance"] == "project knowledge" else "repository-setup",
            "ticket": None, "hunk": "whole-file", **item,
        })
        return seq

    def commit(self, ticket):
        parent = self.git(self.ticket, "rev-parse", "HEAD")
        self.git(self.ticket, "add", ".")
        raw = subprocess.check_output([sys.executable, str(VALIDATOR), str(MODEL),
                                       "--repository-root", str(self.ticket),
                                       "--baseline", parent, "--emit-reconciliation-view"])
        entries = json.loads(raw)["entries"]
        self.git(self.ticket, "commit", "-qm", f"verified ticket {ticket}")
        tip = self.git(self.ticket, "rev-parse", "HEAD")
        for entry in entries:
            self.instance["mutationLedger"].append({
                "sequence": len(self.instance["mutationLedger"]) + 1,
                "stage": "ticket-work", "ticket": ticket, "provenance": "ticket-owned",
                "baseline": parent, "commit": tip,
                **{key: entry[key] for key in ("path", "hunk", "beforeHash", "afterHash")},
            })
        seq = len(self.instance["roundLedger"]) + 1
        self.instance["roundLedger"].append({
            "sequence": seq, "roundNumber": 1, "scope": "ticket", "ticket": ticket,
            "baseline": parent, "commit": tip, "checks": [{"command": "fixture verify", "outcome": "pass"}],
            "standardsReview": "pass: fixture Standards", "specReview": "pass: fixture Spec", "outcome": "pass",
        })
        self.instance["commitHistory"].append({"baseline": parent, "commit": tip, "ticket": ticket,
                                               "approvalReference": "fixture exact ticket scope approval",
                                               "roundSequence": seq})
        self.git(self.integration, "merge", "--ff-only", tip)
        return tip

    def binding(self, item, seq, tip, receipt=None, ticket="#12"):
        binding = {
            "sourceRoot": str(self.source), "sourceHead": self.base, "path": item["path"],
            "eventSequences": [seq], "ticket": ticket, "commit": tip,
            "approvalReference": "fixture exact ticket scope approval",
        }
        if receipt:
            binding["receiptPlanToken"] = json.loads((self.source / receipt).read_bytes())["planToken"]
        self.instance["handoffBindings"].append(binding)

    def explicitly_bind_transfer_actions(self):
        changed = copy.deepcopy(self.instance)
        record = changed["commitHistory"][0]
        selected = [event for event in changed["mutationLedger"]
                    if event.get("commit") == record["commit"]]
        record["eventSequences"] = [event["sequence"] for event in selected]
        for event in selected:
            del event["commit"]
            del event["baseline"]
        return changed

    def test_existing_knowledge_handoff_retains_unrelated_source_and_shifted_later_history(self):
        files = self.knowledge_files()
        state = self.surfaces(self.source)
        plan = self.plan(self.snapshot(files))
        self.assertEqual([entry["path"] for entry in plan["files"]], [item["path"] for item in files])
        self.assertIsNone(plan["receiptChecksum"])
        seqs = [self.ticket_event(item) for item in files]
        self.transfer(files)
        tip = self.commit("#12")
        for item, seq in zip(files, seqs):
            self.binding(item, seq, tip)
        self.put(self.ticket, "CONTEXT.md", b"# New heading\n# Terms\n\nAccount: expanded approved meaning\n")
        self.commit("#13")
        self.validate()
        self.validate(delivery=True)
        explicit = self.explicitly_bind_transfer_actions()
        self.validate(explicit)
        self.validate(explicit, delivery=True)
        self.assertEqual(self.surfaces(self.source)[:3], state[:3])
        self.assertEqual((self.source / "user.txt").read_bytes(), b"unrelated source modification\n")

        bad = copy.deepcopy(self.instance)
        bad["handoffBindings"][0]["eventSequences"] = []
        self.validate(bad, accepted=False)
        self.put(self.source, "CONTEXT.md", b"drifted source\n")
        self.validate(accepted=False)

    def test_permissions_receipt_reconciles_durable_diff_and_existing_handoff(self):
        instructions = self.source / "AGENTS.md"
        instructions.write_text(instructions.read_text() +
            "\n## Other Repos\n\n- denied — ../not-present — https://github.com/fixture/denied.git\n")
        previous_ignore = (self.source / ".gitignore").read_bytes()
        permissions = ROOT / "skills/setup-home-repo-permissions/scripts/setup_permissions.py"
        command = [sys.executable, "-B", str(permissions), str(self.source)]
        preview = json.loads(subprocess.check_output(command, text=True))
        token = preview["planToken"]
        subprocess.run(command + ["--apply", "--plan-token", token],
                       check=True, capture_output=True)
        receipt_path = ".agents/setup/home-permissions-receipt.json"
        receipt = json.loads((self.source / receipt_path).read_bytes())
        self.assertEqual(receipt["planToken"], token)
        self.assertFalse(receipt["approvalAuthority"])
        mutations = {entry["path"]: entry for entry in receipt["mutations"]}
        expected = {".agents/permissions.toml", ".gitignore"}
        self.assertEqual(set(mutations), expected)
        changed = set(self.git(self.source, "diff", "--name-only", self.base).splitlines())
        changed |= set(self.git(self.source, "ls-files", "--others", "--exclude-standard").splitlines())
        self.assertEqual(changed, expected | {"AGENTS.md"})
        self.assertEqual(mutations[".gitignore"]["beforeHash"], sha(previous_ignore))
        self.assertEqual(mutations[".agents/permissions.toml"]["beforeHash"], sha(b""))
        for path, mutation in mutations.items():
            self.assertEqual(mutation["afterHash"], sha((self.source / path).read_bytes()))
            self.assertEqual(mutation["provenance"], "setup/configuration")
        files = [{key: entry[key] for key in ("path", "beforeHash", "afterHash", "provenance")}
                 for entry in receipt["mutations"]]
        plan = self.plan(self.snapshot(files, receipt=receipt_path))
        self.assertEqual(plan["receiptChecksum"], sha((self.source / receipt_path).read_bytes()))
        self.assertEqual({entry["path"] for entry in plan["files"]}, expected)
        self.assertNotIn("AGENTS.md", {entry["path"] for entry in plan["files"]})
        self.assertFalse((self.ticket / ".codex/config.toml").exists())
        self.assertFalse((self.ticket / receipt_path).exists())

    def test_permission_setup_preserves_original_matt_receipt_and_reports_status(self):
        instructions = self.source / "AGENTS.md"
        instructions.write_text(instructions.read_text() +
            "\n## Other Repos\n\n- denied — ../not-present — https://github.com/fixture/denied.git\n")
        _, old_path = self.setup_files()
        old_receipt = self.source / old_path
        original = old_receipt.read_bytes()
        permissions = ROOT / "skills/setup-home-repo-permissions/scripts/setup_permissions.py"
        args = [sys.executable, "-B", str(permissions), str(self.source)]
        preview = json.loads(subprocess.check_output(args, text=True))
        self.assertEqual(preview["mattSetupReceipt"]["beforeStatus"], "valid")
        self.assertEqual(preview["mattSetupReceipt"]["expectedAfterStatus"], "may-be-stale")
        self.assertEqual(old_receipt.read_bytes(), original)
        applied = json.loads(subprocess.check_output(args + ["--apply", "--plan-token",
                                                              preview["planToken"]], text=True))
        self.assertEqual(applied["mattSetupReceipt"]["afterStatus"], "stale")
        self.assertEqual(old_receipt.read_bytes(), original)
        self.assertTrue((self.source / ".agents/setup/home-permissions-receipt.json").is_file())

    def test_mechanical_setup_receipt_preserves_scope_and_final_commit_proof(self):
        files, receipt = self.setup_files()
        plan = self.plan(self.snapshot(files, receipt=receipt))
        receipt_hash = sha((self.source / receipt).read_bytes())
        self.assertEqual(plan["receiptChecksum"], receipt_hash)
        self.assertEqual({entry["path"] for entry in plan["files"]}, {item["path"] for item in files})
        seqs = []
        for item in files:
            seq = self.ticket_event(item)
            seqs.append(seq)
            self.instance["setupReceiptImports"].append({
                "eventSequence": seq, "receiptPath": receipt,
                "receiptChecksum": receipt_hash, "evidenceOnly": True, "approvalAuthority": False,
                "terminalHash": item["afterHash"],
            })
        self.transfer(files)
        self.assertFalse((self.ticket / receipt).exists())
        tip = self.commit("#12")
        for item, seq in zip(files, seqs):
            self.binding(item, seq, tip, receipt)
        self.put(self.ticket, "AGENTS.md", b"# Additional approved instruction\n" +
                 (self.ticket / "AGENTS.md").read_bytes())
        self.commit("#13")
        self.validate()
        explicit = self.explicitly_bind_transfer_actions()
        self.validate(explicit)
        self.validate(explicit, delivery=True)
        altered = copy.deepcopy(self.instance)
        altered["setupReceiptImports"][0]["receiptChecksum"] = sha(b"unverified receipt")
        self.validate(altered, accepted=False)
        altered = copy.deepcopy(self.instance)
        altered["setupReceiptImports"].pop()
        self.validate(altered, accepted=False)
        self.assertEqual((self.source / "user.txt").read_bytes(), b"retain user work\n")

    def test_one_setup_receipt_cannot_be_split_across_multiple_accepted_tickets(self):
        files, receipt = self.setup_files()
        receipt_hash = sha((self.source / receipt).read_bytes())
        seqs = []
        for item in files:
            seq = self.ticket_event(item)
            seqs.append(seq)
            self.instance["setupReceiptImports"].append({
                "eventSequence": seq, "receiptPath": receipt,
                "receiptChecksum": receipt_hash, "evidenceOnly": True, "approvalAuthority": False,
                "terminalHash": item["afterHash"],
            })
        self.transfer(files[:1])
        first_tip = self.commit("#12")
        self.binding(files[0], seqs[0], first_tip, receipt)
        self.transfer(files[1:])
        second_tip = self.commit("#13")
        for item, seq in zip(files[1:], seqs[1:]):
            self.binding(item, seq, second_tip, receipt, ticket="#13")
        self.validate(accepted=False)

    def test_worktree_registration_and_intervening_path_changes_are_checked_before_transfer(self):
        files = self.knowledge_files()
        fake = self.folder / "unregistered"
        fake.mkdir()
        self.put(fake, ".git", (self.ticket / ".git").read_bytes())
        for name in ("CONTEXT.md", "docs/adr/0001.md", "AGENTS.md", "user.txt", ".gitignore"):
            self.put(fake, name, (self.ticket / name).read_bytes())
        snapshot = self.snapshot(files)
        self.plan({**snapshot, "ticketRoot": str(fake)}, accepted=False)
        before = (self.ticket / "CONTEXT.md").read_bytes()
        self.put(self.ticket, "CONTEXT.md", b"intervening accepted change\n")
        self.git(self.ticket, "add", "CONTEXT.md")
        self.git(self.ticket, "commit", "-qm", "intervening mutation")
        self.put(self.ticket, "CONTEXT.md", before)
        self.git(self.ticket, "add", "CONTEXT.md")
        self.git(self.ticket, "commit", "-qm", "reverted mutation")
        self.plan({**snapshot, "ticketHead": self.git(self.ticket, "rev-parse", "HEAD")},
                  accepted=False)

    def test_handoff_rejects_scope_hash_staged_and_target_drift(self):
        files = self.knowledge_files()
        snapshot = self.snapshot(files)
        for updates in (
            {"ownedPaths": [files[0]["path"]]},
            {"approvalReference": "  "},
            {"ticketRoot": str(self.source)},
            {"sourceHead": "0" * 40},
            {"files": [{**files[0], "afterHash": sha(b"wrong")}, files[1]]},
            {"files": [{**files[0], "beforeHash": sha(b"wrong")}, files[1]]},
        ):
            with self.subTest(updates=updates):
                self.plan({**snapshot, **updates}, accepted=False)
        self.git(self.source, "add", files[0]["path"])
        self.plan(snapshot, accepted=False)
        self.git(self.source, "restore", "--staged", files[0]["path"])
        self.put(self.ticket, files[0]["path"], b"target user change\n")
        self.plan(snapshot, accepted=False)
        self.assertEqual((self.ticket / files[0]["path"]).read_bytes(), b"target user change\n")

    def test_hidden_index_and_ignored_runtime_evidence_cannot_be_transferred(self):
        files = self.knowledge_files()
        snapshot = self.snapshot(files)
        for flag in ("assume-unchanged", "skip-worktree"):
            with self.subTest(flag=flag):
                self.git(self.source, "update-index", "--" + flag, "CONTEXT.md")
                self.plan(snapshot, accepted=False)
                self.git(self.source, "update-index", "--no-" + flag, "CONTEXT.md")
                self.git(self.ticket, "update-index", "--" + flag, "CONTEXT.md")
                self.plan(snapshot, accepted=False)
                self.git(self.ticket, "update-index", "--no-" + flag, "CONTEXT.md")
        private = ".agents/runs/internal.json"
        body = b"private runtime state"
        self.put(self.source, private, body)
        evidence = {"path": private, "beforeHash": sha(b""), "afterHash": sha(body),
                    "provenance": "project knowledge"}
        self.plan(self.snapshot([evidence]), accepted=False)
        self.plan(self.snapshot([{**evidence, "path": ".AGENTS/RUNS/internal.json"}]), accepted=False)

    def test_setup_handoff_rejects_unapproved_mode_changes_after_receipt(self):
        files, receipt = self.setup_files()
        snapshot = self.snapshot(files, receipt=receipt)
        path = self.source / files[0]["path"]
        old_mode = path.stat().st_mode
        path.chmod(old_mode | 0o100)
        self.plan(snapshot, accepted=False)
        path.chmod(old_mode)
        self.plan(snapshot)

    def test_model_rejects_substituting_the_handoff_helper_or_weakening_proof(self):
        baseline = json.loads(MODEL.read_text())
        for key in ("workspace", "reconciliation", "action-chain", "knowledge-authority"):
            with self.subTest(key=key):
                altered = copy.deepcopy(baseline)
                if key == "workspace":
                    self.assertEqual(altered["ticketWorkspacePolicy"]["handoffHelper"],
                                     "scripts/ticket_handoff.py")
                    altered["ticketWorkspacePolicy"]["handoffHelper"] = "scripts/ticket_workspace.py"
                elif key == "reconciliation":
                    self.assertEqual(altered["reconciliationPolicy"]["commitHistory"]["handoff"],
                                     "retained-source-exact-file-and-receipt-evidence")
                    altered["reconciliationPolicy"]["commitHistory"]["handoff"] = "receipt-alone"
                elif key == "action-chain":
                    self.assertEqual(altered["reconciliationPolicy"]["commitHistory"]["actionChains"],
                                     "ordered-event-sequences-with-git-anchored-endpoints")
                    altered["reconciliationPolicy"]["commitHistory"]["actionChains"] = "terminal-hash-only"
                else:
                    operation = next(item for item in altered["externalOperations"]
                                     if item["operation"] == "write-project-knowledge")
                    self.assertEqual((operation["state"], operation["authorizedBy"]),
                                     ("ticket-work", "approved-work-scope"))
                    operation.update(state="grill", authorizedBy="workspace")
                path = self.folder / "state-model.json"
                path.write_text(json.dumps(altered))
                result = subprocess.run([sys.executable, str(VALIDATOR), str(path)],
                                        capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("Traceback", result.stderr)

    def test_setup_handoff_requires_receipt_exact_mutation_paths_and_live_outputs(self):
        files, receipt = self.setup_files()
        snapshot = self.snapshot(files, receipt=receipt)
        self.plan({**snapshot, "receiptPath": None}, accepted=False)
        self.plan({**snapshot, "receiptPlanToken": sha(b"wrong plan")}, accepted=False)
        self.plan({**snapshot, "files": files[:-1]}, accepted=False)
        self.put(self.source, files[0]["path"], b"modified after approved receipt\n")
        self.plan(snapshot, accepted=False)


if __name__ == "__main__":
    unittest.main()
