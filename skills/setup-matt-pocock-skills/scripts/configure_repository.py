#!/usr/bin/env python3
"""Plan or apply deterministic GitHub repository setup for ai-workflow."""

from __future__ import annotations

import argparse
import difflib
import hashlib
import hmac
import json
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlparse


START = "<!-- ai-workflow:agent-skills:start -->"
END = "<!-- ai-workflow:agent-skills:end -->"
SECRET_PATTERNS = (
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"(?i)\bauthorization\s*:\s*(?:bearer|token)\s+\S+"),
    re.compile(r"(?i)\b(?:github[_-]?)?token\s*[:=]\s*[`\"']?[A-Za-z0-9_./+-]{12,}"),
)
CONTRACT_PATH = Path(".agents/project-contract.md")
RECEIPT_PATH = Path(".agents/setup/receipt.json")
RECEIPT_SCHEMA_VERSION = 1
RECEIPT_IGNORE_RULE = ".agents/setup/"
REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
TRACKER_REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+$")
REMOTE_NAME = re.compile(r"^[A-Za-z0-9._/-]+$")


class SetupError(Exception):
    pass


def github_repository(remote_url: str) -> str:
    value = remote_url.strip()
    if value.startswith("git@github.com:"):
        path = value.removeprefix("git@github.com:")
    else:
        parsed = urlparse(value)
        if parsed.hostname != "github.com":
            raise SetupError("remote URL is not a GitHub repository")
        path = parsed.path.lstrip("/")
    path = path.removesuffix(".git").rstrip("/")
    if not REPOSITORY.fullmatch(path):
        raise SetupError("remote URL does not contain one GitHub owner/repository")
    return path


def remote_repository_path(remote_url: str) -> str:
    value = remote_url.strip()
    scp_match = re.match(r"^[^@]+@[^:]+:(.+)$", value)
    if scp_match:
        path = scp_match.group(1)
    else:
        parsed = urlparse(value)
        if not parsed.scheme or not parsed.netloc:
            raise SetupError("remote URL is not a supported network repository")
        path = parsed.path.lstrip("/")
    path = path.removesuffix(".git").rstrip("/")
    if not TRACKER_REPOSITORY.fullmatch(path):
        raise SetupError("remote URL does not contain a concrete repository path")
    return path


def remote_hostname(remote_url: str) -> str:
    value = remote_url.strip()
    scp_match = re.match(r"^[^@]+@([^:]+):", value)
    if scp_match:
        return scp_match.group(1).lower()
    hostname = urlparse(value).hostname
    if not hostname:
        raise SetupError("remote URL has no hostname")
    return hostname.lower()


def git_remote_urls(root: Path, remote_name: str) -> tuple[str, ...]:
    urls: list[str] = []
    for mode in ((), ("--push",)):
        result = subprocess.run(
            ["git", "-C", str(root), "remote", "get-url", *mode, "--all", remote_name],
            check=False,
            capture_output=True,
            text=True,
        )
        values = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        if result.returncode != 0 or not values:
            raise SetupError(f"cannot resolve Git remote {remote_name}")
        urls.extend(values)
    urls = list(dict.fromkeys(urls))
    return tuple(urls)


def git_remote_url(root: Path, remote_name: str) -> str:
    urls = git_remote_urls(root, remote_name)
    identities = {github_repository(url) for url in urls}
    if len(identities) != 1:
        raise SetupError(f"Git remote {remote_name} has conflicting fetch/push targets")
    return urls[0]


def ensure_safe_target(root: Path, path: Path) -> None:
    try:
        relative = path.relative_to(root)
    except ValueError as error:
        raise SetupError(f"write target is outside repository: {path}") from error
    current = root
    for component in relative.parts:
        current = current / component
        if current.is_symlink():
            raise SetupError(f"write target traverses a symlink: {relative}")
    if path.exists() and not path.is_file():
        raise SetupError(f"write target is not a regular file: {relative}")


