"""Continue a verified product publication with its approved USER installation."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True

from draft_delivery import digest
from product_release import evaluate as publication, require
from run_version import binding_for, retained_package
from workflow_version import InstallationError, apply_install, git, installation_status, source_package

# Always use the retained updater, never executable code from the new checkout.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "update-ai-workflow/scripts"))
from update_workflow import preview_update


def activate(observation, source, home, plan_hash):
    release = publication(observation)
    require(release["action"] == "release-verified", "publication not verified")
    scopes = observation["gate"]["repositories"]
    product = next(scope for scope in scopes if scope["repository"] == release["repository"])
    approved = product["delivery"]["plan"]["productRelease"]
    local = approved["localActivation"]
    require(str(home.resolve(strict=True)) == local["codexHome"], "USER home changed")
    previous = local["previous"]
    retained_package(home, previous, "ai-workflow")
    source = source.resolve(strict=True)
    require(git(source, "remote", "get-url", "origin").decode().strip() in (
        "https://github.com/pong1013/ai-workflow.git", "git@github.com:pong1013/ai-workflow.git"),
        "unexpected source repository")
    require(not git(source, "status", "--porcelain", "--untracked-files=all")
            and git(source, "rev-parse", "HEAD^{tree}").decode().strip() == approved["preparedTree"]
            and git(source, "rev-parse", "--verify", f"refs/tags/{release['tag']}^{{commit}}"
                    ).decode().strip() == release["commit"], "unverified source checkout")
    package, _ = source_package(source)
    target = binding_for(package)
    require(target["version"] == release["version"] and target["sourceCommit"] == release["commit"],
            "package differs from the published release")
    result = dict(batchHash=release["batchHash"], releaseId=release["releaseId"],
                  previous=previous, active=target)
    current = installation_status(home)
    require(current["status"] == "active", "missing, busy or customized USER installation")
    if binding_for(current) != target:
        require(binding_for(current) == previous, "prior installation changed")
        preview = preview_update(source, home, release["tag"], release["commit"])
        plan = preview["installation"]
        require(preview["status"] == "ready" and binding_for(plan["previous"]) == previous
                and binding_for(plan["incoming"]) == target, "update preview changed or blocked")
        expected = digest({"release": release, "updatePlanHash": preview["updatePlanHash"]})
        if plan_hash is None:
            return dict(action="activate", planHash=expected, incoming=target, previous=previous)
        require(plan_hash == expected, "activation plan changed")
        apply_install(source, home, plan["planHash"])
        current = installation_status(home)
        require(current["status"] == "active" and binding_for(current) == target,
                "activation read-back failed")
    retained_package(home, previous, "ai-workflow")
    retained_package(home, target, "ai-workflow")
    return dict(result, action="activation-verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observation", type=Path)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--codex-home", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--plan-hash")
    args = parser.parse_args()
    if args.apply != bool(args.plan_hash):
        parser.error("apply requires the matching activation plan hash")
    try:
        print(json.dumps(activate(json.loads(args.observation.read_bytes()), args.source,
                                  args.codex_home, args.plan_hash), sort_keys=True))
    except (InstallationError, OSError, ValueError, AttributeError, KeyError, TypeError) as error:
        raise SystemExit(f"Product activation blocked: {error}") from None
