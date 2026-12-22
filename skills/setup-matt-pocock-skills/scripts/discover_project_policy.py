#!/usr/bin/env python3
"""Discover concrete project-policy evidence without executing project commands.

Natural-language interpretation belongs to the shared harness. This helper
extracts explicit declarations and cross-checks observable evidence; unclear
prose is never permission to synthesize a weaker verification command.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys

sys.dont_write_bytecode = True

from configure_repository import (
    CONTRACT_PATH, REMOTE_NAME, SECRET_PATTERNS, SetupError, ensure_safe_target,
    git_remote_urls, github_repository, read_contract, sha256_text,
)

COMPLETE = re.compile(
    r"\b(?:complete|full|entire|all)[ -]+(?:(?:project|repository)[ -]+)?(?:verification|validation|checks?|tests?|(?:test )?suite)\b"
    r"|\bbefore (?:hand(?:ing)?[ -]?off|delivery|merging)\b", re.I,
)
FOCUSED = re.compile(r"\b(?:focused|targeted|specific|unit|individual)[ -]+(?:checks?|tests?|verification|validation|suite)\b", re.I)
RESTRICTION = re.compile(r"\b(?:never|must(?: not)?|do not|don't|only|preserve|prohibited|forbid|require[sd]?)\b", re.I)
NEGATED = re.compile(r"\b(?:never|do not|don't|must not|avoid)\s+(?:run|use|execute)\b", re.I)
COMMAND = re.compile(
    r"(?:\b(?:make|npm|pnpm|yarn|bun|pytest|python3?|go|cargo|mvn|gradle|bash|sh|"
    r"dotnet|uv|tox|nox|just|task|bazel|deno|bundle|rake|composer|php|ctest|cmake|"
    r"ninja|meson|ruff|vitest|jest|xcodebuild)\b|\./[\w./-]+)"
)
DOC_NAMES = ("README.md", "CONTRIBUTING.md", "DEVELOPMENT.md", "TESTING.md",
             "docs/development.md", "docs/testing.md", "docs/verification.md", "docs/README.md")


def read_evidence(root: Path, name: str) -> str | None:
    path = root / name
    ensure_safe_target(root, path)
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8")
    if any(pattern.search(text) for pattern in SECRET_PATTERNS):
        raise SetupError(f"{name} contains credential-like content; review locally before discovery")
    return text


def clean_command(value: str) -> str:
    return value.strip().strip("`").strip()


def command_tokens(value: str) -> list[str]:
    try:
        return shlex.split(value)
    except ValueError:
        raise SetupError("verification command has unresolved quoting") from None


def declaration_commands(sentence: str) -> list[str]:
    # Preserve the literal reviewed command instead of reconstructing shell
    # syntax. Explicit unquoted declarations are also common in prose.
    inline = re.findall(r"`([^`\n]+)`", sentence)
    if inline:
        commands = [clean_command(value) for value in inline if COMMAND.search(value)]
        if not commands and len(inline) == 1 and re.search(r"\b(?:run|execute|use)\s+`", sentence, re.I):
            commands = [clean_command(inline[0])]
        return commands
    match = re.search(r"\b(?:run|execute|use)\s+(.+?)(?:\s+(?:for|before|to)\s+|[.;]?$)", sentence, re.I)
    if not match:
        match = re.search(r":\s*(.+?)[.;]?$", sentence)
    if match and COMMAND.search(match.group(1)):
        return [clean_command(match.group(1))]
    if COMMAND.match(sentence):
        return [clean_command(sentence)]
    return []


def declarations(text: str, source: str) -> tuple[list[dict], list[str]]:
    observations = []
    restrictions = []
    heading = ""
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if marker:
            delimiter = marker.group(1)[0]
            if fence is None:
                fence = delimiter
            elif fence == delimiter:
                fence = None
            continue
        if fence and not (COMPLETE.search(heading) or FOCUSED.search(heading)):
            continue
        if match := re.match(r"^#{1,6}\s+(.+)$", line):
            heading = match.group(1)
            continue
        if line.lstrip().startswith(("<!--", "```", "~~~")):
            continue
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])", line.strip()):
            sentence = re.sub(r"^\s*[-*+]\s+", "", sentence).strip()
            if not sentence:
                continue
            if RESTRICTION.search(sentence):
                restrictions.append(sentence)
            if NEGATED.search(sentence):
                for command in declaration_commands(sentence):
                    observations.append({"source": source, "line": number, "command": command, "kind": "prohibited"})
                continue
            if COMPLETE.search(sentence) and not FOCUSED.search(sentence):
                kind = "complete"
            elif FOCUSED.search(sentence) and not COMPLETE.search(sentence):
                kind = "focused"
            elif not COMPLETE.search(sentence) and not FOCUSED.search(sentence):
                if COMPLETE.search(heading):
                    kind = "complete"
                elif FOCUSED.search(heading):
                    kind = "focused"
                else:
                    continue
            else:
                # A sentence that describes both scopes needs human/AI
                # interpretation instead of promoting one of its commands.
                continue
            for command in declaration_commands(sentence):
                observations.append({"source": source, "line": number, "command": command, "kind": kind})
    return observations, restrictions


def ci_evidence(text: str, source: str, complete: str) -> list[dict]:
    observations = []
    # The harness must interpret arbitrary YAML/job graphs. Recognize only
    # single-line run steps here, leaving compound or templated steps as
    # observed rather than guessing their semantics.
    workflow_name = re.search(r"^name:\s*(.+?)\s*$", text, re.M)
    labels = [Path(source).stem]
    if workflow_name:
        labels.append(workflow_name.group(1).strip("'\""))
    labels = [re.sub(r"[-_]+", " ", label).strip() for label in labels]
    # Focused and generic CI may coexist with full verification. Only explicit
    # full-suite naming can establish concrete contradictory CI evidence.
    focused_workflow = any(re.search(r"\b(?:unit|focused|targeted|specific|individual|smoke|lint)\b", label, re.I)
                           for label in labels)
    verify_workflow = not focused_workflow and any(
        re.fullmatch(r"verify|verification", label, re.I) or COMPLETE.search(label)
        for label in labels
    )
    for number, line in enumerate(text.splitlines(), 1):
        match = re.match(r"^\s*(?:-\s*)?run:\s*(.+?)\s*$", line)
        if not match:
            continue
        command = match.group(1).strip()
        if command[:1] == command[-1:] and command[:1] in ("'", '"'):
            command = command[1:-1]
        if command in {"|", ">", "|-", ">-"} or "${{" in command:
            continue
        kind = "ci"
        if command == complete:
            kind = "ci-confirmed"
        elif verify_workflow and re.fullmatch(
            r"(?:make\s+(?:verify|test|check|unit)|(?:npm|pnpm|yarn|bun)\s+(?:test|run\s+(?:verify|test|check))"
            r"|pytest|python3?\s+-m\s+pytest|go\s+test\s+\./\.\.\.|cargo\s+test)", command, re.I,
        ):
            kind = "ci-verification"
        observations.append({"source": source, "line": number, "command": command, "kind": kind})
    return observations


def check_build_command(command: str, documents: dict[str, str], *, required: bool) -> None:
    tokens = command_tokens(command)
    if not tokens:
        raise SetupError("empty complete verification command")
    if any(token in {";", "&&", "||", "|"} for token in tokens):
        # Compound commands require semantic review; each component may
        # deliberately be a complete command only together.
        return
    if tokens[0] == "make" and len(tokens) == 2 and not tokens[1].startswith("-"):
        name = next((name for name in ("GNUmakefile", "makefile", "Makefile") if name in documents), None)
        if name is None and required:
            raise SetupError("AGENTS.md verification requires a Makefile, but none was found")
        if name and not re.search(r"^" + re.escape(tokens[1]) + r"\s*:(?!=)", documents[name], re.M):
            raise SetupError(f"verification command {command!r} conflicts with {name}: target is not declared")
    elif tokens[0] in {"npm", "pnpm", "yarn", "bun"} and (
        tokens[1:2] == ["test"]
        or tokens[1:2] == ["run"] and len(tokens) >= 3 and not tokens[2].startswith("-")
    ):
        name = "test" if tokens[1] == "test" else tokens[2]
        if "package.json" not in documents:
            if required:
                raise SetupError("AGENTS.md verification requires package.json, but none was found")
            return
        try:
            package = json.loads(documents["package.json"])
        except ValueError:
            raise SetupError("package.json is not valid JSON; cannot verify the declared script") from None
        if not isinstance(package, dict) or not isinstance(package.get("scripts"), dict):
            raise SetupError("package.json must declare a scripts object for the verification command")
        if name not in package["scripts"] or not isinstance(package["scripts"][name], str) or not package["scripts"][name].strip():
            raise SetupError(f"verification command {command!r} conflicts with package.json: script is not declared")


def git_evidence(root: Path, tracker: str) -> dict:
    result = subprocess.run(["git", "-C", str(root), "rev-parse", "--show-toplevel"],
                            capture_output=True, text=True)
    if result.returncode or Path(result.stdout.strip()).resolve() != root:
        raise SetupError("project policy discovery requires an exact Git worktree root")
    branch = subprocess.run(["git", "-C", str(root), "branch", "--show-current"],
                            capture_output=True, text=True)
    if branch.returncode:
        raise SetupError("cannot inspect Git workspace branch")
    evidence = {"branch": branch.stdout.strip() or None}
    if "# Issue tracker: GitHub" in tracker:
        repos = re.findall(r"^- \*\*Repository:\*\* `([^`]+)`$", tracker, re.M)
        remotes = re.findall(r"^- \*\*Configured from remote:\*\* `([^`]+)`$", tracker, re.M)
        if len(repos) != 1 or len(remotes) != 1 or not REMOTE_NAME.fullmatch(remotes[0]) or remotes[0].startswith("-"):
            raise SetupError("docs/agents/issue-tracker.md does not identify one valid GitHub remote")
        remote = remotes[0]
        identities = {github_repository(url) for url in git_remote_urls(root, remote)}
        if identities != {repos[0]}:
            raise SetupError(f"docs/agents/issue-tracker.md repository conflicts with the live Git remote {remote}")
        evidence.update({"remote": remote, "repository": repos[0]})
    return evidence


def discover(root: Path, *, projected: dict[Path, str | None] | None = None) -> dict:
    root = root.resolve(strict=True)
    documents = {}
    projected = projected or {}
    names = ("AGENTS.md", str(CONTRACT_PATH), "CLAUDE.md", *DOC_NAMES,
             "GNUmakefile", "makefile", "Makefile", "package.json", "pyproject.toml",
             "Cargo.toml", "go.mod", "pom.xml", "build.gradle", "build.gradle.kts",
             "docs/agents/issue-tracker.md", "docs/agents/domain.md")
    root_names = {path.name for path in root.iterdir()}
    for name in names:
        if "/" not in name and name not in root_names and root / name not in projected:
            continue
        if root / name in projected:
            content = projected[root / name]
            if content is not None:
                content = content.replace("\r\n", "\n").replace("\r", "\n")
            if content is not None and any(pattern.search(content) for pattern in SECRET_PATTERNS):
                raise SetupError(f"{name} contains credential-like content; review locally before discovery")
        else:
            content = read_evidence(root, name)
        if content is not None:
            documents[name] = content

    git = git_evidence(root, documents.get("docs/agents/issue-tracker.md", ""))
    observations, restrictions = declarations(documents.get("AGENTS.md", ""), "AGENTS.md")
    agent_complete = [item for item in observations if item["kind"] == "complete"]
    legacy = str(CONTRACT_PATH) in documents
    if legacy:
        text = read_contract(root / CONTRACT_PATH)
        # read_contract has validated the Verification section. Only declarations
        # within that section are operative, not examples in other sections.
        # Preserve all legacy policy content for downstream semantic review.
        section = ""
        for number, line in enumerate(text.splitlines(), 1):
            if line.startswith("## "):
                section = line.removeprefix("## ")
            if section in {"Workspace", "Delivery"} and line.startswith("- "):
                restrictions.append(line.removeprefix("- ").strip())
            if section == "Verification" and line.startswith("- Complete verification: "):
                command = clean_command(line.removeprefix("- Complete verification: "))
                observations.append({"source": str(CONTRACT_PATH), "line": number,
                                     "command": command, "kind": "complete"})
            if section == "Verification" and line.startswith("- Project checks: "):
                focused = clean_command(line.removeprefix("- Project checks: "))
                if focused.lower() not in {"none", "n/a", "unconfigured"}:
                    observations.append({"source": str(CONTRACT_PATH), "line": number,
                                         "command": focused, "kind": "focused"})
    if not legacy and not agent_complete:
        raise SetupError("AGENTS.md is missing an explicit complete verification command; focused tests cannot substitute")
    declared = [item for item in observations if item["kind"] == "complete"]
    complete = declared[0]["command"]
    for item in declared[1:]:
        if item["command"] != complete:
            raise SetupError(
                f"conflicting complete verification commands: {declared[0]['source']} declares {complete!r}; "
                f"{item['source']} declares {item['command']!r}"
            )
    for name in ("CLAUDE.md", *DOC_NAMES):
        if name not in documents:
            continue
        found, _ = declarations(documents[name], name)
        observations.extend(found)
        for item in found:
            if item["kind"] == "complete" and item["command"] != complete:
                raise SetupError(f"conflicting complete verification commands: {declared[0]['source']} declares {complete!r}; "
                                 f"{name} declares {item['command']!r}")
    selected = [item for item in observations if item["kind"] in {"complete", "focused"}]
    for item in observations:
        if item["kind"] == "prohibited":
            conflicting = next((claim for claim in selected if claim["command"] == item["command"]), None)
            if conflicting:
                raise SetupError(f"conflicting project restriction: {conflicting['source']} declares "
                                 f"{conflicting['command']!r}; {item['source']} prohibits the same command")

    check_build_command(complete, documents, required=not legacy)
    for item in observations:
        if item["source"] == "AGENTS.md" and item["kind"] == "focused":
            check_build_command(item["command"], documents, required=not legacy)
    workflows = root / ".github/workflows"
    if workflows.is_symlink() or workflows.parent.is_symlink():
        raise SetupError("CI evidence crosses a symlink")
    if workflows.is_dir():
        for path in sorted(workflows.iterdir()):
            if path.suffix not in {".yml", ".yaml"}:
                continue
            name = path.relative_to(root).as_posix()
            text = read_evidence(root, name)
            if text is not None:
                documents[name] = text
                evidence = ci_evidence(text, name, complete)
                observations.extend(evidence)
                if not any(item["kind"] == "ci-confirmed" for item in evidence):
                    different = next((item for item in evidence if item["kind"] == "ci-verification"), None)
                    if different:
                        raise SetupError(f"conflicting verification evidence: {declared[0]['source']} declares {complete!r}; "
                                         f"{name} runs {different['command']!r}")
    return {"completeVerification": complete,
            "focusedVerification": list(dict.fromkeys(item["command"] for item in observations
                                                      if item["kind"] == "focused")),
            "restrictions": list(dict.fromkeys(restrictions)),
            "sources": [*documents, "git"],
            "sourceHashes": {name: sha256_text(text) for name, text in documents.items()},
            "observedCommands": observations,
            "git": git,
            "legacyContract": legacy}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(discover(args.repository), ensure_ascii=False, indent=2))
    except (SetupError, OSError, ValueError) as error:
        raise SystemExit(f"Project policy discovery failed: {error}") from None


if __name__ == "__main__":
    main()
