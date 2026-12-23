"""Select a release preview only for isolated Changeset note edits."""
import re
import subprocess
import sys


def notes_only(base, head):
    if not all(re.fullmatch(r"[0-9a-f]{40}", sha) for sha in (base, head)):
        return False
    result = subprocess.run(
        ["git", "diff", "--raw", "-z", "--no-renames", "--no-ext-diff",
         "--ignore-submodules=none", base, head, "--"],
        stdout=subprocess.PIPE,
    )
    fields = result.stdout.split(b"\0")
    if result.returncode or len(fields) < 3 or fields.pop() or len(fields) % 2:
        return False
    for metadata, path in zip(fields[::2], fields[1::2]):
        if not re.fullmatch(rb"\.changeset/[a-z0-9][a-z0-9-]{0,79}\.md", path):
            return False
        old, new, _, _, status = metadata.split()
        if new != b"100644" or (old, status) not in {(b":000000", b"A"), (b":100644", b"M")}:
            return False
    return True


if __name__ == "__main__":
    print("preview" if len(sys.argv) == 3 and notes_only(*sys.argv[1:]) else "full")
