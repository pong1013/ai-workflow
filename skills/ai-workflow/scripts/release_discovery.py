#!/usr/bin/env python3
"""Advisory stable release discovery for the complete installed Workflow."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import fcntl
import http.client
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import time
import urllib.request

sys.dont_write_bytecode = True

from workflow_version import InstallationError, installation_status

DOMAIN = "api.github.com"
ENDPOINT = f"https://{DOMAIN}/repos/pong1013/ai-workflow/releases/latest"
DAY = 24 * 60 * 60
INSTALLED = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?")
STABLE = re.compile(r"(?:v)?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?")


def stable_version(value):
    if not isinstance(value, str) or not (match := STABLE.fullmatch(value)):
        return None
    return ".".join(match.groups())


def order(version):
    return tuple(int(part) for part in version.split("."))


def latest_stable(payload):
    releases = payload if isinstance(payload, list) else [payload]
    versions = []
    for release in releases:
        if not isinstance(release, dict):
            continue
        if release.get("draft") is False and release.get("prerelease") is False:
            version = stable_version(release.get("tag_name"))
            if version is not None:
                versions.append(version)
    return max(versions, key=order) if versions else None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """A grant to api.github.com does not authorize a redirect elsewhere."""

    def redirect_request(self, *args, **kwargs):
        return None


def fetch_release():
    request = urllib.request.Request(
        ENDPOINT, headers={"Accept": "application/vnd.github+json", "User-Agent": "ai-workflow-version-check"}
    )
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=4) as response:
        return json.loads(response.read(1024 * 1024))


def safe_regular(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("unsafe version cache file")


def empty_cache():
    return {"lastAttempt": None, "stableVersion": None, "notices": {}}


def load_cache(path):
    safe_regular(path)
    if not path.exists():
        return empty_cache()
    value = json.loads(path.read_text())
    if not isinstance(value, dict) or set(value) != set(empty_cache()):
        raise ValueError("invalid version cache")
    stamp = value["lastAttempt"]
    if stamp is not None and (not isinstance(stamp, (int, float)) or not math.isfinite(stamp)):
        raise ValueError("invalid version cache timestamp")
    if value["stableVersion"] is not None and stable_version(value["stableVersion"]) != value["stableVersion"]:
        raise ValueError("invalid cached version")
    notices = value["notices"]
    if not isinstance(notices, dict) or any(stable_version(key) != key or type(day) is not int
                                            for key, day in notices.items()):
        raise ValueError("invalid cached notices")
    return value


def save_cache(path, value):
    safe_regular(path)
    fd, temporary = tempfile.mkstemp(prefix=".release-cache-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(value, stream, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


@contextmanager
def cache_lock(store):
    # Only an existing managed version store is accepted. Never create global
    # Workflow installation state as a side effect of a release check.
    lock = store / "release-cache.lock"
    safe_regular(lock)
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("unsafe release cache lock")
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield store / "release-cache.json"
    finally:
        os.close(fd)


def outcome(status, current=None):
    return {"status": status, "currentVersion": current, "stableVersion": None,
            "queried": False, "notified": False, "message": None}


def check_release(codex_home: Path, *, manual=False, now=None, fetch=None, network_allowed=False):
    """Read installed version, optionally query stable release, and record one daily notice."""
    result = outcome("unavailable")
    try:
        installation = installation_status(codex_home)
        if installation["status"] != "active":
            return outcome(installation["status"])
        current = INSTALLED.fullmatch(installation.get("version", ""))
        if current is None:
            return outcome("unrecognized-version")
        result = outcome("cached", installation["version"])
        timestamp = time.time() if now is None else now
        if not isinstance(timestamp, (int, float)) or not math.isfinite(timestamp):
            return outcome("unavailable", installation["version"])
        store = codex_home.resolve() / "workflow-versions"
        if store.is_symlink() or not store.is_dir():
            return outcome("unavailable", installation["version"])
        with cache_lock(store) as path:
            cache = load_cache(path)
            expired = cache["lastAttempt"] is None or timestamp - cache["lastAttempt"] >= DAY
            network_allowed = network_allowed and os.environ.get("CODEX_SANDBOX_NETWORK_DISABLED") != "1"
            if network_allowed and (manual or expired):
                # Persist the attempt before networking. Other processes and a
                # later session will respect it even if this fetch fails/crashes.
                cache["lastAttempt"] = timestamp
                save_cache(path, cache)
                result["queried"] = True
                try:
                    cache["stableVersion"] = latest_stable((fetch or fetch_release)())
                    save_cache(path, cache)
                    result["status"] = "checked"
                except (OSError, ValueError, TimeoutError, RuntimeError, http.client.HTTPException):
                    result["status"] = "offline"
            elif not network_allowed:
                result["status"] = "network-denied"
            stable = cache["stableVersion"]
            result["stableVersion"] = stable
            day = int(timestamp // DAY)
            if (stable and (*order(stable), True) > (*map(int, current.groups()[:3]), not current[4])
                    and cache["notices"].get(stable, -1) < day):
                cache["notices"][stable] = day
                save_cache(path, cache)
                result["notified"] = True
                result["message"] = f"AI Workflow stable version {stable} is available (installed {installation['version']}). Review the update before installing."
    except (InstallationError, OSError, ValueError, TypeError, KeyError):
        result["status"] = "unavailable"
        result["notified"] = False
        result["message"] = None
    return result


def default_codex_home():
    return Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex")))


def current_network_allows(explicit, cwd):
    if not explicit or os.environ.get("CODEX_SANDBOX_NETWORK_DISABLED") == "1":
        return False
    # For recognized Home contexts, treat the project boundary as additionally
    # binding. The host sandbox remains the final authority. Never follow a
    # hook payload into another checkout.
    for directory in (cwd, *cwd.parents):
        policy = directory / ".agents/permissions.toml"
        if policy.exists() or policy.is_symlink():
            try:
                scripts = Path(__file__).resolve().parents[2] / "setup-home-repo-permissions/scripts"
                sys.path.insert(0, str(scripts))
                from check_permissions import home_network_allowed
                return home_network_allowed(directory)
            except (ImportError, ValueError, OSError, RuntimeError):
                return False
    if os.environ.get("CODEX_PERMISSION_PROFILE") == "ai-workflow-home":
        return False
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex-home", type=Path, default=default_codex_home())
    parser.add_argument("--manual", action="store_true")
    parser.add_argument("--session-start", action="store_true")
    parser.add_argument("--allow-network", action="store_true",
                        help="run only under an already approved network grant")
    args = parser.parse_args()
    if args.manual and args.session_start:
        parser.error("SessionStart checks cannot be manual")
    result = check_release(args.codex_home, manual=args.manual,
                           network_allowed=current_network_allows(args.allow_network, Path.cwd().resolve()))
    if args.session_start:
        message = result["message"]
        if message:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                       "additionalContext": message},
                              "systemMessage": message}))
    else:
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