def read_contract(path: Path) -> str:
    """Check the reviewed Markdown shape without executing any repository command."""
    if path.is_symlink() or not path.is_file():
        raise SetupError("Project Contract must be a regular file")
    text = path.read_text(encoding="utf-8")
    if any(pattern.search(text) for pattern in SECRET_PATTERNS):
        raise SetupError("Project Contract appears to contain a credential")
    if not text.startswith("# Project Contract\n"):
        raise SetupError("expected # Project Contract")
    sections = re.split(r"^## (.+)$", text, flags=re.MULTILINE)
    headings = sections[1::2]
    contents = dict(zip(headings, sections[2::2]))
    for name in ("Verification", "Workspace", "Delivery"):
        if headings.count(name) != 1 or not contents[name].strip():
            raise SetupError(f"Project Contract needs one nonempty {name} section")
    verification = contents["Verification"]
    statuses = re.findall(r"^- Status: (.*)$", verification, re.MULTILINE)
    commands = re.findall(r"^- Complete verification: (.*)$", verification, re.MULTILINE)
    if statuses != ["complete"] or len(commands) != 1:
        raise SetupError("Project Contract requires complete status and one verification command")
    command = commands[0].strip().strip("`").strip()
    if not command or command.lower() in {"unconfigured", "none", "bootstrap", "todo", "n/a"}:
        raise SetupError("Project Contract verification command is missing")
    return text


def instruction_targets(root: Path, requested: str | None) -> list[Path]:
    agents = root / "AGENTS.md"
    claude = root / "CLAUDE.md"
    existing = [path for path in (agents, claude) if path.exists()]
    if existing:
        return existing
    if requested is None:
        raise SetupError(
            "neither AGENTS.md nor CLAUDE.md exists; select --instruction-file after user confirmation"
        )
    return [root / requested]


def managed_block(tracker_name: str, tracker_summary: str, domain_layout: str) -> str:
    domain_summary = (
        "This is a single-context repository with lazy root domain documentation."
        if domain_layout == "single"
        else "This is a multi-context repository using CONTEXT-MAP.md for discovery."
    )
    return f"""{START}
## Agent skills

### Issue tracker

{tracker_summary} See `docs/agents/issue-tracker.md`.

### Domain docs

{domain_summary} See `docs/agents/domain.md`.
{END}"""


def update_instruction(original: str, block: str, name: str) -> str:
    start_count = original.count(START)
    end_count = original.count(END)
    if start_count != end_count or start_count > 1:
        raise SetupError(f"{name} has malformed or duplicate managed block markers")
    if start_count == 1:
        start = original.index(START)
        end = original.index(END, start) + len(END)
        return original[:start] + block + original[end:]
    if re.search(r"(?m)^## Agent skills\s*$", original):
        raise SetupError(f"{name} has an unbounded Agent skills section requiring approved migration")
    prefix = original.rstrip()
    return f"{prefix}\n\n{block}\n" if prefix else f"{block}\n"


def receipt_ignore_context(root: Path) -> list[dict[str, object]]:
    context = []
    for relative in (Path(".agents/.gitignore"), Path(".agents/setup/.gitignore")):
        path = root / relative
        if any((root / Path(*relative.parts[:index])).is_symlink() for index in range(1, len(relative.parts) + 1)):
            raise SetupError(f"receipt ignore context traverses a symlink: {relative}")
        existed = path.exists()
        content = path.read_text(encoding="utf-8") if existed else ""
        context.append(
            {
                "path": relative.as_posix(),
                "existed": existed,
                "hash": sha256_text(content),
            }
        )
    return context


