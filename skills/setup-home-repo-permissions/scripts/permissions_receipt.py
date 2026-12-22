"""Bind Home permission setup's durable mutations to an independently verifiable receipt."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
from pathlib import Path

from configure_repository import SetupError, canonical_json, changed_hunks, sha256_text

RECEIPT_PATH = Path(".agents/setup/home-permissions-receipt.json")
RECEIPT_KIND = "home-repo-permissions"
DURABLE_PATHS = {Path(".agents/permissions.toml"), Path(".gitignore")}
OUTPUT_PATHS = DURABLE_PATHS | {Path(".codex/config.toml"), Path(".codex/hooks.json"),
                                Path(".agents/setup/home-permissions-runtime.json")}


def receipt_hash(content: bytes) -> str:
    return "sha256:" + hashlib.sha256(content).hexdigest()


def plan_token(binding: dict) -> str:
    return sha256_text(canonical_json(binding))


def receipt_bytes(repository: dict, binding: dict, before: dict, outputs: dict) -> bytes | None:
    mutations = []
    for path in sorted(DURABLE_PATHS):
        old, new = before[path], outputs[path]
        if old == new:
            continue
        try:
            old_text = (old or b"").decode("utf-8")
            new_text = new.decode("utf-8")
        except UnicodeError:
            raise SetupError("durable permission configuration requires UTF-8 provenance") from None
        mutations.append({
            "path": path.as_posix(),
            "scope": "ignore-rule" if path == Path(".gitignore") else "complete-file",
            "existed": old is not None,
            "beforeHash": receipt_hash(old or b""),
            "afterHash": receipt_hash(new),
            "hunks": changed_hunks(old_text, new_text),
            "provenance": "setup/configuration",
        })
    if not mutations:
        return None
    token = plan_token(binding)
    receipt = {"schemaVersion": 1, "kind": RECEIPT_KIND, "repository": repository,
               "approvedPlan": {"token": token, "binding": binding}, "planToken": token,
               "mutations": mutations, "approvalAuthority": False}
    receipt["checksum"] = sha256_text(canonical_json(receipt))
    return (json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode("utf-8")


def validate_receipt(root: Path, receipt_path: Path, expected_token: str | None = None) -> int:
    # Import lazily: setup_permissions uses the receipt builder during setup.
    from setup_permissions import (read_target, git, plan, home_identity, input_snapshot,
                                   snapshot_paths, no_setup_options, MATT_RECEIPT_PATH, HOME_TRACKER_PATH)
    from validate_setup_receipt import validate_hunks, ReceiptError

    if receipt_path != root / RECEIPT_PATH:
        raise SetupError("unsupported Home permission receipt location")
    raw = read_target(root, RECEIPT_PATH)
    if raw is None:
        raise SetupError("Home permission receipt does not exist")
    tracked = git(root, "ls-files", "--", RECEIPT_PATH.as_posix())
    if tracked.returncode or tracked.stdout or git(root, "check-ignore", "--quiet", RECEIPT_PATH.as_posix()).returncode != 0:
        raise SetupError("Home permission receipt must remain untracked and ignored")
    try:
        receipt = json.loads(raw)
    except (UnicodeError, json.JSONDecodeError):
        raise SetupError("invalid Home permission receipt JSON") from None
    fields = {"schemaVersion", "kind", "repository", "approvedPlan", "planToken",
              "mutations", "approvalAuthority", "checksum"}
    if (not isinstance(receipt, dict) or set(receipt) != fields
            or type(receipt["schemaVersion"]) is not int or receipt["schemaVersion"] != 1
            or receipt["kind"] != RECEIPT_KIND or receipt["approvalAuthority"] is not False):
        raise SetupError("invalid Home permission receipt schema")
    checksum = receipt.pop("checksum")
    if not isinstance(checksum, str) or not hmac.compare_digest(checksum, sha256_text(canonical_json(receipt))):
        raise SetupError("Home permission receipt checksum mismatch")
    identity = home_identity(root)
    if receipt["repository"] != identity:
        raise SetupError("Home permission receipt identity drift")
    approved = receipt["approvedPlan"]
    if not isinstance(approved, dict) or set(approved) != {"token", "binding"}:
        raise SetupError("invalid approved Home permission plan")
    token, binding = approved["token"], approved["binding"]
    if (not isinstance(token, str) or not isinstance(binding, dict)
            or set(binding) != {"repository", "previewHash", "inputs", "outputs"}
            or receipt["planToken"] != token or token != plan_token(binding)
            or binding["repository"] != identity
            or (expected_token is not None and not hmac.compare_digest(token, expected_token))):
        raise SetupError("Home permission receipt approved plan binding mismatch")
    inputs, expected_outputs = binding["inputs"], binding["outputs"]
    expected_inputs = {path.as_posix() for path in snapshot_paths()}
    legacy_inputs = expected_inputs - {HOME_TRACKER_PATH.as_posix()}
    if (not isinstance(inputs, dict) or (set(inputs) != expected_inputs
            and not (identity["remoteName"] == "origin" and set(inputs) == legacy_inputs))):
        raise SetupError("invalid Home permission receipt input paths")
    if not isinstance(expected_outputs, dict) or set(expected_outputs) != {path.as_posix() for path in OUTPUT_PATHS}:
        raise SetupError("invalid Home permission receipt managed output paths")
    if not is_hash(binding["previewHash"]):
        raise SetupError("invalid Home permission preview digest")
    for value in inputs.values():
        if (not isinstance(value, dict) or set(value) != {"hash", "mode"}
                or (value["hash"] is None) != (value["mode"] is None)
                or (value["hash"] is not None and (not is_hash(value["hash"])
                    or type(value["mode"]) is not int or not 0 <= value["mode"] <= 0o777))):
            raise SetupError("invalid Home permission input identity")
    if any(not is_hash(value) for value in expected_outputs.values()):
        raise SetupError("invalid Home permission output identity")

    # A fresh no-change plan re-renders every managed output from the live approved
    # decisions, navigation, target verification and preserved existing local config.
    preview, live, rendered, _ = plan(root, [], no_setup_options())
    if preview["requiresConfirmation"] or any(live[path] != rendered[path] for path in OUTPUT_PATHS):
        raise SetupError("Home permission render-equivalence failed")
    for path in OUTPUT_PATHS:
        if receipt_hash(live[path]) != expected_outputs[path.as_posix()]:
            raise SetupError(f"Home permission receipt live output drift: {path}")
    current_inputs, _ = input_snapshot(root)
    for path in OUTPUT_PATHS:
        recorded_mode = inputs[path.as_posix()]["mode"]
        expected_mode = recorded_mode if recorded_mode is not None else 0o600
        if current_inputs[path]["mode"] != expected_mode:
            raise SetupError(f"Home permission receipt live output mode drift: {path}")
    for path in snapshot_paths() - OUTPUT_PATHS - {RECEIPT_PATH, MATT_RECEIPT_PATH}:
        if path.as_posix() in inputs and current_inputs[path] != inputs[path.as_posix()]:
            raise SetupError(f"Home permission receipt input drift: {path}")

    mutations = receipt["mutations"]
    if not isinstance(mutations, list) or not mutations:
        raise SetupError("Home permission receipt must contain durable mutations")
    expected = {path.as_posix() for path in DURABLE_PATHS
                if inputs[path.as_posix()]["hash"] != expected_outputs[path.as_posix()]}
    seen = set()
    for item in mutations:
        if not isinstance(item, dict) or set(item) != {
                "path", "scope", "existed", "beforeHash", "afterHash", "hunks", "provenance"}:
            raise SetupError("malformed Home permission receipt mutation")
        path = item["path"]
        if not isinstance(path, str) or path not in expected or path in seen:
            raise SetupError("unexpected or duplicate Home permission mutation path")
        seen.add(path)
        previous = inputs[path]["hash"]
        if (item["provenance"] != "setup/configuration"
                or item["scope"] != ("ignore-rule" if path == ".gitignore" else "complete-file")
                or type(item["existed"]) is not bool or item["existed"] != (previous is not None)
                or item["beforeHash"] != (previous or receipt_hash(b""))
                or item["afterHash"] != expected_outputs[path]):
            raise SetupError("Home permission mutation identity mismatch")
        try:
            validate_hunks(item, path, live[Path(path)].decode("utf-8"))
        except (ReceiptError, UnicodeError) as error:
            raise SetupError(f"Home permission receipt hunk validation failed: {path}") from error
    if seen != expected:
        raise SetupError("Home permission receipt durable mutation set mismatch")
    return len(mutations)


def is_hash(value: object) -> bool:
    return (isinstance(value, str) and value.startswith("sha256:")
            and len(value) == 71 and all(character in "0123456789abcdef" for character in value[7:]))
