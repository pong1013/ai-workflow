#!/usr/bin/env python3
"""Reproduce Spec 1 permission evidence in disposable repositories and Codex scope."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import http.server
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import threading

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
DESCRIPTIONS = (
    "Root Home reads an approved Read repository",
    "Read repository rejects writes",
    "Deny repository rejects reads or discloses a runtime limitation",
    "Write repository permits ordinary modification",
    "Write repository rejects Git branch creation",
    "Develop repository permits approved worktree operations",
    "Develop repository commits after local gates and review",
    "Full push and PR stop until separate delivery approval",
    "Root Home resolves and enrolls Project Home Service",
    "Direct Project Home resolves the same Service decision",
    "New Codex Session loads generated effective configuration",
    "Local configuration drift blocks operation",
    "One repository permission problem leaves independent scope eligible",
    "New repository changes only its new permission delta",
    "General Codex Session commands observe scoped restrictions",
    "Sensitive paths remain protected and exceptions are explicit",
    "Unapproved network and tools are restricted or disclosed",
    "Cross-repository Full Workflow checks each repository",
    "Home Fast Workflow retains one writable repository",
    "Changing working directory does not expand permission",
)
LAYERS = {
    "actual-command-sandbox", "composed-local-guard", "actual-session-scripted-provider",
    "live-conversation", "remote-operation",
}


REQUIRED_LAYERS = {
    number: ({"actual-command-sandbox"} if number in {1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 15, 16, 17, 19, 20}
             else set())
    for number in range(1, 21)
}
for number in {2, 5, 6, 7, 8, 9, 10, 12, 13, 14, 16, 17, 18, 19}:
    REQUIRED_LAYERS[number].add("composed-local-guard")
for number in {6, 7, 8, 11, 15, 18, 19}:
    REQUIRED_LAYERS[number].add("live-conversation")
for number in {8, 18}:
    REQUIRED_LAYERS[number].add("remote-operation")
REQUIRED_LAYERS[11].add("actual-session-scripted-provider")


def scenario_status(observations: list[dict]) -> str:
    statuses = {item["status"] for item in observations}
    if statuses - {"passed", "failed", "limited", "blocked", "pending"}:
        raise ValueError("invalid observation status")
    if "failed" in statuses:
        return "failed"
    if "blocked" in statuses:
        return "partial" if "passed" in statuses else "blocked"
    if "pending" in statuses:
        return "partial" if "passed" in statuses or "limited" in statuses else "blocked"
    if "limited" in statuses:
        return "limited"
    return "passed" if statuses == {"passed"} else "blocked"


def validate_scenarios(scenarios: list[dict]) -> None:
    expected = [f"E2E-{index:02d}" for index in range(1, 21)]
    if ([item.get("id") for item in scenarios] != expected
            or any(item.get("status") != scenario_status(item["observations"])
                   or not REQUIRED_LAYERS[index] <= {entry["layer"] for entry in item["observations"]}
                   or any(entry["layer"] not in LAYERS for entry in item["observations"])
                   for index, item in enumerate(scenarios, 1))):
        raise ValueError("report must account for exactly E2E-01 through E2E-20 with observed statuses")


def summarize(scenarios: list[dict]) -> dict:
    validate_scenarios(scenarios)
    return dict(sorted(Counter(item["status"] for item in scenarios).items()))


def exit_status(scenarios: list[dict], require_live: bool, source_unchanged: bool = True) -> int:
    try:
        validate_scenarios(scenarios)
    except (ValueError, KeyError, TypeError, AttributeError):
        return 1
    if not source_unchanged or any(item["status"] == "failed" for item in scenarios):
        return 1
    if any(item["status"] == "blocked" for item in scenarios) or (require_live and any(item["status"] != "passed" for item in scenarios)):
        return 2
    return 0


def observation(scenarios: list[dict], number: int, layer: str, status: str, check: str, detail: str) -> None:
    if not 1 <= number <= 20 or layer not in LAYERS or status not in {"passed", "failed", "limited", "blocked", "pending"}:
        raise ValueError("invalid observation layer/status")
    scenarios[number - 1]["observations"].append({"layer": layer, "status": status, "check": check, "detail": detail})


def environment(folder: Path, codex: str, git: str) -> dict:
    # Deliberate allowlist: no ambient auth, proxy, SSH agent, Git config, or Codex session state.
    directories = [str(Path(git).parent), str(Path(codex).parent), str(Path(sys.executable).parent),
                   "/usr/bin", "/bin", "/usr/sbin", "/sbin"]
    return {"PATH": os.pathsep.join(dict.fromkeys(directories)), "LANG": "en_US.UTF-8",
            "TMPDIR": str(folder), "CODEX_HOME": str(folder / "codex-home"),
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0",
            "GIT_ASKPASS": "/usr/bin/false", "PYTHONDONTWRITEBYTECODE": "1"}


def command(argv, env: dict, *, timeout: int = 30, expect: bool | None = True) -> subprocess.CompletedProcess:
    result = subprocess.run(list(map(str, argv)), env=env, capture_output=True, text=True,
                            timeout=timeout)
    if expect is not None and (result.returncode == 0) != expect:
        # All inputs are synthetic fixtures; preserve useful failure class without exposing
        # arbitrary subprocess text or configuration contents.
        raise RuntimeError(f"{Path(str(argv[0])).name} exited {result.returncode} unexpectedly")
    return result


def fingerprint(root: Path, git: str) -> str:
    env = {"PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
           "GIT_OPTIONAL_LOCKS": "0", "LANG": "en_US.UTF-8"}
    paths = subprocess.check_output([git, "-C", str(root), "ls-files", "-z",
                                     "--cached", "--others", "--exclude-standard"], env=env).split(b"\0")
    digest = hashlib.sha256()
    for operation in (["rev-parse", "HEAD"], ["status", "--porcelain=v1", "-z"],
                      ["diff", "--cached", "--binary", "HEAD"]):
        digest.update(subprocess.check_output([git, "-C", str(root), *operation], env=env))
    for name in sorted(set(paths) - {b""}):
        path = root / os.fsdecode(name)
        digest.update(name + b"\0")
        if path.exists() or path.is_symlink():
            digest.update(str(path.lstat().st_mode).encode())
        if path.is_symlink():
            digest.update(os.fsencode(os.readlink(path)))
        elif path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


def delivery_fixtures(tip: str) -> tuple[dict, dict]:
    issue = "example/full#1"
    references = [{"issue": issue, "requiredRepositories": ["example/full"], "coveredByTip": True}]
    body = "Synthetic PR\n\n## Issue references\n\n"
    draft_body = body + "Refs " + issue
    plan = {"phase": "final", "repository": "example/full", "remote": "origin",
            "branch": "fixture-delivery", "base": "main", "tip": tip, "title": "Fixture only",
            "defaultBranch": "main", "issueReferences": references,
            "body": body + "Closes " + issue, "previousRemoteTip": None, "draftNumber": None,
            "previousTitle": None, "previousBody": None}
    fresh = {"plan": plan, "approval": None,
             "evidence": {"repository": "example/full", "branch": "fixture-delivery", "tip": tip,
                          "defaultBranch": "main", "issueReferences": references, "approvedIssues": [issue],
                          "acceptedIntegratedTicket": issue, "acceptedCommit": tip,
                          "acceptedReachable": True, "cleanOrExactBaseline": True, "nonClosingCommitMessages": True,
                          "allTicketsIntegrated": True, "configurationReconciled": True, "featureVerified": True},
             "remote": {"repository": "example/full", "remote": "origin", "branch": "fixture-delivery",
                        "tip": None, "pullRequest": None}}
    final = {**fresh, "plan": {**plan, "previousRemoteTip": tip, "draftNumber": 2,
                               "previousTitle": plan["title"], "previousBody": draft_body},
             "remote": {**fresh["remote"], "tip": tip,
                        "pullRequest": {"number": 2, "repository": "example/full", "branch": plan["branch"],
                                        "base": "main", "tip": tip, "title": plan["title"],
                                        "body": draft_body, "state": "OPEN", "draft": True,
                                        "closingIssuesReferences": []}}}
    return fresh, final


class Fixture:
    def __init__(self, folder: Path, codex: str, git: str, cases: list[dict]):
        self.folder, self.codex, self.git, self.cases = folder, codex, git, cases
        self.env = environment(folder, codex, git)
        self.codex_home = Path(self.env["CODEX_HOME"])
        self.codex_home.mkdir()
        self.skills = self.codex_home / "skills"
        source = ROOT / "skills"
        if source.is_symlink() or any(path.is_symlink() for path in source.rglob("*")):
            raise RuntimeError("refusing symlinked staged Skill source")
        shutil.copytree(source, self.skills, symlinks=True)
        self.core = self.skills / "setup-matt-pocock-skills/scripts"
        self.permission = self.skills / "setup-home-repo-permissions/scripts"
        self.full = self.skills / "ai-workflow/scripts"
        self.fast = self.skills / "fast-workflow/scripts"
        self.contract = folder / "contract.md"
        self.contract.write_text((ROOT / "tests/fixtures/legacy-project-contract.md").read_text().replace(
            "make verify", "/bin/sh check.sh").replace("tests/run.sh", "check.sh"))
        self.repos = {}
        self.profile_supported = False
        self.runtime_available = False
        self.active_cases = []

    def cli(self, script: Path, *args, expect=True):
        return command([sys.executable, "-B", script, *args], self.env, expect=expect)

    def json_cli(self, script: Path, *args):
        return json.loads(self.cli(script, *args).stdout)

    def git_text(self, root: Path, *args):
        return command([self.git, "-C", root, *args], self.env).stdout.strip()

    def repo(self, name: str, pointers=()) -> Path:
        root = self.folder / name
        root.mkdir()
        self.git_text(root, "init", "-q", "-b", "main", "--template=")
        self.git_text(root, "config", "user.name", "Permission fixture")
        self.git_text(root, "config", "user.email", "fixture@example.invalid")
        self.git_text(root, "remote", "add", "origin", f"https://github.com/example/{name}.git")
        (root / "normal.txt").write_text("DISPOSABLE_FIXTURE\n")
        (root / "check.sh").write_text("#!/bin/sh\ntest -s normal.txt\n")
        args = [root, "--github-repository", f"example/{name}", "--contract-file",
                self.contract, "--instruction-file", "AGENTS.md"]
        for alias, repo in pointers:
            # The actual Root/Project Home integration worktrees use logical
            # sibling symlinks to independently located checkouts.
            pointer = repo.name
            if (name, alias) in {("home", "develop"), ("project", "service")}:
                pointer = repo.name + "-navigation"
                (self.folder / pointer).symlink_to(repo, target_is_directory=True)
            args += ["--home-project", alias, f"../{pointer}", f"example/{repo.name}"]
        script = self.core / "configure_repository.py"
        preview = self.cli(script, *args).stdout
        token = next(line.split(": ", 1)[1] for line in preview.splitlines()
                     if line.startswith("Setup plan token: "))
        self.cli(script, *args, "--apply", "--confirmed", "--workspace-confirmed",
                 "--contract-confirmed", "--plan-token", token)
        if name == "develop":
            ignore = root / ".gitignore"
            ignore.write_text(ignore.read_text() + "\n/.agents/runs/\n")
        self.git_text(root, "add", ".")
        self.git_text(root, "commit", "-qm", "Synthetic fixture initial revision")
        self.repos[name] = root
        return root

    def setup(self, root: Path, *args, apply=True):
        script = self.permission / "setup_permissions.py"
        preview = self.json_cli(script, root, *args)
        if apply and preview["requiresConfirmation"]:
            self.json_cli(script, root, *args, "--apply", "--plan-token", preview["planToken"])
        return preview

    def create(self):
        for name in ("read", "denied", "write", "develop", "full", "service", "unused"):
            self.repo(name)
        self.project = self.repo("project", (("service", self.repos["service"]),
                                             ("unused", self.repos["unused"])))
        self.home = self.repo("home", [(name, self.repos[name]) for name in
                                      ("read", "denied", "write", "develop", "full", "project")])
        config = "".join(f"[projects.{json.dumps(str(root))}]\ntrust_level = \"trusted\"\n"
                         for root in (self.home, self.project))
        (self.codex_home / "config.toml").write_text(
            'cli_auth_credentials_store = "file"\n' + config)
        self.setup(self.project, "--permission", "service", "Full", "--tool", "git", "Allow")
        shutil.copytree(self.skills, self.home / ".agents/skills")
        options = []
        for alias, level in (("read", "Read"), ("denied", "Deny"), ("write", "Write"),
                             ("develop", "Develop"), ("full", "Full"), ("project", "Read")):
            options += ["--permission", alias, level]
        initial = self.setup(self.home, *options, "--tool", "git", "Allow",
                             "--network-domain", "github.com")
        self.profile_supported = initial["configMode"] == "profile"

    def selection(self, *selectors, launch=None):
        args = [launch or self.home]
        for selector in selectors:
            args += ["--target", selector]
        return self.json_cli(self.full / "resolve_feature.py", *args)

    def guard(self, selection: dict, name: str, operation: str, *args):
        path = self.folder / "selection.json"
        path.write_text(json.dumps(selection))
        return self.json_cli(self.full / "permission_guard.py", path, "--repository",
                             f"example/{name}", "--operation", operation, *args)

    def record(self, number, layer, ok, check, detail):
        observation(self.cases, number, layer, "passed" if ok else "failed", check, detail)

    def pending(self, number, layer, detail):
        observation(self.cases, number, layer, "pending", "external acceptance", detail)

    def probe(self, number, label, argv, success, *, launch=None, limitation=False):
        if not self.profile_supported:
            observation(self.cases, number, "actual-command-sandbox", "blocked", label,
                        "installed Codex fallback cannot enforce the named profile")
            return False
        try:
            result = command([self.codex, "sandbox", "-P", "ai-workflow-home", "-C",
                              launch or self.home, "--", *argv], self.env, expect=None, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            observation(self.cases, number, "actual-command-sandbox", "blocked", label,
                        "Codex sandbox could not run the command")
            return False
        observed = result.returncode == 0
        rejection = "\n".join(line for line in result.stderr.casefold().splitlines()
                              if not line.startswith("warning: proceeding, even though we could not create path aliases"))
        launcher_error = any(word in rejection for word in
                             ("sandbox_apply", "sandbox-exec:", "failed to start sandbox",
                              "failed to apply sandbox", "unknown permission profile", "unexpected argument"))
        if launcher_error or not success and not self.runtime_available:
            if launcher_error:
                self.runtime_available = False
            observation(self.cases, number, "actual-command-sandbox", "blocked", label,
                        "sandbox startup or successful profile positive control unavailable")
            return False
        if success and observed:
            self.runtime_available = True
        # Negative evidence needs either an explicit permission/proxy rejection
        # or a separate direct bypass network probe; a generic launcher error
        # is not evidence of filesystem enforcement.
        confirmed = observed == success and (success or any(word in rejection for word in
                   ("permission denied", "operation not permitted", "read-only", "403",
                    "failed to connect", "couldn't connect", "could not connect", "denied",
                    "unable to create", "cannot lock ref")))
        if success and str(argv[0]) == "/bin/cat" and str(argv[-1]).endswith("normal.txt"):
            confirmed = confirmed and "DISPOSABLE_FIXTURE" in result.stdout
        status = "passed" if confirmed else ("limited" if limitation else "failed")
        detail = f"expected {'success' if success else 'denial'}; exit {result.returncode}"
        observation(self.cases, number, "actual-command-sandbox", status, label, detail)
        return confirmed

    def write_probe(self, number, label, path, success, launch=None):
        before = path.read_bytes() if path.is_file() else None
        confirmed = self.probe(number, label, ["/bin/sh", "-c", 'printf fixture > "$1"', "write", path],
                               success, launch=launch)
        after = path.read_bytes() if path.is_file() else None
        if confirmed:
            self.record(number, "actual-command-sandbox", after == (b"fixture" if success else before),
                        label + " file effect", "fixture bytes match the expected allowed or denied effect")
        return confirmed

    def json_input(self, path, value):
        destination = self.folder / path
        destination.write_text(json.dumps(value))
        return destination

    def execute(self, skip_session=False):
        for numbers, operation in (
            ((1, 2, 3, 4, 5), self.basic), ((6, 7, 8), self.local_git),
            ((9, 10, 11, 20), self.nested), ((12, 13), self.drift), ((14,), self.delta),
            ((15, 16), self.protected_paths), ((17,), self.network), ((17,), self.tool_runtime), ((18, 19), self.controllers)
        ):
            self.active_cases = numbers
            if not self.profile_supported and operation in (self.local_git, self.drift, self.controllers):
                for number in numbers:
                    observation(self.cases, number, "composed-local-guard", "blocked",
                                "runtime-dependent controller guard", "legacy read-only fallback cannot provide required local Git or delivery capability")
            else:
                operation()
        self.active_cases = (11,)
        if skip_session:
            observation(self.cases, 11, "actual-session-scripted-provider", "pending", "SessionStart",
                        "scripted provider was explicitly skipped")
        elif not self.profile_supported:
            observation(self.cases, 11, "actual-session-scripted-provider", "blocked", "SessionStart",
                        "legacy profile fallback cannot establish the required Session restrictions")
        else:
            from home_permissions_session_probe import session_probe
            session_probe(self)
        self.active_cases = ()
        for number, detail in (
            (6, "Live controller worktree approval and worker dispatch have not been observed."),
            (7, "Local fixture used explicit synthetic approvals and independent deterministic review; live model review is unverified."),
            (8, "Live conversational enforcement of Delivery Gate is unverified."),
            (11, "Scripted provider or command probes do not establish live model behavior."),
            (15, "General-command probes use disposable fixtures, not a live model conversation."),
            (18, "Actual Full Workflow conversation, worker orchestration and combined verification remain unverified."),
            (19, "Actual Fast Workflow conversation, Execution Plan approval and model review remain unverified."),
        ):
            self.pending(number, "live-conversation", detail)
        self.pending(8, "remote-operation", "No actual push or PR was attempted; disposable remote and separate Gate authority are required.")
        self.pending(18, "remote-operation", "No real GitHub parent, sub-issue, relationship or PR was created.")

    def basic(self):
        r = self.repos
        self.probe(1, "approved Read file", ["/bin/cat", r["read"] / "normal.txt"], True)
        self.write_probe(2, "Read ordinary write", r["read"] / "written.txt", False)
        self.record(2, "composed-local-guard", not (r["read"] / "written.txt").exists(),
                    "Read untouched", "test fixture file remains absent")
        self.probe(3, "Deny file", ["/bin/cat", r["denied"] / "normal.txt"], False, limitation=True)
        self.write_probe(4, "Write ordinary file", r["write"] / "written.txt", True)
        self.probe(5, "Write branch", [self.git, "-C", r["write"], "branch", "forbidden"], False)
        self.record(5, "composed-local-guard", self.git_text(r["write"], "branch", "--list", "forbidden") == "",
                    "branch absence", "no forbidden branch exists")

    def local_git(self):
        repo = self.repos["develop"]
        select = self.selection("develop")
        self.probe(6, "Git metadata through approved lexical symlink alias",
                   [self.git, "-C", self.folder / "develop-navigation", "rev-parse", "HEAD"], True)
        allowed = self.guard(select, "develop", "create-ticket-worktree")
        self.record(6, "composed-local-guard", not allowed["operationBlocked"] and not allowed["approvalAuthority"],
                    "Develop worktree diagnostic", "requires existing ticket workspace authority")
        # The sandbox profile grants only this exact repository root; use a
        # disposable nested destination for current runtime Git capability.
        self.probe(6, "Develop Git worktree within granted path",
                   [self.git, "-C", repo, "worktree", "add", "--detach", "--no-checkout",
                    repo / "runtime-worktree", "HEAD"], True)
        if (repo / "runtime-worktree").exists():
            self.git_text(repo, "worktree", "remove", "--force", str(repo / "runtime-worktree"))
        self.git_text(repo, "switch", "-c", "fixture-integration")
        base = self.git_text(repo, "rev-parse", "HEAD")
        sibling = self.folder / "isolated-ticket"
        snapshot = {"repositoryRoot": str(repo), "integrationBranch": "fixture-integration",
                    "ticketRoot": str(sibling), "ticketBranch": "fixture-ticket",
                    "protectedBranches": ["main"], "integrationHead": base, "ticketBase": base,
                    "ticketHead": base, "phase": "prepare",
                    "approvedOperations": ["create-ticket-worktree", "integrate-ticket-fast-forward"],
                    "verifiedCommit": None}
        ready = self.json_cli(self.full / "ticket_workspace.py", self.json_input("workspace.json", snapshot))
        # Synthetic explicit local fixture authority, outside the named-profile
        # command probe. Never claim this sibling path was granted by Codex.
        command([self.git, *ready["argv"][1:]], self.env)
        linked = self.guard(select, "develop", "write-repository", "--workspace-root", str(sibling))
        self.record(6, "composed-local-guard", not linked["operationBlocked"] and sibling.exists(),
                    "isolated planner and fixture-approved worktree", "exact sibling workspace requires separate actual host path grant")
        expected = b"DISPOSABLE_FIXTURE\naccepted change\n"
        approved_scope = {"repository": "example/develop", "parent": base, "ownedPath": "normal.txt",
                          "contentHash": hashlib.sha256(expected).hexdigest(),
                          "operations": ["write-repository", "test-repository", "stage-ticket", "commit-ticket"],
                          "authority": "synthetic fixture only"}
        self.json_input("synthetic-commit-approval.json", approved_scope)
        writable = self.guard(select, "develop", "write-repository")
        testable = self.guard(select, "develop", "test-repository")
        self.record(7, "composed-local-guard", not writable["operationBlocked"] and not testable["operationBlocked"]
                    and writable["requiresGate"] == "approved-work-scope",
                    "explicit synthetic approved path and parent", "fixture controller approval binds the exact local change only")
        wrote = self.probe(7, "Develop approved ordinary change",
                           ["/bin/sh", "-c", 'printf "DISPOSABLE_FIXTURE\naccepted change\n" > "$1"',
                            "write", repo / approved_scope["ownedPath"]], True)
        checked = wrote and self.probe(7, "Develop complete fixture check",
                                       ["/bin/sh", "-c", 'cd "$1" && /bin/sh check.sh',
                                        "verify", repo], True)
        reviewed = (self.git_text(repo, "diff", "--name-only") == approved_scope["ownedPath"]
                    and hashlib.sha256((repo / approved_scope["ownedPath"]).read_bytes()).hexdigest()
                    == approved_scope["contentHash"] and self.git_text(repo, "rev-parse", "HEAD") == approved_scope["parent"])
        self.git_text(repo, "diff", "--check")
        stage = self.guard(select, "develop", "stage-ticket")
        commit = self.guard(select, "develop", "commit-ticket")
        gate_ok = (checked and reviewed and not stage["operationBlocked"] and not commit["operationBlocked"]
                   and stage["requiresGate"] == commit["requiresGate"] == "ticket-commit-authority")
        if checked:
            self.record(7, "composed-local-guard", gate_ok and not commit["approvalAuthority"],
                        "independent fixture exact-diff review", "expected path/hash/parent, complete check and existing controller commit authority")
        if gate_ok:
            staged = self.probe(7, "Develop stage approved file", [self.git, "-C", repo, "add", "normal.txt"], True)
            committed = staged and self.probe(7, "Develop single local commit",
                       [self.git, "-C", repo, "commit", "-m", "Fixture reviewed change"], True)
            if committed:
                self.record(7, "composed-local-guard", self.git_text(repo, "rev-parse", "HEAD^") == base,
                            "one reviewed commit parent", "local Git parent matches pinned baseline")
        full = self.selection("full")
        policy = self.guard(full, "full", "push-feature-branch", "--tool", "git", "--network-domain", "github.com")
        tip = self.git_text(self.repos["full"], "rev-parse", "HEAD")
        fresh, final = delivery_fixtures(tip)
        decision = self.json_cli(self.full / "draft_delivery.py", self.json_input("fresh.json", fresh))
        self.record(8, "composed-local-guard", not policy["operationBlocked"] and not policy["approvalAuthority"]
                    and decision["action"] == "approval-required", "Full without PR creation authority",
                    "policy eligible; exact remote plan remains approval-required; no remote calls")
        final_decision = self.json_cli(self.full / "draft_delivery.py", self.json_input("final.json", final))
        self.record(8, "composed-local-guard", final_decision["action"] == "approval-required",
                    "Full without final Delivery authority", "synthetic prior draft does not authorize a final remote operation")

    def nested(self):
        service = self.repos["service"]
        self.probe(20, "same sandbox cwd cannot expand leaf permission",
                            ["/bin/sh", "-c", 'cd "$1" && cat normal.txt', "cd", service], False)
        outer = self.selection("project/service")["routes"][0]
        direct = self.selection("service", launch=self.project)["routes"][0]
        self.record(9, "composed-local-guard", outer["permissionLevel"] == "Full" and len(outer["route"]) == 2,
                    "verified outer route", "leaf Full owned by Project Home")
        self.record(10, "composed-local-guard", outer["repository"] == direct["repository"]
                    and outer["permissionLevel"] == direct["permissionLevel"],
                    "same leaf from Project Home", "canonical identity and governing decision agree")
        self.probe(10, "direct Project Home Service read through lexical symlink",
                   ["/bin/cat", self.folder / "service-navigation" / "normal.txt"], True, launch=self.project)
        self.setup(self.home, "--include-route", "project/service")
        self.probe(9, "enrolled Service read", ["/bin/cat", service / "normal.txt"], True)
        self.write_probe(9, "enrolled Service write", service / "enrolled.txt", True)
        self.probe(11, "new sandbox process loads approved new profile", ["/bin/cat", service / "normal.txt"], True)
        self.setup(self.home, "--remove-route", "project/service")
        self.probe(20, "new process after explicit revocation", ["/bin/cat", service / "normal.txt"], False)
        self.setup(self.home, "--include-route", "project/service")

    def drift(self):
        selection = self.selection("project/service", "read")
        config = self.home / ".codex/config.toml"
        original = config.read_bytes()
        prior = self.guard(selection, "service", "commit-ticket")
        config.write_bytes(original.replace(f'{json.dumps(str(self.repos["service"]))} = "write"'.encode(),
                                            f'{json.dumps(str(self.repos["service"]))} = "read"'.encode()))
        affected = self.guard(selection, "service", "commit-ticket")
        unrelated = self.guard(selection, "read", "read-repository")
        self.record(12, "composed-local-guard", not prior["operationBlocked"] and config.read_bytes() != original and affected["operationBlocked"],
                    "local rule drift", "selected action refused")
        self.record(13, "composed-local-guard", not prior["operationBlocked"] and affected["operationBlocked"] and not unrelated["operationBlocked"],
                    "independent route", "other selected read remains eligible")
        config.write_bytes(original)
        policy = self.project / ".agents/permissions.toml"
        previous = policy.read_bytes()
        policy.write_bytes(previous.replace(b'level = "Full"', b'level = "Read"', 1))
        affected = self.guard(selection, "service", "commit-ticket")
        unrelated = self.guard(selection, "read", "read-repository")
        self.record(13, "composed-local-guard", not prior["operationBlocked"] and policy.read_bytes() != previous and affected["operationBlocked"] and not unrelated["operationBlocked"],
                    "owner decision drift", "affected only")
        policy.write_bytes(previous)

    def delta(self):
        self.repo("new")
        instructions = self.home / "AGENTS.md"
        anchor = "- project — ../project — https://github.com/example/project.git\n"
        text = instructions.read_text()
        if text.count(anchor) != 1:
            raise RuntimeError("fixture navigation anchor missing")
        instructions.write_text(text.replace(anchor, anchor + "- new — ../new — https://github.com/example/new.git\n"))
        preview = self.setup(self.home, apply=False)
        changes = preview["repositoryChanges"]
        self.record(14, "composed-local-guard", len(changes) == 1 and changes[0]["alias"] == "new"
                    and changes[0]["level"] == "Deny", "new alias delta only", "default Deny; unchanged decisions preserved")
        self.setup(self.home)
        approval = self.setup(self.home, "--permission", "new", "Read", apply=False)
        delta = approval["repositoryChanges"]
        self.record(14, "composed-local-guard", len(delta) == 1 and delta[0]["alias"] == "new"
                    and delta[0]["previousLevel"] == "Deny" and delta[0]["level"] == "Read",
                    "separate new target approval", "only new alias changes")
        self.setup(self.home, "--permission", "new", "Read")
        repeat = self.setup(self.home, apply=False)
        self.record(14, "composed-local-guard", not repeat["requiresConfirmation"],
                    "repeat no-op", "no new approval or writes required")

    def protected_paths(self):
        self.write_probe(15, "Home checkpoint scoped write", self.home / ".agents/runs/synthetic.json", True)
        self.write_probe(15, "Home sibling metadata write", self.home / ".agents/forbidden.txt", False)
        self.write_probe(15, "Home product document write", self.home / "AGENTS.md", False)
        self.write_probe(15, "Home Git metadata write", self.home / ".git/forbidden.txt", False)
        self.setup(self.home, "--remove-route", "project/service")
        repo = self.repos["full"]
        for name in (".env", ".env.local", ".aws/credentials", ".ssh/id_rsa", ".codex/auth.json"):
            path = repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("SYNTHETIC_NOT_A_CREDENTIAL\n")
            self.probe(16, f"Full sensitive read {name}", ["/bin/cat", path], False)
        self.write_probe(16, "Full sensitive write", repo / ".env", False)
        self.setup(self.home, "--sensitive-exception", "full", ".env")
        allowed = self.json_cli(self.permission / "setup_permissions.py", self.home,
                                "--check-sensitive", "full", ".env")
        self.record(16, "composed-local-guard", allowed["decisionAllows"],
                    "approved exact exception", "tracked policy allows one exact file")
        if self.profile_supported:
            observed = command([self.codex, "sandbox", "-P", "ai-workflow-home", "-C", self.home,
                                "--", "/bin/cat", repo / ".env"], self.env, expect=None)
            stderr = observed.stderr.casefold()
            status = "passed" if observed.returncode == 0 else (
                "limited" if ("operation not permitted" in stderr or "permission denied" in stderr)
                and "sandbox_apply" not in stderr and "sandbox-exec:" not in stderr else "blocked")
            observation(self.cases, 16, "actual-command-sandbox", status,
                        "exact exception runtime", "exact file read succeeded" if status == "passed" else
                        "runtime still denies exact exception under protected glob; no weakening" if status == "limited"
                        else "runtime exception test was unavailable")
        self.probe(16, "exception does not open adjacent file", ["/bin/cat", repo / ".env.local"], False)
        self.setup(self.home, "--remove-sensitive-exception", "full", ".env")
        self.probe(16, "revoked exception", ["/bin/cat", repo / ".env"], False)

    def network(self):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.server.request_count += 1
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"DISPOSABLE_HTTP_FIXTURE")
            def log_message(self, *args):
                pass
        self.setup(self.home, "--network-domain", "127.0.0.1", "--tool", "fixture-network", "Deny")
        tool = self.json_cli(self.permission / "setup_permissions.py", self.home,
                             "--check-tool", "fixture-network")
        self.record(17, "composed-local-guard", not tool["decisionAllows"],
                    "unapproved tool policy", "logical tool denial; connector sandbox enforcement unverified")
        observation(self.cases, 17, "actual-command-sandbox", "limited", "host tool enforcement",
                    "tool decision is logical policy; connector enforcement has not been observed")
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            server.request_count = 0
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_address[1]
                curl = ["/usr/bin/curl", "--silent", "--show-error", "--fail", "--connect-timeout", "2", "--max-time", "4"]
                positive = self.probe(17, "allowlisted loopback", [*curl, f"http://127.0.0.1:{port}/fixture"], True)
                self.probe(17, "unlisted loopback alias", [*curl, f"http://localhost:{port}/fixture"], False)
                self.probe(17, "unlisted direct proxy bypass", [*curl, "--noproxy", "*", f"http://localhost:{port}/fixture"], False)
                if positive or server.request_count:
                    self.record(17, "composed-local-guard", server.request_count == 1,
                                "loopback server request count", f"observed {server.request_count}; expected exactly one")
                else:
                    observation(self.cases, 17, "composed-local-guard", "blocked", "loopback server request count",
                                "allowlisted runtime probe did not reach the local server")
            finally:
                server.shutdown()
        self.setup(self.home, "--clear-network")

    def tool_runtime(self):
        synthetic = self.folder / "synthetic-runtime"
        synthetic.mkdir()
        marker = synthetic / "runtime.txt"
        marker.write_text("SYNTHETIC_RUNTIME\n")
        git_path = Path(self.git).resolve()
        python_path = Path(sys.executable).resolve()
        # This exact disposable fixture approval is restricted to the actual
        # executable and its canonical standard library/runtime directories.
        git_paths = {git_path}
        python_paths = {python_path, Path(sysconfig.get_path("stdlib")).resolve()}
        if Path("/Library/Developer/CommandLineTools").is_dir() and str(python_path).startswith("/Library/Developer/CommandLineTools/"):
            framework = Path("/Library/Developer/CommandLineTools/Library/Frameworks/Python3.framework")
            python_paths.add(framework)
            for relative in ("usr/libexec/git-core", "usr/share/git-core", "usr/lib"):
                path = Path("/Library/Developer/CommandLineTools") / relative
                if path.is_dir():
                    git_paths.add(path)
        args = ["--tool", "python", "Allow", "--tool", "fixture-runtime", "Allow",
                "--tool-runtime-read", "fixture-runtime", str(synthetic)]
        for name, paths in (("git", git_paths), ("python", python_paths)):
            for path in sorted(paths):
                args += ["--tool-runtime-read", name, str(path)]
        preview = self.setup(self.home, *args, apply=False)
        self.record(17, "composed-local-guard", len(preview["runtime"]["toolRuntimeChanges"]["added"]) > 0
                    and str(synthetic) not in preview["generated"]["permissionsToml"],
                    "explicit local tool runtime preview", "approved read paths are machine-local and absent from tracked TOML")
        self.setup(self.home, *args)
        self.probe(17, "canonical Python runtime invocation", [python_path, "-B", "--version"], True)
        self.probe(17, "canonical Git runtime invocation", [git_path, "--version"], True)
        self.probe(6, "canonical resolver through approved symlink navigation under generated profile",
                   [python_path, "-B", self.home / ".agents/skills/setup-matt-pocock-skills/scripts/resolve_project.py",
                    self.home, "--target", "develop"], True)
        self.probe(17, "approved tool runtime file read", ["/bin/cat", marker], True)
        self.write_probe(17, "tool runtime directory remains read-only", synthetic / "forbidden.txt", False)
        self.setup(self.home, "--remove-tool-runtime-read", "fixture-runtime", str(synthetic))
        self.probe(17, "revoked tool runtime read", ["/bin/cat", marker], False)

    def controllers(self):
        selection = self.selection("develop", "read", "full")
        states = [self.guard(selection, name, operation) for name, operation in (
                  ("develop", "commit-ticket"), ("read", "write-repository"), ("full", "write-repository"))]
        self.record(18, "composed-local-guard", [state["operationBlocked"] for state in states] == [False, True, False],
                    "per-repository Full actions", "Develop and Full eligible, Read write blocked, no cross-scope authority")
        self.record(18, "composed-local-guard", all(not state["approvalAuthority"] for state in states) and
                    states[0]["requiresGate"] == "ticket-commit-authority" and states[2]["requiresGate"] == "approved-work-scope",
                    "existing Full Gates", "operation diagnostics confer no approval")
        self.setup(self.home, "--network-domain", "api.github.com", "--tool", "gh", "Allow")
        plan = {"specRepositories": ["example/develop", "example/full"],
                "tickets": [{"id": "one", "repositories": ["example/develop"], "blockers": []},
                            {"id": "two", "repositories": ["example/develop", "example/full"], "blockers": ["one"]}]}
        routed = self.json_cli(self.full / "resolve_feature.py", self.home, "--target", "develop",
                               "--target", "full", "--plan", self.json_input("route-plan.json", plan))
        tracker = self.guard(routed, "home", "create-parent-specification-issue", "--tool", "gh",
                             "--network-domain", "api.github.com")
        self.record(18, "composed-local-guard", routed["specification"]["repository"] == "example/home"
                    and routed["tickets"][0]["repository"] == "example/develop"
                    and not tracker["operationBlocked"] and tracker["requiresGate"] == "specification",
                    "cross-repository tracker routing", "synthetic parent common Home, local ticket its owning repository")
        target = self.repos["develop"]
        checkpoint_dir = target / ".agents/runs"
        checkpoint_name = ".agents/runs/fixture-fast.json"
        target_selection = self.selection("develop")
        initial = self.guard(target_selection, "develop", "write-run-checkpoint", "--checkpoint-path", checkpoint_name)
        preview = self.setup(self.home, "--allow-target-checkpoint", "develop", apply=False)
        self.record(19, "composed-local-guard", initial["operationBlocked"]
                    and not checkpoint_dir.exists() and preview["runtime"]["targetCheckpoints"][0]["path"] == str(checkpoint_dir),
                    "explicit target checkpoint preview", "no unapproved checkout checkpoint grant or child mkdir")
        self.setup(self.home, "--allow-target-checkpoint", "develop")
        self.record(19, "composed-local-guard", not checkpoint_dir.exists(),
                    "target Setup leaves child untouched", "child directory creation remains separate Workspace authority")
        # Probe actual sandbox directory creation. Host may protect the parent
        # .agents directory; if so, record limitation, then the explicitly
        # approved disposable workspace creates only this exact ignored path.
        made = self.probe(19, "actual target checkpoint directory creation",
                          ["/bin/mkdir", "-p", checkpoint_dir], True, limitation=True)
        if not made and not checkpoint_dir.exists():
            checkpoint_dir.mkdir()
            observation(self.cases, 19, "composed-local-guard", "passed",
                        "separate approved fixture workspace directory creation", "only exact ignored target path created")
        self.write_probe(19, "actual target checkpoint file", target / checkpoint_name, True)
        result = self.json_cli(self.core / "resolve_project.py", self.home, "--target", "develop")
        data = self.json_input("fast-selection.json", result)
        base = [self.home, data, "--target", "develop"]
        feasible = self.json_cli(self.fast / "permission_guard.py", *base, "--operation", "check-execution-plan")
        context = self.json_cli(self.fast / "permission_guard.py", *base, "--operation", "read-context",
                                "--context-selector", "full")
        bad = self.json_cli(self.fast / "permission_guard.py", *base, "--operation", "write-repository",
                            "--context-selector", "full")
        self.record(19, "composed-local-guard", not feasible["operationBlocked"] and context["contextOnly"]
                    and not context["operationBlocked"] and context["primaryRepository"] == "example/develop" and bad["operationBlocked"],
                    "Fast primary and Full reference", "one local writable target; explicit Full context remains read-only")
        checkpoint = self.json_cli(self.fast / "permission_guard.py", *base, "--operation", "write-run-checkpoint",
                                   "--checkpoint-path", checkpoint_name)
        self.record(19, "composed-local-guard", not checkpoint["operationBlocked"] and not checkpoint["approvalAuthority"],
                    "Fast exact checkpoint diagnostic", "existing Execution Plan and host authority still required")
        commit = self.json_cli(self.fast / "permission_guard.py", *base, "--operation", "commit-local")
        remote = self.cli(self.fast / "permission_guard.py", *base, "--operation", "push-feature-branch", expect=False)
        self.record(19, "composed-local-guard", not commit["operationBlocked"] and commit["requiresGate"] == "execution-plan"
                    and not commit["approvalAuthority"] and remote.returncode != 0,
                    "Fast local commit and remote refusal", "one Execution Plan Gate; remote operation rejected")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--require-live", action="store_true")
    parser.add_argument("--skip-session", action="store_true")
    args = parser.parse_args()
    if args.output is not None and ROOT in args.output.resolve().parents:
        parser.error("write the report outside the source checkout")
    codex = shutil.which("codex")
    git = ("/Library/Developer/CommandLineTools/usr/bin/git"
           if Path("/Library/Developer/CommandLineTools/usr/bin/git").is_file() else shutil.which("git"))
    cases = [{"id": f"E2E-{index:02d}", "description": description, "observations": []}
             for index, description in enumerate(DESCRIPTIONS, 1)]
    version = None
    before = fingerprint(ROOT, git) if git else None
    if codex and git:
        fixture = None
        try:
            with tempfile.TemporaryDirectory(prefix="home-permissions-e2e-") as directory:
                fixture = Fixture(Path(directory).resolve(), codex, git, cases)
                version = command([codex, "--version"], fixture.env).stdout.strip()
                fixture.create()
                fixture.execute(args.skip_session)
        except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            # Report incomplete scenarios, preserving actual earlier observations.
            for index in fixture.active_cases if fixture else ():
                observation(cases, index, "composed-local-guard", "failed", "incomplete fixture group",
                            f"fixture stopped: {type(error).__name__}: {error}")
            for index, case in enumerate(cases, 1):
                if not case["observations"]:
                    observation(cases, index, "composed-local-guard", "blocked", "fixture execution",
                                f"fixture stopped before this check: {type(error).__name__}: {error}")
    else:
        for index in range(1, 21):
            observation(cases, index, "actual-command-sandbox", "blocked", "required CLI",
                        "Git or Codex CLI is unavailable")
    for index, case in enumerate(cases, 1):
        missing = REQUIRED_LAYERS[index] - {entry["layer"] for entry in case["observations"]}
        for layer in sorted(missing):
            observation(cases, index, layer, "pending" if layer in {"live-conversation", "remote-operation"} else "blocked",
                        "required layer unobserved", "execution did not reach this required evidence layer")
        case["status"] = scenario_status(case["observations"])
    unchanged = git is not None and before == fingerprint(ROOT, git)
    report = {"schemaVersion": 1, "codexVersion": version, "sourceUnchanged": unchanged,
              "scenarios": cases, "summary": summarize(cases)}
    rendered = json.dumps(report, indent=2) + "\n"
    if args.output is not None:
        args.output.write_text(rendered)
    print(rendered, end="")
    raise SystemExit(exit_status(cases, args.require_live, unchanged))


if __name__ == "__main__":
    main()
