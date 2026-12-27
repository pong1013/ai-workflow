"""Select the next product release operation from verified observations. Read-only."""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True

from draft_delivery import DeliveryError, sha
from feature_delivery import PRODUCT, evaluate as evaluate_gate, hash_field


def require(condition, message):
    if not condition:
        raise DeliveryError(message)


def positive(value):
    return type(value) is int and value > 0


def evaluate(data):
    gate = evaluate_gate(data["gate"])
    grant = gate["releaseGrant"]
    require(grant, "missing approved product release")
    feature = data["feature"]
    require(feature["repository"] == PRODUCT and feature["base"] == "main"
            and feature["state"] == "MERGED" and positive(feature["number"])
            and feature["number"] == grant["featureNumber"] and feature["tip"] == grant["featureTip"]
            and feature["tree"] == grant["featureTree"], "unverified feature merge")
    base = sha(feature, "mergeCommit")
    if gate["mode"] == "auto":
        require(gate["complete"] and gate["repositories"][PRODUCT].get("mergeCommit") == base,
                "release requires the verified automatic merge result")
    pr, evidence, run, release = (data[k] for k in ("releasePR", "evidence", "publication", "release"))
    result = dict(repository=PRODUCT, batchHash=grant["batchHash"],
                  version=grant["version"], tag="v" + grant["version"])
    if pr is None or pr["state"] == "OPEN":
        require(evidence is None and run is None and release is None, "unexpected prior release effects")
    if pr is None:
        return dict(result, action="wait-for-release-pr")
    require(pr["repository"] == pr["headRepository"] == PRODUCT and pr["base"] == "main"
            and pr["baseCommit"] == base and pr["tree"] == grant["preparedTree"]
            and pr["branch"] == "changeset-release/main" and pr["title"] == "Release AI Workflow"
            and pr["author"] == "github-actions[bot]" and pr["generatedFilesVerified"] is True
            and positive(pr["number"]) and pr["number"] != feature["number"],
            "unexpected generated Release PR or prepared tree")
    result.update(number=pr["number"], tip=sha(pr, "tip"))
    if pr["state"] == "OPEN":
        require(pr.get("mergeCommit") is None and pr.get("mergedTree") is None
                and pr.get("maintainerMerge") is None, "contradictory merge receipt")
        if pr["draft"] is True:
            return dict(result, action="mark-release-ready")
        if pr["checks"] == "pending" or pr["reviews"] == "pending":
            return dict(result, action="wait-for-release-checks")
    require(pr["draft"] is False and pr["checks"] == "passed"
            and pr["reviews"] in ("approved", "not-required"), "release checks incomplete")
    if pr["state"] == "OPEN":
        return dict(result, action="merge-release-pr")
    require(pr["state"] == "MERGED" and pr["maintainerMerge"] is True
            and pr["mergedTree"] == grant["preparedTree"], "unverified release merge")
    commit = sha(pr, "mergeCommit")
    result["commit"] = commit
    if evidence is None or evidence["commentId"] is None:
        require(run is None and release is None, "publication without evidence")
    if evidence is None:
        return dict(result, action="verify-release")
    require(evidence["commit"] == commit and evidence["freshVerification"] is True
            and evidence["reviewed"] is True, "missing fresh reviewed release checks")
    result["evidenceHash"] = hash_field(evidence, "evidenceHash")
    if evidence["commentId"] is None:
        return dict(result, action="post-release-evidence")
    require(positive(evidence["commentId"]), "invalid release evidence comment")
    if run is None:
        require(release is None, "unverified publication")
        return dict(result, action="wait-for-publication")
    require(run["repository"] == PRODUCT and run["workflow"] == ".github/workflows/release.yml"
            and positive(run["commentId"]) and positive(run["number"])
            and run["commit"] == commit and run["number"] == pr["number"]
            and run["commentId"] == evidence["commentId"] and run["evidenceHash"] == result["evidenceHash"]
            and run["status"] in ("pending", "success"), "failed or unrelated release workflow")
    if run["status"] == "pending":
        return dict(result, action="wait-for-publication")
    if release is None:
        return dict(result, action="read-release")
    require(release["repository"] == PRODUCT and release["tag"] == result["tag"]
            and release["stable"] is True and positive(release["releaseId"])
            and release["commit"] == commit and release["changelog"] == grant["changelog"],
            "stable release differs from the approved candidate")
    return dict(result, action="release-verified", releaseId=release["releaseId"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observation", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(evaluate(json.loads(args.observation.read_text())), sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise SystemExit(f"Product release validation failed: {error}")