def gitignore_ignores_receipt(content: str, root: Path) -> bool:
    with tempfile.TemporaryDirectory(prefix="ai-workflow-ignore-") as temporary:
        probe = Path(temporary)
        initialized = subprocess.run(
            ["git", "-c", "core.excludesFile=/dev/null", "-C", str(probe), "init", "-q"],
            check=False,
            capture_output=True,
            text=True,
        )
        if initialized.returncode != 0:
            raise SetupError("cannot initialize isolated Git ignore validation")
        (probe / ".gitignore").write_text(content, encoding="utf-8")
        for record in receipt_ignore_context(root):
            if not record["existed"]:
                continue
            source = root / record["path"]
            target = probe / record["path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
        receipt_probe = probe / RECEIPT_PATH
        receipt_probe.parent.mkdir(parents=True, exist_ok=True)
        receipt_probe.write_text("setup receipt probe\n", encoding="utf-8")
        ignored = subprocess.run(
            [
                "git",
                "-c",
                "core.excludesFile=/dev/null",
                "-C",
                str(probe),
                "check-ignore",
                "-q",
                "--no-index",
                "--",
                RECEIPT_PATH.as_posix(),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        return ignored.returncode == 0


def update_gitignore(original: str, root: Path) -> str:
    if gitignore_ignores_receipt(original, root):
        return original
    prefix = original if not original or original.endswith("\n") else original + "\n"
    proposed = f"{prefix}{RECEIPT_IGNORE_RULE}\n"
    if not gitignore_ignores_receipt(proposed, root):
        raise SetupError("cannot make .agents/setup/ effectively ignored with the proposed .gitignore")
    return proposed


def render_tracker(template: str, repository: str, remote_name: str) -> str:
    return (
        template.replace("<confirmed-owner>/<confirmed-repository>", repository)
        .replace("<confirmed-remote-name>", remote_name)
        .replace("<owner/repository>", repository)
    )


def navigation(text: str) -> dict[str, tuple[str, str]]:
    """Parse only the Other Repos section. Never execute Markdown or clone a URL."""
    parts = re.split(r"(?m)^## Other Repos[ \t]*$", text)
    if len(parts) == 1:
        return {}
    if len(parts) != 2:
        raise SetupError("duplicate Other Repos headings")
    section = re.split(r"(?m)^(?:#{1,2} |<!-- ai-workflow:agent-skills:)", parts[1])[0]
    pointers = {}
    for line in section.strip().splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(
            r"- ([A-Za-z0-9_.-]+)(?: \([^\n]*\))? — (.+?) — "
            r"(?:https://github\.com/|git@github\.com:)([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)\.git",
            line.strip(),
        )
        if not match:
            raise SetupError("malformed Other Repos pointer")
        alias, path, repo = match.groups()
        if alias in {".", ".."}:
            raise SetupError("invalid navigation alias")
        if any(a.casefold() == alias.casefold() for a in pointers):
            raise SetupError("duplicate Other Repos alias")
        pointers[alias] = (path, repo)
    if not pointers:
        raise SetupError("empty Other Repos section")
    return pointers


def home_block(projects: list[list[str]]) -> str:
    lines = ["## Other Repos", ""]
    for project in projects:
        if not isinstance(project, list) or len(project) != 3 or not all(
            isinstance(item, str) and item.strip() == item and item
            and item.isprintable() and " — " not in item for item in project
        ):
            raise SetupError("invalid Home Repo pointer")
        alias, path, repo = project
        if (not re.fullmatch(r"[A-Za-z0-9_.-]+", alias) or alias in {".", ".."}
                or not REPOSITORY.fullmatch(repo)
                or "://" in path or any(c in path for c in "<>") or
                any(pattern.search(path) for pattern in SECRET_PATTERNS)):
            raise SetupError("invalid Home Repo alias, local path or GitHub repository")
        lines.append(f"- {alias} — {path} — https://github.com/{repo}.git")
    section = "\n".join(lines)
    navigation(section)
    return section


def contract_instructions(text: str):
    """Keep each original instruction in order under its original heading."""
    section = ""
    for line in text.splitlines():
        if line.startswith("## "):
            section = line
        if section == "## Verification" and line.startswith(("- Status: ", "- Complete verification: ")):
            continue
        if line.strip():
            yield section, line


# Old generated tracker sentences from released templates. Match exact lines
# only in their original sections; custom restrictions and other prose survive.
GITHUB_TRACKER_MIGRATIONS = (
    (
        "## Read operations",
        ("- Resolve a bare number as an issue or pull request before acting because GitHub shares one number space.",),
        "- Resolve a bare number as an issue or pull request before acting because GitHub shares one number space. For a multi-repository Feature Run always use the full owner/repository#number identity, verified against the controller-approved scope route.",
    ),
    (
        "## AI Workflow conventions",
        ("- The canonical specification is one GitHub parent issue.",),
        "- The canonical specification is one GitHub parent issue. In a Home Repo Full Workflow a single-repository scope uses that repository’s tracker, whereas a multi-repository scope uses Home. Apply this routing separately to each specification and ticket. The controller verifies every destination and affected checkout before the applicable approval.",
    ),
    (
        "## AI Workflow conventions",
        ("- When native sub-issues or dependencies are unavailable, use an explicit `Part of #<parent>` or `Blocked by: #<number>` body fallback and report the limitation.",),
        "- When native sub-issues or dependencies are unavailable, use an explicitly approved `Part of owner/repository#<parent>` or `Blocked by: owner/repository#<number>` body fallback and report the limitation. Verify relationships using the related repository and numeric database ID.",
    ),
    (
        "## AI Workflow conventions",
        (
            "- The ready frontier contains open child tickets with no open blockers. This release works one frontier ticket at a time in approved order.",
            "- The ready frontier contains open child tickets whose blockers are all complete in the current run. This release works one frontier ticket at a time in approved order.",
        ),
        "- The ready frontier contains open child tickets whose blockers are all complete in the current run. The controller schedules frontier tickets in approved order, subject to established isolated workspaces, disjoint write ownership and live capacity for both worker roles.",
    ),
    (
        "## AI Workflow conventions",
        ('- A pull request may contain closing references for the parent and tickets; they take effect only after merge. `$ai-workflow` never merges or directly closes them.',),
        '- Draft pull requests use fully qualified non-closing `Refs owner/repository#number` lines. A final approved PR may use `Closes owner/repository#number` only when its own verified tip covers the issue’s complete required single-repository scope. Shared multi-PR issues retain non-closing references and the controller reports that automatic closure is unavailable. `$ai-workflow` never merges or directly closes issues.',
    ),
    (
        '## When a Skill says "publish to the issue tracker"',
        ("Create the exact GitHub issue authorized by the current Specification or Ticket Breakdown Gate in the configured repository.",),
        "Create the exact GitHub issue authorized by the current Specification or Ticket Breakdown Gate in the explicitly approved scope-routed repository (the configured repository when invoked independently).",
    ),
    (
        '## When a Skill says "fetch the relevant ticket"',
        ("Read the exact issue, comments, parent/sub-issue relationship, and dependencies from the configured repository.",),
        "Read the exact issue, comments, parent/sub-issue relationship, and dependencies from the approved repository identity. In multi-repository work use fully qualified references rather than assuming the checkout and issue repositories are identical.",
    ),
)


def migrate_github_tracker(current: str) -> str:
    """Upgrade only recognized generated lines, excluding fenced examples."""
    lines = current.splitlines(keepends=True)
    section = ""
    fenced = ""
    positions: dict[tuple[str, str], list[int]] = {}
    for index, record in enumerate(lines):
        line = record.rstrip("\r\n")
        fence = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if fenced:
            if (fence and fence[1][0] == fenced[0] and len(fence[1]) >= len(fenced)
                    and not line[fence.end():].strip()):
                fenced = ""
            continue
        if fence:
            fenced = fence[1]
            continue
        if re.match(r"^#{1,6} ", line):
            section = line
        positions.setdefault((section, line), []).append(index)

    for heading, legacy, replacement in GITHUB_TRACKER_MIGRATIONS:
        matches = [
            index for old in legacy for index in positions.get((heading, old), [])
        ]
        occurrences = [
            index for (_, line), indices in positions.items() if line in legacy
            for index in indices
        ]
        if not occurrences:
            continue
        if (len(matches) != 1 or occurrences != matches
                or positions.get((heading, replacement))):
            raise SetupError(f"ambiguous generated tracker instructions under {heading}; review before migration")
        index = matches[0]
        old = lines[index].rstrip("\r\n")
        lines[index] = replacement + lines[index][len(old):]
    return "".join(lines)


def migration_inputs(root: Path, changes: dict[Path, str]) -> None:
    """Retain existing compatible documents as token-bound identity inputs."""
    for name in ("issue-tracker.md", "domain.md"):
        path = root / "docs/agents" / name
        ensure_safe_target(root, path)
        if not path.exists():
            continue
        current = path.read_text(encoding="utf-8")
        if any(pattern.search(current) for pattern in SECRET_PATTERNS):
            raise SetupError(f"possible credential in {name}")
        if name == "issue-tracker.md":
            fields = r"^(?:# Issue tracker: |- \*\*(?:Repository|Configured from remote|Root):\*\* ).*$"
            if ("<confirmed-" in current or
                    re.findall(fields, current, re.M) != re.findall(fields, changes[path], re.M)):
                raise SetupError("tracker identity conflict; resolve before migration")
            if changes[path].startswith("# Issue tracker: GitHub\n"):
                current = migrate_github_tracker(current)
        elif not current.startswith("# Domain Docs"):
            raise SetupError("incompatible domain.md; review before migration")
        changes[path] = current


def changes_for(args: argparse.Namespace) -> tuple[dict[Path, str], tuple[str, ...]]:
    root = args.repository_root.resolve()
    if not root.is_dir() or not (root / ".git").exists():
        raise SetupError("repository root must be an existing Git worktree")
    if not REMOTE_NAME.fullmatch(args.remote_name) or args.remote_name.startswith("-"):
        raise SetupError("--remote-name contains unsupported characters")

    skill_root = Path(__file__).resolve().parent.parent
    if args.tracker == "github":
        tracker_repository = args.github_repository
        if not tracker_repository or not REPOSITORY.fullmatch(tracker_repository):
            raise SetupError("GitHub setup requires --github-repository owner/repository")
        remote_urls = git_remote_urls(root, args.remote_name)
        remote_identities = {github_repository(url) for url in remote_urls}
        tracker_name = "GitHub"
        tracker_template_name = "issue-tracker-github.md"
        tracker_summary = f"Specifications and tickets are tracked in `{tracker_repository}` GitHub Issues."
    elif args.tracker == "gitlab":
        tracker_repository = args.tracker_repository
        if not tracker_repository or not TRACKER_REPOSITORY.fullmatch(tracker_repository):
            raise SetupError("GitLab setup requires --tracker-repository group/repository")
        remote_urls = git_remote_urls(root, args.remote_name)
        if any(remote_hostname(url) == "github.com" for url in remote_urls):
            raise SetupError("GitLab setup cannot use a GitHub remote")
        remote_identities = {remote_repository_path(url) for url in remote_urls}
        tracker_name = "GitLab"
        tracker_template_name = "issue-tracker-gitlab.md"
        tracker_summary = f"Specifications and tickets are configured for `{tracker_repository}` GitLab."
    else:
        tracker_repository = ".scratch/"
        remote_urls = ()
        remote_identities = {tracker_repository}
        tracker_name = "Local Markdown"
        tracker_template_name = "issue-tracker-local.md"
        tracker_summary = "Specifications and tickets use Local Markdown under `.scratch/`."
    if len(remote_identities) != 1:
        raise SetupError(f"Git remote {args.remote_name} has conflicting fetch/push targets")
    remote_repository = next(iter(remote_identities))
    if remote_repository != tracker_repository:
        raise SetupError(
            f"configured repository {tracker_repository} does not match remote {remote_repository}"
        )

    tracker_template = (skill_root / tracker_template_name).read_text(encoding="utf-8")
    domain_template = (skill_root / "domain.md").read_text(encoding="utf-8")
    block = managed_block(tracker_name, tracker_summary, args.domain_layout)
    changes = {
        root / ".gitignore": update_gitignore(
            (root / ".gitignore").read_text(encoding="utf-8")
            if (root / ".gitignore").exists()
            else "",
            root,
        ),
        root / "docs/agents/issue-tracker.md": render_tracker(
            tracker_template, tracker_repository, args.remote_name
        ),
        root / "docs/agents/domain.md": domain_template,
    }
    migrating = getattr(args, "migrate", False)
    if migrating:
        migration_inputs(root, changes)
    if getattr(args, "contract_file", None) is not None or migrating:
        target = root / CONTRACT_PATH
        ensure_safe_target(root, target)
        existing = target.read_text(encoding="utf-8") if target.exists() else ""
        if any(pattern.search(existing) for pattern in SECRET_PATTERNS):
            raise SetupError("refusing to preview a Project Contract containing credentials")
        changes[target] = read_contract(args.contract_file or target)
        if migrating and existing and existing != changes[target]:
            try:
                read_contract(target)
            except SetupError:
                proposed = contract_instructions(changes[target])
                if any(item not in proposed for item in contract_instructions(existing)):
                    raise SetupError("migration must preserve existing Project Contract instructions")
            else:
                raise SetupError("migration cannot replace an already complete Project Contract")
    targets = instruction_targets(root, args.instruction_file)
    projects = getattr(args, "home_project", None)
    if projects:
        if args.tracker != "github" or root / "AGENTS.md" not in targets:
            raise SetupError("Home Repo requires GitHub and AGENTS.md")
        block = block.replace(END, "\n" + home_block(projects) + "\n" + END)
    for target in targets:
        ensure_safe_target(root, target)
        original = target.read_text(encoding="utf-8") if target.exists() else ""
        if not projects and START in original and "## Other Repos" in original.split(START, 1)[1].split(END, 1)[0]:
            raise SetupError("repeat --home-project with all managed pointers to preserve Home Repo mode")
        changes[target] = update_instruction(original, block, target.name)
        if migrating and START in original and changes[target] != original:
            raise SetupError(f"migration cannot replace the existing {target.name} block; review layout and pointers")
        if target.name == "AGENTS.md":
            navigation(changes[target])
    for target in changes:
        ensure_safe_target(root, target)
    return changes, remote_urls


def setup_plan_token(
    args: argparse.Namespace,
    changes: dict[Path, str],
    before: dict[Path, str],
    existed: dict[Path, bool],
    remote_urls: tuple[str, ...],
) -> str:
    payload = setup_plan_payload(args, changes, before, existed, remote_urls)
    digest = hashlib.sha256(
        canonical_json(payload).encode("utf-8")
    ).hexdigest()
    return f"sha256:{digest}"


def canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def sha256_text(value: str) -> str:
    return f"sha256:{hashlib.sha256(value.encode('utf-8')).hexdigest()}"


def setup_plan_payload(
    args: argparse.Namespace,
    changes: dict[Path, str],
    before: dict[Path, str],
    existed: dict[Path, bool],
    remote_urls: tuple[str, ...],
) -> dict[str, object]:
    root = args.repository_root.resolve()
    return {
        **({"migrate": True} if getattr(args, "migrate", False) else {}),
        "repositoryRoot": str(root),
        "tracker": args.tracker,
        "githubRepository": args.github_repository,
        "trackerRepository": args.tracker_repository,
        "remoteName": args.remote_name,
        "remoteUrls": list(remote_urls),
        "domainLayout": args.domain_layout,
        "instructionFile": args.instruction_file,
        "receiptIgnoreContext": receipt_ignore_context(root),
        "files": [
            {
                "path": str(path.relative_to(root)),
                "existed": existed[path],
                "before": hashlib.sha256(before[path].encode("utf-8")).hexdigest(),
                "after": hashlib.sha256(changes[path].encode("utf-8")).hexdigest(),
            }
            for path in sorted(changes, key=lambda item: str(item.relative_to(root)))
        ],
    }


def changed_hunks(before: str, after: str) -> list[dict[str, object]]:
    before_lines = before.splitlines(keepends=True)
    after_lines = after.splitlines(keepends=True)
    matcher = difflib.SequenceMatcher(None, before_lines, after_lines, autojunk=False)
    hunks: list[dict[str, object]] = []
    for index, group in enumerate(matcher.get_grouped_opcodes(n=3), start=1):
        first = group[0]
        last = group[-1]
        before_start, before_end = first[1], last[2]
        after_start, after_end = first[3], last[4]
        hunks.append(
            {
                "index": index,
                "before": {
                    "startLine": before_start + 1,
                    "lineCount": before_end - before_start,
                    "hash": sha256_text("".join(before_lines[before_start:before_end])),
                },
                "after": {
                    "startLine": after_start + 1,
                    "lineCount": after_end - after_start,
                    "hash": sha256_text("".join(after_lines[after_start:after_end])),
                },
            }
        )
    return hunks


def receipt_scope(relative: Path) -> str:
    if relative == CONTRACT_PATH or relative.parts[:2] == ("docs", "agents"):
        return "complete-file"
    if relative == Path(".gitignore"):
        return "ignore-rule"
    return "managed-block"


def repository_identity(
    args: argparse.Namespace, remote_urls: tuple[str, ...]
) -> dict[str, object]:
    identities: set[str]
    if args.tracker == "github":
        identities = {github_repository(url) for url in remote_urls}
    elif args.tracker == "gitlab":
        identities = {remote_repository_path(url) for url in remote_urls}
    else:
        identities = {".scratch/"}
    return {
        "root": str(args.repository_root.resolve()),
        "tracker": args.tracker,
        "trackerRepository": next(iter(identities)),
        "remoteName": args.remote_name,
    }


def write_setup_receipt(
    args: argparse.Namespace,
    changed: list[tuple[Path, str, str]],
    existed: dict[Path, bool],
    remote_urls: tuple[str, ...],
    plan_token: str,
) -> Path:
    root = args.repository_root.resolve()
    receipt_path = root / RECEIPT_PATH
    ensure_safe_target(root, receipt_path)
    mutations = []
    for path, before, after in sorted(changed, key=lambda item: str(item[0].relative_to(root))):
        relative = path.relative_to(root)
        mutations.append(
            {
                "path": relative.as_posix(),
                "scope": receipt_scope(relative),
                "existed": existed[path],
                "beforeHash": sha256_text(before),
                "afterHash": sha256_text(after),
                "hunks": changed_hunks(before, after),
                "provenance": "setup/configuration",
            }
        )
    receipt: dict[str, object] = {
        "schemaVersion": RECEIPT_SCHEMA_VERSION,
        "repository": repository_identity(args, remote_urls),
        "approvedPlan": {
            "token": plan_token,
            "homeProjects": args.home_project,
            "includesContract": args.contract_file is not None or args.migrate,
            "migrate": args.migrate,
            "tracker": args.tracker,
            "githubRepository": args.github_repository,
            "trackerRepository": args.tracker_repository,
            "remoteName": args.remote_name,
            "domainLayout": args.domain_layout,
            "instructionFile": args.instruction_file,
        },
        "planToken": plan_token,
        "mutations": mutations,
        "approvalAuthority": False,
    }
    receipt["checksum"] = sha256_text(canonical_json(receipt))
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return receipt_path


def print_diff(path: Path, before: str, after: str, root: Path) -> None:
    relative = path.relative_to(root)
    diff = difflib.unified_diff(
        before.splitlines(keepends=True),
        after.splitlines(keepends=True),
        fromfile=f"a/{relative}",
        tofile=f"b/{relative}",
    )
    print("".join(diff), end="")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("repository_root", type=Path)
    parser.add_argument("--tracker", choices=("github", "gitlab", "local-markdown"), default="github")
    parser.add_argument("--github-repository")
    parser.add_argument("--tracker-repository")
    parser.add_argument("--remote-name", default="origin")
    parser.add_argument("--domain-layout", choices=("single", "multi"), default="single")
    parser.add_argument("--instruction-file", choices=("AGENTS.md", "CLAUDE.md"))
    parser.add_argument("--home-project", nargs=3, action="append", metavar=("ALIAS", "PATH", "OWNER/REPO"))
    parser.add_argument("--migrate", action="store_true",
                        help="fill setup gaps and preserve compatible project documents")
    parser.add_argument("--contract-file", type=Path, help="reviewed project contract draft")
    parser.add_argument("--workspace-confirmed", action="store_true")
    parser.add_argument("--contract-confirmed", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirmed", action="store_true")
    parser.add_argument("--plan-token")
    args = parser.parse_args()

    if (args.workspace_confirmed or args.contract_confirmed) and not (args.apply and args.contract_file):
        raise SystemExit("contract approvals require --apply and --contract-file")
    if args.confirmed and not args.apply:
        raise SystemExit("--confirmed is valid only with --apply")

    try:
        changes, remote_urls = changes_for(args)
    except (OSError, SetupError, ValueError) as error:
        raise SystemExit(f"setup configuration error: {error}") from error

    root = args.repository_root.resolve()
    before = {}
    existed = {}
    changed = []
    for path, after in changes.items():
        existed[path] = path.exists()
        before[path] = path.read_text(encoding="utf-8") if existed[path] else ""
        if before[path] != after:
            changed.append((path, before[path], after))
            print_diff(path, before[path], after, root)
    if not changed:
        print("No changes.")
        return
    plan_token = setup_plan_token(args, changes, before, existed, remote_urls)
    persist_contract = any(path == root / CONTRACT_PATH for path, _, _ in changed)
    if not args.apply:
        if persist_contract:
            print("Contract writes also require --workspace-confirmed and --contract-confirmed")
        print(f"Setup plan token: {plan_token}")
        print(
            "Preview only; rerun the identical command with --apply --confirmed "
            "--plan-token <token> after Setup Confirmation Gate."
        )
        return
    if not args.confirmed or not args.plan_token:
        raise SystemExit(
            "refusing to write without --apply, --confirmed, and the approved --plan-token"
        )
    if persist_contract and not (args.workspace_confirmed and args.contract_confirmed):
        raise SystemExit("Contract writes require --workspace-confirmed and --contract-confirmed")
    if not hmac.compare_digest(args.plan_token, plan_token):
        raise SystemExit("setup plan changed after preview; preview and approve the new diff")
    try:
        fresh_changes, fresh_remote_urls = changes_for(args)
    except (OSError, SetupError, ValueError) as error:
        raise SystemExit(f"setup configuration changed after preview: {error}") from error
    if fresh_changes != changes or fresh_remote_urls != remote_urls:
        raise SystemExit("setup targets or remote changed after preview; preview again")
    for path, original in before.items():
        ensure_safe_target(root, path)
        current_exists = path.exists()
        current = path.read_text(encoding="utf-8") if current_exists else ""
        if current_exists != existed[path] or current != original:
            raise SystemExit(f"{path.relative_to(root)} changed after preview; preview again")
    if not gitignore_ignores_receipt(changes[root / ".gitignore"], root):
        raise SystemExit(
            "refusing to apply because the approved .gitignore does not ignore "
            ".agents/setup/receipt.json"
        )
    for path, _, after in changed:
        ensure_safe_target(root, path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(after, encoding="utf-8")
    receipt_path = write_setup_receipt(args, changed, existed, remote_urls, plan_token)
    print(f"Applied {len(changed)} setup file(s).")
    print(f"Setup receipt: {receipt_path.relative_to(root)}")


if __name__ == "__main__":
    main()
