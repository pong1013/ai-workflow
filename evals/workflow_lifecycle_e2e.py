#!/usr/bin/env python3
"""Compose the local Workflow lifecycle in one disposable integration fixture.

Run from an integration checkout containing this file, or supply --root.
The release history, approval references and checkpoints are synthetic. The
product's public CLIs perform local writes only, against the disposable fixture.
No GitHub connection, remote write, live Codex approval or host install is used.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


LEGACY_REF = "d5f867a21eeca33cb5500166295abf328e6d9b34"
ROUTE_REF = "621a9f77b79eb3a0bb516fc414ef97ba66d2250f"  # Published v0.3.0
WORKFLOW = "ai-workflow/scripts"
UPDATE = "update-ai-workflow/scripts/update_workflow.py"
SETUP = "setup-matt-pocock-skills/scripts"
CONTRACT = ".agents/project-contract.md"
TRACKER = "docs/agents/issue-tracker.md"


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")
    return path


class Fixture:
    def __init__(self, root, candidate_ref, legacy_ref, scratch):
        self.root = root
        self.candidate_ref = candidate_ref
        self.legacy_ref = legacy_ref
        self.scratch = scratch
        self.home = scratch / "codex"
        self.home.mkdir()
        user_home = scratch / "home"
        user_home.mkdir()
        self.live = self.home / "skills"
        self.log = scratch / "commands.log"
        self.checks = []
        self.env = {
            **{key: value for key, value in os.environ.items()
               if not key.startswith("GIT_") and key not in {"GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"}},
            "HOME": str(user_home), "CODEX_HOME": str(self.home),
            "PYTHONDONTWRITEBYTECODE": "1", "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "Disposable fixture",
            "GIT_AUTHOR_EMAIL": "fixture@example.invalid", "GIT_COMMITTER_NAME": "Disposable fixture",
            "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        }

    def command(self, *args, cwd=None, success=True):
        args = list(map(str, args))
        cwd = cwd or self.scratch
        result = subprocess.run(args, cwd=cwd, env=self.env, text=True, capture_output=True)
        with self.log.open("a") as log:
            log.write(f"CMD {args!r} CWD {cwd}\nEXIT {result.returncode}\n"
                      f"{result.stdout}\n{result.stderr}\n")
        if (result.returncode == 0) != success:
            raise AssertionError(f"Unexpected exit {result.returncode}: {args}\n"
                                 f"{result.stdout}\n{result.stderr}")
        return result.stdout if success else result.stdout + result.stderr

    def cli(self, script, *args, success=True):
        return self.command(sys.executable, "-B", script, *args, success=success)

    def json(self, script, *args):
        return json.loads(self.cli(script, *args))

    def git(self, cwd, *args):
        return self.command("git", "-C", cwd, *args).strip()

    def archive(self, ref, destination):
        destination.mkdir()
        archive = subprocess.run(["git", "-C", str(self.root), "archive", ref],
                                 env=self.env, check=True, capture_output=True).stdout
        subprocess.run(["tar", "-xf", "-", "-C", str(destination)], env=self.env,
                       input=archive, check=True)

    def commit(self, root, message):
        self.git(root, "add", "-A")
        self.git(root, "-c", "commit.gpgsign=false", "commit", "-qm", message)
        return self.git(root, "rev-parse", "HEAD")

    def release(self, name, version, *, legacy_validator=False):
        source = self.scratch / name
        self.archive(self.candidate_ref, source)
        metadata = source / ".codex-plugin/plugin.json"
        plugin = json.loads(metadata.read_text())
        plugin["version"] = version
        write_json(metadata, plugin)
        if legacy_validator:
            # The predecessor is a deliberately synthetic managed package with
            # the genuine old Contract-only validator. It exercises rollback
            # and reverse migration while retaining managed Run support.
            # The validator imports its tracker rules from configure_repository.
            for script in ("validate_setup.py", "configure_repository.py"):
                relative = f"skills/{SETUP}/{script}"
                (source / relative).write_bytes(subprocess.check_output(
                    ["git", "-C", str(self.root), "show", f"{self.legacy_ref}:{relative}"], env=self.env))
        self.git(source, "init", "-q", "--template=")
        commit = self.commit(source, f"Disposable simulated release {version}")
        self.git(source, "tag", f"v{version}")
        return source, commit

    def setup(self, repository, name, skills, *, legacy=False, pointers=()):
        repository.mkdir()
        self.git(repository, "init", "-q", "--template=")
        self.git(repository, "remote", "add", "origin", f"https://github.com/example/{name}.git")
        (repository / "Makefile").write_text("verify:\n\t@echo verified\nunit:\n\t@echo tested\n")
        (repository / "tests").mkdir()
        focused = repository / "tests/run.sh"
        focused.write_text("#!/bin/sh\nexit 0\n")
        focused.chmod(0o755)
        (repository / "CLAUDE.md").write_text("# Local Claude policy\n\nOnly use fixture tooling.\n")
        (repository / "keep.txt").write_text("base\n")
        args = [repository, "--github-repository", f"example/{name}", "--remote-name", "origin"]
        if legacy:
            draft = self.scratch / "candidate/tests/fixtures/legacy-project-contract.md"
            args += ["--instruction-file", "AGENTS.md", "--contract-file", draft]
            approvals = ["--confirmed", "--workspace-confirmed", "--contract-confirmed"]
        else:
            draft = self.scratch / f"{name}-agents.md"
            draft.write_text("# Engineering agreement\n\nRun `make verify` for complete verification.\n"
                             "Run `make unit` for focused tests.\nNever modify generated schema files.\n")
            args += ["--agents-file", draft]
            approvals = ["--confirmed"]
        for alias, target in pointers:
            args += ["--home-project", alias, f"../{target.name}", f"example/{target.name}"]
        script = skills / SETUP / "configure_repository.py"
        token = re.search(r"Setup plan token: (\S+)", self.cli(script, *args))[1]
        self.cli(script, *args, "--apply", "--plan-token", token, *approvals)
        # The fixture explicitly authorizes its ignored checkpoint location.
        ignore = repository / ".gitignore"
        ignore.write_text(ignore.read_text() + "\n.agents/runs/\n")
        self.commit(repository, "Disposable Setup")

    def snapshot(self, repository):
        files = {
            path.relative_to(repository).as_posix(): (
                hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mode)
            for path in repository.rglob("*")
            if path.is_file() and ".git" not in path.relative_to(repository).parts
        }
        return (files, self.git(repository, "rev-parse", "HEAD"),
                self.git(repository, "ls-files", "--stage"),
                self.git(repository, "branch", "--show-current"))

    def version(self, operation, *args):
        return self.json(self.live / WORKFLOW / "run_version.py", operation,
                         "--codex-home", self.home, *args)

    def binding(self, controller="ai-workflow"):
        return self.version("start", "--controller", controller)["workflowVersion"]

    def policy(self, repository):
        return {"root": str(repository), **self.json(self.live / SETUP / "discover_project_policy.py", repository)}

    def checkpoint(self, repository, name, binding, controller="ai-workflow"):
        model = json.loads((self.live / controller / "references/state-machine.json").read_text())
        state = next(state for state in model["states"]
                     if state not in {"complete", "cancelled", *model.get("terminalStates", [])})
        path = repository / ".agents/runs" / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        write_json(path, {
            "controller": controller, "state": state, "workflowVersion": binding,
            "lastActivityAt": (datetime.now(timezone.utc) - timedelta(days=40)).isoformat(),
            "projectPolicies": {"example/legacy": self.policy(repository)},
            "approvalHistory": [{"fixture": "preserve"}],
        })
        assert self.git(repository, "check-ignore", str(path))
        return path

    def update(self, source, version, commit):
        script = self.live / UPDATE
        args = ["--codex-home", self.home, "--source", source,
                "--release-tag", f"v{version}", "--release-commit", commit]
        preview = self.json(script, *args)
        assert preview["status"] == "ready"
        assert "blocked" in self.cli(script, *args, "--apply", "--plan-hash", "0" * 64, success=False)
        result = self.json(script, *args, "--apply", "--plan-hash", preview["updatePlanHash"])
        assert result["status"] == "activated"
        return result

    def mark(self, description):
        self.checks.append({"status": "passed", "description": description})
        print("PASS", description, flush=True)

    def report(self, status):
        return write_json(self.scratch / "summary.json", {
            "status": status, "candidateSourceCommit": self.candidate_ref,
            "legacySourceCommit": self.legacy_ref, "routeSourceCommit": ROUTE_REF,
            "fixture": "local composed lifecycle",
            "simulated": ["official GitHub release metadata and provenance", "approval references",
                          "terminal completion of one synthetic Run", "injected promotion failure",
                          "Codex version probe for local generated permission profiles"],
            "checks": self.checks,
            "partialE2E": {
                "E2E-03/04": "native Setup and both actual read-only controller resolvers/preflight; live controller execution unobserved",
                "E2E-23/24/25": "inactive inventory, Keep paused, cancellation, and version-bound Resume refusal; live approval/Resume unobserved",
            },
            "unverified": ["live Codex model approvals, Full/Fast execution and actual restart/hooks",
                           "live GitHub discovery and formal Release publication (E2E-28)",
                           "live multi-level Home permission enforcement"],
        })


def tracker_draft(repository):
    """Review the single obsolete delivery rule in the historical Setup fixture."""
    lines = (repository / TRACKER).read_text().splitlines(keepends=True)
    index, = [i for i, line in enumerate(lines) if line.startswith("- Draft pull requests use fully qualified")]
    old = lines[index].rstrip()
    rule = ("- Keep draft and commit references non-closing. Follow the installed GitHub flow for "
            "verified single-repository closing references, authorized merges and issue repairs.")
    lines[index] = rule + "\n"
    return "".join(lines), {f"{TRACKER}:{index + 1}": {
        "original": old, "target": TRACKER, "excerpt": rule,
        "reason": "Use the installed delivery rules while retaining repository identity and local restrictions.",
    }}


def migration_draft(scratch, repository):
    contract = (repository / CONTRACT).read_text().splitlines()
    structural = {"# Project Contract", "## Verification", "- Status: complete", "## Knowledge",
                  "## Work artifacts", "## Workspace", "## Delivery"}
    kept = [line for line in contract if line.strip() and line not in structural]
    start = "<!-- ai-workflow:agent-skills:start -->"
    managed = start + (repository / "CLAUDE.md").read_text().split(start)[1]
    old_check = "- Project checks: `tests/run.sh`"
    new_check = "Run `tests/run.sh` for focused tests."
    policy = scratch / f"{repository.name}-migration.md"
    policy.write_text(managed + "\n## Project policy\n\n" + "\n".join(kept).replace(old_check, new_check) + "\n")
    dispositions = {
        f"{CONTRACT}:{index + 1}": {"original": line, "target": "AGENTS.md",
                                   "excerpt": new_check if line == old_check else line,
                                   "reason": "Preserve the existing instruction in reviewed policy."}
        for index, line in enumerate(contract) if line in kept
    }
    updated, tracker_review = tracker_draft(repository)
    tracker = scratch / f"{repository.name}-tracker.md"
    tracker.write_text(updated)
    review = write_json(scratch / f"{repository.name}-migration-review.json", {**dispositions, **tracker_review})
    return {"trackerFile": str(tracker), "agentsFile": str(policy), "reviewFile": str(review),
            "dependencyReview": "Complete isolated fixture checkpoint and worker inventory"}


def exercise(f):
    scratch, home, live = f.scratch, f.home, f.live
    historical, historical_commit = f.release("historical", "0.1.0")
    previous, previous_commit = f.release("predecessor", "0.2.0", legacy_validator=True)
    candidate, candidate_commit = f.release("candidate", "0.3.0")
    history = write_json(scratch / "simulated-release-history.json", {
        "repository": "pong1013/ai-workflow", "complete": True,
        "releases": [
            {"tag": f"v{version}", "commit": commit, "draft": False, "prerelease": False}
            for version, commit in [("0.1.0", historical_commit), ("0.2.0", previous_commit),
                                    ("0.3.0", candidate_commit)]
        ] + [{"tag": "v0.4.0-beta.1", "commit": candidate_commit, "draft": False, "prerelease": True}],
    })
    custom = live / "custom-skill"
    custom.mkdir(parents=True)
    (custom / "SKILL.md").write_text("fixture custom\n")
    old_source = scratch / "actual-old"
    f.archive(f.legacy_ref, old_source)
    legacy, native = scratch / "legacy", scratch / "native"
    f.setup(legacy, "legacy", old_source / "skills", legacy=True)
    (legacy / "keep.txt").write_text("unrelated uncommitted change\n")
    f.git(legacy, "add", "keep.txt")

    before = f.snapshot(legacy)
    installer = candidate / "scripts/install_workflow.py"
    args = ["--codex-home", home, "--source", historical]
    preview = f.json(installer, *args)
    assert f.json(installer, *args, "--apply", "--plan-hash", preview["planHash"])["status"] == "activated"
    assert f.snapshot(legacy) == before
    f.mark("managed initial install preserves repository")
    historical_binding = f.binding()
    old_full = f.checkpoint(legacy, "historic", historical_binding)
    old_fast = f.checkpoint(legacy, "historic-second", historical_binding, "fast-workflow")

    # Inject a controlled response at the fetch boundary. The child explicitly
    # substitutes a pure local fetch; no real endpoint is accessed even when
    # the host sandbox denies networking.
    fetch = '''import json, os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from release_discovery import check_release
os.environ.pop("CODEX_SANDBOX_NETWORK_DISABLED", None)
print(json.dumps(check_release(Path(sys.argv[2]), manual=True, network_allowed=True,
    fetch=lambda: {"tag_name": "v0.3.0", "draft": False, "prerelease": False})))'''
    discovery = json.loads(f.command(sys.executable, "-B", "-c", fetch, live / WORKFLOW, home))
    assert discovery["stableVersion"] == "0.3.0" and discovery["queried"]
    f.mark("stable release discovery through controlled synthetic GitHub response")
    before = f.snapshot(legacy)
    f.update(previous, "0.2.0", previous_commit)
    assert f.snapshot(legacy) == before
    assert f.version("resolve", "--controller", "ai-workflow", "--checkpoint", old_full)["workflowVersion"] == historical_binding
    f.mark("exact stable update; stale approval rejected; old Full binding preserved")
    previous_binding = f.binding()
    old_previous = f.checkpoint(legacy, "previous", previous_binding)

    update_args = ["--codex-home", home, "--source", candidate, "--release-tag", "v0.3.0",
                   "--release-commit", candidate_commit]
    update_preview = f.json(live / UPDATE, *update_args)
    fault = '''import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import workflow_version as workflow
source, home = map(Path, sys.argv[2:4])
replace_original, failed = os.replace, []
def replace(source, target):
    source, target = Path(source), Path(target)
    if not failed and target.parent == home / "skills" and "activation-" in str(source.parent):
        failed.append(str(target))
        raise OSError("injected fixture promotion failure")
    return replace_original(source, target)
os.replace = replace
try:
    workflow.apply_install(source, home, sys.argv[4])
    raise SystemExit("expected injected failure")
except workflow.InstallationError as error:
    print(error)
    assert failed and "prior Workflow restored" in str(error), str(error)'''
    before = f.snapshot(legacy)
    old_status = f.json(live / UPDATE, "--codex-home", home, "--status")
    f.command(sys.executable, "-B", "-c", fault, live / WORKFLOW, candidate, home,
              update_preview["installation"]["planHash"])
    assert f.snapshot(legacy) == before
    assert f.json(live / UPDATE, "--codex-home", home, "--status") == old_status
    f.mark("injected promotion failure restores prior complete activation and repository")
    result = f.update(candidate, "0.3.0", candidate_commit)
    assert f.snapshot(legacy) == before and result["activation"]["version"] == "0.3.0"
    assert f.version("resolve", "--controller", "fast-workflow", "--checkpoint", old_fast)["workflowVersion"] == historical_binding
    candidate_binding = f.binding()
    assert len({binding["packageId"] for binding in (historical_binding, previous_binding, candidate_binding)}) == 3
    f.mark("candidate activation preserves pinned old Runs and binds new Runs")

    f.setup(native, "native", live)
    assert not (native / CONTRACT).exists() and not f.policy(native)["legacyContract"]
    assert "verified" in f.command("make", "verify", cwd=native)
    f.mark("native AGENTS-only Setup and actual complete verification")
    # Isolate the Contract preflight from the earlier tracker validation.
    contract_only = scratch / "contract-only"
    f.setup(contract_only, contract_only.name, old_source / "skills", legacy=True)
    (contract_only / TRACKER).write_text(tracker_draft(contract_only)[0])
    for repository in (native, contract_only):
        for controller, resolver in [("ai-workflow", "ai-workflow/scripts/resolve_feature.py"),
                                     ("fast-workflow", "fast-workflow/scripts/resolve_fast.py")]:
            if repository == contract_only:
                assert "obsolete generated conventions" in f.cli(live / resolver, legacy, success=False)
            selection = write_json(scratch / "selection.json", f.json(live / resolver, repository))
            result = f.cli(live / WORKFLOW / "run_version.py", "preflight", "--controller", controller,
                           "--selection", selection, success=repository == native)
            assert json.loads(result)["ready"] == (repository == native)
    assert f.snapshot(legacy) == before
    f.mark("actual Full/Fast project resolvers and preflight accept native and block legacy")

    contract = legacy / CONTRACT
    original = {name: (legacy / name).read_bytes() if (legacy / name).exists() else None
                for name in ["AGENTS.md", CONTRACT, "CLAUDE.md", "docs/agents/issue-tracker.md", "docs/agents/domain.md"]}
    entry = migration_draft(scratch, legacy)
    migration = live / WORKFLOW / "project_migration.py"
    migration_args = [legacy, "--agents-file", entry["agentsFile"], "--review-file", entry["reviewFile"],
                      "--tracker-file", entry["trackerFile"], "--dependency-review", entry["dependencyReview"]]
    before = f.snapshot(legacy)
    assert "dependency" in f.cli(migration, *migration_args, success=False)
    assert f.snapshot(legacy) == before
    f.mark("forward migration deferred while previous Runs remain active")

    retention = live / WORKFLOW / "version_retention.py"
    dependencies = write_json(scratch / "dependencies.json", {
        "roots": [str(legacy), str(native)], "scope": "Both disposable repositories; no external workers or tasks",
        "otherDependencies": [], "unknowns": [], "complete": True, "quiescent": True,
    })
    retention_args = ["--codex-home", home, "--previous-source", previous,
                      "--release-history", history, "--dependency-review", dependencies]
    plan = f.json(retention, *retention_args)
    assert plan["status"] == "no-op" and not plan["prunePackageIds"]
    assert len(plan["packages"][historical_binding["packageId"]]["references"]) == 2
    f.mark("retention protects historical package shared by two nonterminal Runs")

    lifecycle = live / WORKFLOW / "run_lifecycle.py"
    args = ["--codex-home", home]
    inventory = f.json(lifecycle, *args, "inventory", "--root", legacy, "--root", native)
    assert len(inventory["reminders"]) == 3
    decision_args = [*args, "decision", "--checkpoint", old_full, "--choice", "keep-paused"]
    plan = f.json(lifecycle, *decision_args)
    f.json(lifecycle, *decision_args, "--apply", "--plan-hash", plan["planHash"],
           "--approval-reference", "fixture-approved-keep")
    assert len(f.json(lifecycle, *args, "inventory", "--root", legacy)["reminders"]) == 2
    for checkpoint in (old_fast, old_previous):
        decision_args = [*args, "decision", "--checkpoint", checkpoint, "--choice", "cancel"]
        plan = f.json(lifecycle, *decision_args)
        before = checkpoint.read_bytes()
        assert "blocked" in f.cli(lifecycle, *decision_args, "--apply", "--plan-hash", "0" * 64,
                                  "--approval-reference", "fixture", success=False)
        assert checkpoint.read_bytes() == before
        f.json(lifecycle, *decision_args, "--apply", "--plan-hash", plan["planHash"],
               "--approval-reference", "fixture-approved-cancel")
        cancelled = json.loads(checkpoint.read_text())
        assert cancelled["state"] == "cancelled"
        assert "cancelled" in f.cli(live / WORKFLOW / "run_version.py", "resolve", "--codex-home", home,
                                    "--controller", cancelled["controller"], "--checkpoint", checkpoint, success=False)
    # This is an explicit fixture-only completion of the remaining live
    # dependency, representing a completed Run without a real Codex worker.
    completed = json.loads(old_full.read_text())
    completed["state"] = "complete"
    completed.pop("inactiveRunReview")
    write_json(old_full, completed)
    f.mark("inactive inventory, Keep paused, approved cancellation and cancelled Resume refusal")

    plan = f.json(retention, *retention_args)
    assert plan["status"] == "ready" and plan["prunePackageIds"] == [historical_binding["packageId"]]
    before = f.snapshot(legacy), f.snapshot(native)
    f.json(retention, *retention_args, "--apply", "--plan-hash", plan["planHash"],
           "--approval-reference", "fixture-approved-prune")
    assert not (home / "workflow-versions/versions" / historical_binding["packageId"]).exists()
    assert (f.snapshot(legacy), f.snapshot(native)) == before
    f.mark("cleanup prunes exactly unused historical package and preserves both repositories and checkpoints")

    preview = f.cli(migration, *migration_args)
    token = re.search(r"Migration plan token: (\S+)", preview)[1]
    output = f.cli(migration, *migration_args, "--apply", "--confirmed", "--plan-token", token)
    backup = Path(re.search(r"Completed migration backup retained: (.+)", output)[1].strip())
    assert not contract.exists() and backup.is_dir() and not f.policy(legacy)["legacyContract"]
    assert (legacy / TRACKER).read_bytes() == Path(entry["trackerFile"]).read_bytes()
    assert "verified" in f.command("make", "verify", cwd=legacy)
    f.mark("forward migration preserves policy in AGENTS, retains backup and verifies")

    retained = home / "workflow-versions/versions" / candidate_binding["packageId"] / "skills"
    rollback = retained / UPDATE
    rollback_args = ["--codex-home", home, "--source", previous, "--release-tag", "v0.2.0",
                     "--release-commit", previous_commit, "--rollback", "--release-history", history]
    assert f.json(rollback, *rollback_args)["status"] == "review-required"
    impact = write_json(scratch / "rollback-impact.json", {
        "currentPackageId": candidate_binding["packageId"], "targetPackageId": previous_binding["packageId"],
        "repositoryScope": "Both explicit disposable repositories",
        "repositories": [
            {"repository": "example/legacy", "status": "repair-required", "details": "retired required Contract",
             "repair": "reverse retained migration"},
            {"repository": "example/native", "status": "repair-required", "details": "new Setup lacks old Contract",
             "repair": "manual Setup"},
        ], "runs": [], "unknowns": [],
    })
    rollback_args += ["--impact", impact]
    plan = f.json(rollback, *rollback_args)
    assert plan["status"] == "ready"
    before = f.snapshot(legacy), f.snapshot(native)
    result = f.json(rollback, *rollback_args, "--apply", "--plan-hash", plan["rollbackPlanHash"])
    assert result["status"] == "activated" and (f.snapshot(legacy), f.snapshot(native)) == before
    assert f.json(rollback, "--codex-home", home, "--status")["packageId"] == previous_binding["packageId"]
    report = write_json(scratch / "rollback-report.json", result)
    f.mark("rollback selects exact previous release without repository or Run changes")

    selection = write_json(scratch / "reverse-selection.json", {
        ".": {"backup": str(backup), "dependencyReview": "fixture reviewed all terminal Runs"},
    })
    reverse = retained / WORKFLOW / "reverse_migration.py"
    reverse_args = [legacy, "--codex-home", home, "--rollback-report", report, "--selection", selection]
    row = f.json(reverse, *reverse_args)["repositories"][0]
    assert row["status"] == "needs-migration"
    before = f.snapshot(native)
    result = f.json(reverse, *reverse_args, "--apply", "--confirmed", "--approve", ".", row["approvalToken"])
    assert result["repositories"][0]["status"] == "applied"
    assert all(((legacy / name).read_bytes() if (legacy / name).exists() else None) == data
               for name, data in original.items())
    assert f.snapshot(native) == before
    assert (legacy / "keep.txt").read_text() == "unrelated uncommitted change\n"
    assert "keep.txt" in f.git(legacy, "diff", "--cached", "--name-only")
    assert f.json(reverse, *reverse_args)["repositories"][0]["status"] == "compatible"
    assert (custom / "SKILL.md").read_text() == "fixture custom\n"
    f.mark("reverse migration restores exact original policy, preserves staged work and independent repository")


def exercise_home(f):
    """Coordinate independent migration previews through a nested Home route."""
    scratch, home = f.scratch, f.home
    candidate_skills = scratch / "candidate/skills"
    legacy_skills = scratch / "actual-old/skills"
    # v0.3.0 accepts both native Homes and services with pre-upgrade trackers.
    f.archive(ROUTE_REF, scratch / "route-source")
    route_skills = scratch / "route-source/skills"
    service_a, service_b = scratch / "service-a", scratch / "service-b"
    compatible, project, root = scratch / "compatible", scratch / "project-home", scratch / "root-home"
    denied, unselected = scratch / "absent-denied", scratch / "absent-unselected"
    f.setup(service_a, service_a.name, legacy_skills, legacy=True)
    f.setup(service_b, service_b.name, legacy_skills, legacy=True)
    f.setup(compatible, compatible.name, route_skills)
    f.setup(project, project.name, route_skills, pointers=(
        ("first", service_a), ("second", service_b), ("compatible", compatible),
        ("denied", denied), ("unselected", unselected)))
    f.setup(root, root.name, route_skills, pointers=(("project", project),))
    # Only the deterministic permission profile generation capability is
    # simulated through --version. No Codex command sandbox or user config is used.
    bin_dir = scratch / "profile-capability-bin"
    bin_dir.mkdir()
    version = bin_dir / "codex"
    version.write_text("#!/bin/sh\nif [ \"$1\" = --version ]; then echo codex-cli 0.179.0; else exit 1; fi\n")
    version.chmod(0o755)
    f.env["PATH"] = str(bin_dir) + os.pathsep + f.env.get("PATH", "")
    (home / "config.toml").write_text("".join(
        f"[projects.{json.dumps(str(repository))}]\ntrust_level = \"trusted\"\n"
        for repository in (root, project)))
    # These routes were authorized before the upgrade, while the old
    # tracker was still valid. The candidate must honor those grants.
    permission_script = route_skills / "setup-home-repo-permissions/scripts/setup_permissions.py"

    def permissions(repository, *options):
        preview = f.json(permission_script, repository, *options)
        assert preview["configMode"] == "profile", preview
        if preview["requiresConfirmation"]:
            f.json(permission_script, repository, *options, "--apply", "--plan-token", preview["planToken"])

    permissions(project, "--permission", "first", "Full", "--permission", "second", "Full",
                "--permission", "compatible", "Read", "--permission", "denied", "Deny",
                "--permission", "unselected", "Deny", "--tool", "git", "Allow")
    permissions(root, "--permission", "project", "Read", "--tool", "git", "Allow")
    for selector in ("first", "second", "compatible"):
        permissions(root, "--include-route", f"project/{selector}")
    # The active installation has rolled back. The original reviewed candidate
    # coordinator is retained and uses its own current-format checks.
    coordinator = candidate_skills / WORKFLOW / "home_migration.py"
    # Capture exact repository-index and file identities only for authorized,
    # actual repositories, and keep the denied/unselected fixtures nonexistent.
    untouched = {path: f.snapshot(path) for path in (root, project, compatible, service_a, service_b)}
    declarations = f.json(coordinator, root)
    assert not declarations["repositories"] and len(declarations["declaredChildren"]) == 1
    assert declarations["declaredChildren"][0]["selector"] == "project"

    entries = {"project/first": migration_draft(scratch, service_a),
               "project/second": migration_draft(scratch, service_b),
               "project/compatible": {}, "project/denied": {}}
    selection = write_json(scratch / "home-selection.json", entries)
    def rows(report):
        return {row["selector"]: row for row in report["repositories"]}
    before = rows(f.json(coordinator, root, "--selection", selection))
    assert before["project/first"]["status"] == before["project/second"]["status"] == "needs-migration", before
    assert before["project/compatible"]["status"] == "compatible", before
    assert before["project/denied"]["status"] == "denied", before
    assert "root" not in before["project/denied"], before
    assert "project/unselected" not in before and not denied.exists() and not unselected.exists()
    assert all(f.snapshot(path) == original for path, original in untouched.items())
    token_a = before["project/first"]["approvalToken"]
    assert token_a != before["project/second"]["approvalToken"]
    # Submit only the first approved repository and a stale token for the
    # other. CLI exits nonzero yet the independent valid repair succeeds.
    outcome = rows(json.loads(f.cli(coordinator, root, "--selection", selection, "--apply", "--confirmed",
                                    "--approve", "project/first", token_a,
                                    "--approve", "project/second", "0" * 64, success=False)))
    assert outcome["project/first"]["status"] == "applied", outcome
    assert outcome["project/second"]["status"] == "conflict", outcome
    assert outcome["project/compatible"]["status"] == outcome["project/denied"]["status"] == "unapproved"
    assert not (service_a / CONTRACT).exists() and (service_b / CONTRACT).is_file()
    assert all(f.snapshot(path) == untouched[path] for path in (root, project, compatible, service_b))
    f.mark("nested Home preview honors Full, Read, Deny and unselected scope; stale token isolates one failed Service")
    # Prove separate subset approval and successful rerun after independent failure.
    fresh = rows(f.json(coordinator, root, "--selection", selection))
    assert fresh["project/first"]["status"] == "compatible"
    assert fresh["project/second"]["status"] == "needs-migration"
    applied = rows(f.json(coordinator, root, "--selection", selection, "--apply", "--confirmed",
                          "--approve", "project/second", fresh["project/second"]["approvalToken"]))
    assert applied["project/second"]["status"] == "applied"
    assert applied["project/first"]["status"] == applied["project/compatible"]["status"] == applied["project/denied"]["status"] == "unapproved"
    assert not (service_b / CONTRACT).exists()
    all_before = {path: f.snapshot(path) for path in (root, project, compatible, service_a, service_b)}
    repeat = rows(f.json(coordinator, root, "--selection", selection))
    assert all(repeat[name]["status"] == "compatible" for name in ("project/first", "project/second", "project/compatible"))
    assert repeat["project/denied"]["status"] == "denied"
    assert all(f.snapshot(path) == value for path, value in all_before.items())
    assert all(f.snapshot(path) == untouched[path] for path in (root, project, compatible))
    f.mark("nested Home separate subset repair, repeat compatible no-op and unchanged independent repositories")



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--candidate-ref", default="HEAD", help="committed product candidate")
    parser.add_argument("--legacy-ref", default=LEGACY_REF, help="pre-Spec2 Contract-required product source")
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    def resolve_ref(ref):
        return subprocess.check_output(["git", "-C", str(root), "rev-parse", "--verify", f"{ref}^{{commit}}"],
                                       text=True).strip()
    # Use a unique scratch root and retain its logs/JSON for evidence. The
    # only package deletion occurs under this disposable USER home.
    scratch = Path(tempfile.mkdtemp(prefix="workflow-lifecycle-e2e-")).resolve()
    fixture = Fixture(root, resolve_ref(args.candidate_ref), resolve_ref(args.legacy_ref), scratch)
    print("Disposable local lifecycle fixture:", scratch, flush=True)
    try:
        exercise(fixture)
        exercise_home(fixture)
    except BaseException:
        print("Failure evidence:", fixture.report("failed"), flush=True)
        raise
    print("Whole lifecycle passed:", fixture.report("passed"), flush=True)


if __name__ == "__main__":
    main()
