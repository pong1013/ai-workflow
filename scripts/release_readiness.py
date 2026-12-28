"""Release impact and external evidence rules. No GitHub writes."""
from __future__ import annotations

import json
from urllib.parse import urlsplit

from changeset_release import DraftError, SHA, git

LIVE = {"setup", "full", "fast", "home", "lifecycle", "release"}
ALWAYS = {"official-plugin"}
# Shared controllers, installation contracts and unknown inputs affect the suite.
DOMAINS = {
    "skills/fast-workflow/": {"fast", "home"},
    "skills/implement/": {"fast"},
    "skills/implement-spec/": {"full"},
    "skills/setup-home-repo-permissions/": {"home", "full", "fast"},
    "skills/setup-matt-pocock-skills/": {"setup", "full", "fast", "home", "lifecycle"},
    "skills/update-ai-workflow/": {"lifecycle", "home"},
    "skills/ai-workflow/scripts/release_discovery.py": {"lifecycle", "release"},
    ".github/workflows/": {"release"},
    "scripts/publish_release.py": {"release"},
    "scripts/watch_macos.py": {"release"},
    "scripts/reuse_pr_verify.py": {"release"},
    "scripts/release_readiness.py": {"release"},
    "scripts/changeset_release.py": {"release"},
    "scripts/prepare_release_pr.py": {"release"},
    ".changeset/": {"release"},
}


def impact(root, base, candidate):
    if not base:
        return LIVE.copy()
    if not all(SHA.fullmatch(ref) for ref in (base, candidate)):
        raise DraftError("expected exact release revisions")
    git(root, "merge-base", "--is-ancestor", base, candidate)
    paths = git(root, "diff", "--name-only", "--no-renames", "-z", base, candidate)
    affected = set()
    for path in paths.decode().split("\0"):
        if not path or path in {"README.md", "CHANGELOG.md", "LICENSE", "THIRD_PARTY_NOTICES.md"}:
            continue
        if path.startswith("docs/") and path.endswith(".md") and not path.startswith("docs/agents/"):
            continue
        if path in {"package.json", "package-lock.json", ".codex-plugin/plugin.json"}:
            # Only the generated version fields are immaterial to behavioral coverage.
            def metadata(ref):
                data = json.loads(git(root, "show", f"{ref}:{path}"))
                data.pop("version", None)
                if path == "package-lock.json":
                    data["packages"][""].pop("version", None)
                return data
            if metadata(base) == metadata(candidate):
                continue
        for prefix, areas in DOMAINS.items():
            if path == prefix or (prefix.endswith("/") and path.startswith(prefix)):
                affected.update(areas)
                break
        else:
            return LIVE.copy()
    return affected


def require_url(value):
    if isinstance(value, str) and not any(c.isspace() for c in value):
        url = urlsplit(value)
        if url.scheme == "https" and url.hostname and url.username is None and url.port in (None, 443) and url.path.strip("/"):
            return
    raise DraftError("expected a reviewed HTTPS evidence URL")


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise DraftError("duplicate release evidence field")
    return result


def validate(body, candidate, baseline, affected):
    data = json.loads(body, object_pairs_hook=unique)
    if not isinstance(data, dict) or set(data) != {"commit", "baseline", "gates"}:
        raise DraftError("invalid release evidence envelope")
    if data["commit"] != candidate or data["baseline"] != baseline:
        raise DraftError("release candidate or previous stable version changed")
    records = data["gates"]
    if not isinstance(records, dict) or set(records) - {"macos"} != ALWAYS | affected:
        raise DraftError("incomplete or unexpected release gates")
    for name, record in records.items():
        if not isinstance(record, dict):
            raise DraftError(f"invalid gate: {name}")
        require_url(record.get("evidence"))
        if record.get("status") == "passed" and name != "macos" and set(record) == {"status", "evidence"}:
            continue
        fields = {"status", "evidence", "reason", "mitigation", "acceptRisk"}
        if name == "macos":
            fields |= {"job", "localVerify"}
            if (type(record.get("job")) is not int or record["job"] <= 0
                    or record.get("localVerify") != "passed"):
                raise DraftError("missing local macOS verification or hosted job")
        if (set(record) != fields or record["acceptRisk"] is not True
                or record["status"] != ("limited" if name in LIVE else "unavailable")
                or not all(isinstance(record[k], str) and record[k].strip() for k in ("reason", "mitigation"))):
            raise DraftError(f"missing approval or failed gate: {name}")
    return records


def report(candidate, base, affected):
    return "\n".join([
        "## Release readiness",
        f"Candidate `{candidate}`",
        f"Previous stable commit `{base or 'none'}`",
        "Required automated checks: release provenance, metadata, main Verify on the exact release SHA, "
        "official Skill and repository Plugin validation, packaging, installation, update and rollback.",
        "Required external records: " + ", ".join(sorted(ALWAYS | affected)),
        "Unchanged since stable: " + (", ".join(sorted(LIVE - affected)) or "none"),
        "Main Verify requires Ubuntu and records a macOS pass or an automatic three-minute queue skip.",
        "This preview is not approval. Recompute on the human merge commit.",
    ])
