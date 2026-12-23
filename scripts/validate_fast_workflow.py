"""Validate the explicit local-only controller in a checkout or staged install."""

import argparse
import json
from pathlib import Path

import yaml


RESOURCES = {
    "preflight": "../ai-workflow/references/preflight.md",
    "checkpoints": "../ai-workflow/references/checkpoints.md",
    "sharedHarness": "../ai-workflow/references/harness.md",
    "projectResolver": "scripts/resolve_fast.py",
}
HOME_PERMISSION_POLICY = {
    "helper": 'scripts/permission_guard.py',
    "sharedGuard": '../ai-workflow/scripts/permission_guard.py',
    "configurationCheck": '../setup-home-repo-permissions/scripts/check_permissions.py',
    "primaryScope": 'one-explicit-verified-target',
    "contextScope": 'explicit-read-only-targets',
    "authorization": 'existing-execution-plan',
    "operations": {
        "read-repository": "read-repository",
        "read-context": "read-repository",
        "check-execution-plan": "commit-ticket",
        "write-repository": "write-repository",
        "test-repository": "test-repository",
        "create-or-switch-branch": "create-or-switch-feature-branch",
        "create-or-switch-worktree": "create-or-switch-feature-worktree",
        "configure-checkpoint-ignore": "configure-checkpoint-ignore",
        "write-run-checkpoint": "write-run-checkpoint",
        "stage-local-commit": "stage-ticket",
        "commit-local": "commit-ticket",
        "write-project-knowledge": "write-project-knowledge",
    },
}
METHODS = {
    "grill": ["grill-with-docs"],
    "implementation": ["implement", "tdd"],
    "review": ["code-review"],
}
EXPECTED = {
    **RESOURCES,
    "runVersionPolicy": {
        "helper": "../ai-workflow/scripts/run_version.py", "checkpointField": "workflowVersion",
        "selection": "complete-retained-package", "newRunPreflight": "preflight",
        "authorization": "evidence-only",
    },
    "projectPolicy": {
        "helper": "../setup-matt-pocock-skills/scripts/discover_project_policy.py",
        "selectionField": "projectPolicies", "source": "agents-with-legacy-contract-compatibility",
        "authorization": "evidence-only",
    },
    "homePermissionPolicy": HOME_PERMISSION_POLICY,
    "stageSkills": METHODS,
    "states": [
        "preflight", "grill", "execution-plan-gate", "workspace", "parallel-work",
        "verification", "review", "local-commit", "complete", "resume-gate", "exception", "cancelled",
    ],
    "terminalStates": ["complete", "cancelled"],
    "verificationPolicy": {
        "workers": "focused-only",
        "completeOwner": "controller",
        "completeStage": "verification",
        "helper": "../ai-workflow/scripts/verification_evidence.py",
    },
    "retryPolicy": {
        "maximumAutomaticRetries": 3,
        "scopes": ["ticket", "feature", "fast"],
        "counter": "derive-from-ordered-history",
        "noProgress": "exception",
        "resume": "verify-live-evidence-and-current-authority",
        "helper": "../ai-workflow/scripts/retry_state.py",
    },
    "constraints": {
        "writableRepositories": 1,
        "beforeApproval": "read-only",
        "approval": "explicit-execution-plan",
        "parallelWorkers": ["implementation", "quality"],
        "commitRequires": ["approved-plan", "verified-diff", "standards-pass", "spec-pass"],
        "commitLimit": 1,
    },
    "effects": {"commit": "controller", "issues": False, "push": False, "pullRequest": False},
}


def validate(skills: Path) -> None:
    controller = skills / "fast-workflow"
    model = json.loads((controller / "references/state-machine.json").read_text())
    # Keep JSON booleans distinct from integer limits.
    if json.dumps(model, sort_keys=True) != json.dumps(EXPECTED, sort_keys=True):
        raise ValueError("unexpected fast-workflow state, authority or resource mapping")
    metadata = yaml.safe_load((controller / "agents/openai.yaml").read_text())
    if metadata["policy"]["allow_implicit_invocation"] is not False:
        raise ValueError("fast-workflow must be explicit-only")
    for resource in RESOURCES.values():
        if not (controller / resource).is_file():
            raise ValueError(f"missing fast-workflow dependency {resource}")
    for resource in (EXPECTED["projectPolicy"]["helper"],
                     "../setup-matt-pocock-skills/scripts/resolve_project.py"):
        if not (controller / resource).is_file():
            raise ValueError(f"missing Fast project policy dependency {resource}")
    for field in ("helper", "sharedGuard", "configurationCheck"):
        resource = HOME_PERMISSION_POLICY[field]
        if not (controller / resource).is_file():
            raise ValueError(f"missing Fast Home permission dependency {resource}")
    if not (controller / EXPECTED["runVersionPolicy"]["helper"]).is_file():
        raise ValueError("missing shared Run version helper")
    if not (controller / EXPECTED["verificationPolicy"]["helper"]).is_file():
        raise ValueError("missing shared verification evidence helper")
    if not (controller / EXPECTED["retryPolicy"]["helper"]).is_file():
        raise ValueError("missing shared retry helper")
    required = {"fast-workflow", "grilling", "domain-modeling", "setup-matt-pocock-skills"}
    for methods in METHODS.values():
        required.update(methods)
    for name in sorted(required):
        source = (skills / name / "SKILL.md").read_text()
        if yaml.safe_load(source.split("---", 2)[1])["name"] != name:
            raise ValueError(f"unexpected Skill at {name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=Path.cwd())
    root = parser.parse_args().root
    try:
        validate(root / "skills" if (root / "skills").is_dir() else root)
    except (OSError, ValueError, KeyError, IndexError, TypeError, yaml.YAMLError) as error:
        raise SystemExit(f"fast-workflow validation failed: {error}")
