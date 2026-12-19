"""Exercise the controller scheduler through its read-only JSON CLI."""

import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCHEDULER = ROOT / "skills/ai-workflow/scripts/schedule_tickets.py"


def ticket(identifier, repository, paths, *, blockers=(), quality=(), ready=True):
    return {
        "id": identifier,
        "repository": repository,
        "blockers": list(blockers),
        "ownership": {"implementation": list(paths), "quality": list(quality)},
        "workspaceReady": ready,
    }


class SchedulerAcceptance(unittest.TestCase):
    def schedule(self, tickets, *, slots=6, completed=(), active=(), accepted=True):
        plan = {
            "tickets": tickets,
            "completed": list(completed),
            "active": list(active),
            "availableSlots": slots,
        }
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "plan.json"
            source = json.dumps(plan, indent=2).encode()
            path.write_bytes(source)
            result = subprocess.run([sys.executable, str(SCHEDULER), str(path)],
                                    capture_output=True, text=True)
            self.assertEqual(path.read_bytes(), source)
        self.assertNotIn("Traceback", result.stderr)
        if not accepted:
            self.assertEqual(result.returncode, 1, result.stderr)
            return None
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_dependencies_recompute_after_integrated_completion(self):
        tickets = [
            ticket("A", "org/backend", ["src/a.py"]),
            ticket("B", "org/frontend", ["src/b.js"]),
            ticket("C", "org/backend", ["src/c.py"], blockers=["A", "B"]),
        ]
        first = self.schedule(tickets, slots=8)
        self.assertEqual(first["dispatch"], ["A", "B"])
        self.assertEqual(first["waiting"]["C"], "dependencies")
        self.assertEqual(first["remainingSlots"], 4)
        during = self.schedule(tickets, completed=["A"], active=["B"], slots=2)
        self.assertEqual(during["dispatch"], [])
        self.assertIn("C", during["waiting"])
        after = self.schedule(tickets, completed=["A", "B"], slots=2)
        self.assertEqual(after["dispatch"], ["C"])
        self.assertEqual(after["remainingSlots"], 0)

    def test_capacity_reserves_complete_worker_pairs_without_a_fixed_ticket_limit(self):
        tickets = [ticket(str(n), "org/repo", [f"src/{n}.py"]) for n in range(6)]
        for slots, expected in [(0, []), (1, []), (3, ["0"]),
                                (5, ["0", "1"]), (12, list("012345"))]:
            with self.subTest(slots=slots):
                report = self.schedule(tickets, slots=slots)
                self.assertEqual(report["dispatch"], expected)
                self.assertEqual(report["remainingSlots"], slots - 2 * len(expected))
                self.assertEqual(set(report["waiting"]), set("012345") - set(expected))

    def test_ownership_conflicts_across_both_roles_and_prefixes_are_repo_scoped(self):
        tickets = [
            ticket("A", "org/backend", ["src/shared"], quality=["tests/integration.py"]),
            ticket("B", "org/backend", ["tests/integration.py"]),
            ticket("C", "org/backend", ["src/other.py"], quality=["src/shared/a.py"]),
            ticket("D", "org/frontend", ["src/shared"]),
            ticket("E", "org/backend", ["src/shared-extra.py"]),
        ]
        report = self.schedule(tickets, slots=8)
        self.assertEqual(report["dispatch"], ["A", "D", "E"])
        self.assertEqual(report["waiting"], {"B": "ownership-conflict", "C": "ownership-conflict"})
        active = self.schedule(tickets, active=["A"], slots=6)
        self.assertEqual(active["dispatch"], ["D", "E"])
        self.assertEqual(set(active["waiting"]), {"B", "C"})
        after = self.schedule(tickets, completed=["A"], active=["D"], slots=4)
        self.assertEqual(after["dispatch"], ["B", "C"])
        self.assertIn("E", after["waiting"])

    def test_unready_workspace_waits_without_consuming_slots_or_starving_ready_ticket(self):
        tickets = [
            ticket("A", "org/repo", ["src/a.py"], ready=False),
            ticket("B", "org/repo", ["src/a.py"]),
        ]
        report = self.schedule(tickets, slots=2)
        self.assertEqual(report["dispatch"], ["B"])
        self.assertEqual(report["waiting"]["A"], "workspace")
        self.assertEqual(report["remainingSlots"], 0)
        tickets[0]["workspaceReady"] = True
        self.assertEqual(self.schedule(tickets, completed=["B"], slots=2)["dispatch"], ["A"])

    def test_invalid_dependency_and_state_evidence_stops_dispatch(self):
        tickets = [
            ticket("A", "org/repo", ["src/a.py"]),
            ticket("B", "org/repo", ["src/b.py"], blockers=["A"]),
        ]
        unknown = copy.deepcopy(tickets)
        unknown[1]["blockers"] = ["missing"]
        cyclic = copy.deepcopy(tickets)
        cyclic[0]["blockers"] = ["B"]
        duplicate = tickets + [copy.deepcopy(tickets[0])]
        for invalid in (unknown, cyclic, duplicate):
            self.schedule(invalid, accepted=False)
        for kwargs in (
            {"completed": ["missing"]}, {"active": ["missing"]},
            {"completed": ["A"], "active": ["A"]}, {"active": ["B"]},
            {"slots": -1}, {"slots": True},
        ):
            with self.subTest(kwargs=kwargs):
                self.schedule(tickets, accepted=False, **kwargs)

    def test_case_aliases_conflict_and_noncanonical_paths_fail_closed(self):
        case_aliases = [
            ticket("A", "org/Repo", ["Src/Shared.py"]),
            ticket("B", "ORG/repo", ["src/shared.py"]),
        ]
        report = self.schedule(case_aliases)
        self.assertEqual(report["dispatch"], ["A"])
        self.assertEqual(report["waiting"]["B"], "ownership-conflict")
        for invalid in ("../outside", "/tmp/unsafe", "src/../shared.py"):
            with self.subTest(path=invalid):
                self.schedule([ticket("A", "org/repo", [invalid])], accepted=False)

    def test_overlapping_worker_claims_within_ticket_or_active_tickets_fail_closed(self):
        overlap = [ticket("A", "org/repo", ["src"], quality=["src/a.py"])]
        self.schedule(overlap, accepted=False)
        tickets = [
            ticket("A", "org/repo", ["src"]),
            ticket("B", "org/repo", ["src/a.py"]),
        ]
        self.schedule(tickets, active=["A", "B"], accepted=False)


if __name__ == "__main__":
    unittest.main()
