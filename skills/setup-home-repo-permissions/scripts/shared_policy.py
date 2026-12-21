"""Common Home sensitive-path, network and tool permission decisions."""

from __future__ import annotations

import fnmatch
import ipaddress
from pathlib import PurePosixPath
import re

from configure_repository import SetupError, SECRET_PATTERNS


SENSITIVE_NAMES = (
    ".env", ".env.*", ".aws", ".azure", ".ssh", ".gcloud", ".secrets", "secrets",
    "credentials", "credentials.*", "*.pem", "*.key", "id_rsa*", "id_ed25519*",
    ".netrc", ".npmrc", ".pypirc", "service-account*.json",
)
SENSITIVE_PATHS = (".config/gcloud", ".codex/auth.json")
PROTECTED_PATTERNS = tuple(
    pattern for name in (*SENSITIVE_NAMES, *SENSITIVE_PATHS)
    for pattern in (name, "**/" + name)
)
GLOB_SCAN_MAX_DEPTH = 8
TOOL_DECISIONS = {"Allow", "Deny"}


def clean_string(value: object) -> bool:
    return (isinstance(value, str) and bool(value) and value.isprintable()
            and not any(pattern.search(value) for pattern in SECRET_PATTERNS))


def domain_pattern(value: str) -> str:
    if not clean_string(value):
        raise SetupError("invalid network domain")
    value = value.casefold().rstrip(".")
    prefix = "**." if value.startswith("**.") else "*." if value.startswith("*.") else ""
    host = value[len(prefix):]
    if not prefix:
        try:
            return str(ipaddress.ip_address(host))
        except ValueError:
            pass
    labels = host.split(".")
    if (len(host) > 253 or not host
            or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                       for label in labels)
            or (prefix and len(labels) < 2)):
        raise SetupError("network allowlist requires explicit hosts or scoped domain patterns")
    return prefix + host


def domain_allowed(domains: list[str], requested: str) -> bool:
    host = domain_pattern(requested)
    if host.startswith("*"):
        raise SetupError("check a concrete network host, not a wildcard")
    for domain in domains:
        if domain.startswith("**."):
            suffix = domain[3:]
            if host == suffix or host.endswith("." + suffix):
                return True
        elif domain.startswith("*."):
            if host.endswith("." + domain[2:]):
                return True
        elif host == domain:
            return True
    return False


def tool_name(name: str) -> str:
    if not clean_string(name) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.:-]{0,127}", name):
        raise SetupError("invalid tool identity")
    return name


def relative_path(path: str) -> str:
    if (not clean_string(path) or path.startswith(("/", "~"))
            or any(character in path for character in "\\*?[]")
            or any(part in {"", ".", ".."} for part in path.split("/"))):
        raise SetupError("sensitive path must be a concrete repository-relative path")
    return str(PurePosixPath(path))


def is_sensitive(path: str) -> bool:
    parts = PurePosixPath(path).parts
    if any(fnmatch.fnmatchcase(part, pattern) for part in parts for pattern in SENSITIVE_NAMES):
        return True
    return any(tuple(pattern.split("/")) == parts[index:index + len(pattern.split("/"))]
               for index in range(len(parts)) for pattern in SENSITIVE_PATHS)


def empty_shared() -> dict:
    return {"networkDomains": [], "tools": {}, "sensitiveExceptions": []}


def read_shared(values: dict) -> dict:
    domains = values.get("network_domains", [])
    if not isinstance(domains, list) or not all(isinstance(item, str) for item in domains):
        raise SetupError("invalid saved network domains")
    normalized = [domain_pattern(item) for item in domains]
    if len(set(normalized)) != len(normalized):
        raise SetupError("duplicate saved network domains")
    tools = {}
    records = values.get("tools", [])
    if not isinstance(records, list):
        raise SetupError("invalid saved tool decisions")
    for record in records:
        if (not isinstance(record, dict) or set(record) != {"name", "decision"}
                or not isinstance(record["decision"], str) or record["decision"] not in TOOL_DECISIONS):
            raise SetupError("invalid saved tool decision")
        name = tool_name(record["name"])
        if name in tools:
            raise SetupError("duplicate saved tool decision")
        tools[name] = record["decision"]
    exceptions = values.get("sensitive_exceptions", [])
    keys = set()
    if not isinstance(exceptions, list):
        raise SetupError("invalid saved sensitive exceptions")
    for record in exceptions:
        if (not isinstance(record, dict)
                or set(record) != {"alias", "repository", "pointer_sha256", "path"}
                or not all(clean_string(value) for value in record.values())
                or not re.fullmatch(r"[0-9a-f]{64}", record["pointer_sha256"])
                or not is_sensitive(relative_path(record["path"]))):
            raise SetupError("invalid saved sensitive exception")
        key = (record["alias"], record["path"])
        if key in keys:
            raise SetupError("duplicate saved sensitive exception")
        keys.add(key)
    return {"networkDomains": sorted(normalized), "tools": tools,
            "sensitiveExceptions": exceptions}


def compose_shared(existing: dict, domains: list[str] | None, clear_network: bool,
                   requested_tools: list[list[str]]) -> dict:
    if domains is not None and clear_network:
        raise SetupError("cannot specify an allowlist and clear it")
    wanted_domains = ([] if clear_network else existing["networkDomains"]
                      if domains is None else [domain_pattern(value) for value in domains])
    if len(set(wanted_domains)) != len(wanted_domains):
        raise SetupError("duplicate network domain")
    tools = dict(existing["tools"])
    seen = set()
    for name, decision in requested_tools:
        name = tool_name(name)
        if name in seen or decision not in TOOL_DECISIONS:
            raise SetupError("tool decisions must name a unique tool and Allow or Deny")
        tools[name] = decision
        seen.add(name)
    return {"networkDomains": sorted(wanted_domains), "tools": dict(sorted(tools.items())),
            "sensitiveExceptions": []}


def exception_record(repository_record: dict, path: str) -> dict:
    path = relative_path(path)
    if not is_sensitive(path):
        raise SetupError("exception must name a path covered by the shared sensitive policy")
    if repository_record["level"] == "Deny":
        raise SetupError("cannot create a sensitive exception for a denied repository")
    return {key: repository_record[key] for key in ("alias", "repository", "pointer_sha256")} | {"path": path}


def shared_result(allowed: bool, **fields) -> dict:
    return {**fields, "decisionAllows": allowed,
            "effectiveStatus": "unverified" if allowed else "denied-by-decision"}
