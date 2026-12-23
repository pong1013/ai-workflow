"""Exercise the public runner and Make targets with an isolated test inventory."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "tests").mkdir()
        shutil.copy(ROOT / "Makefile", root)
        runner = (ROOT / "tests/run.sh").read_text()
        # Substitute the registrations only, keeping real option handling and exit status.
        inventory = list(re.finditer(r"(?m)^run_test .*\n", runner))
        assert inventory
        cases = """run_test "first [pair]" touch first
run_test "other p" touch other
run_test "second [pair]" touch second
"""
        script = runner[:inventory[0].start()] + cases + runner[inventory[-1].end():]
        (root / "tests/run.sh").write_text(script)
        env = {k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MAKELEVEL", "MFLAGS", "FILTER")}

        def check(command, expected, success=True):
            result = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True)
            seen = {name for name in ("first", "second", "other") if (root / name).exists()}
            assert seen == expected and (result.returncode == 0) == success, (command, seen, result)
            for name in seen:
                (root / name).unlink()

        bash = ["bash", "tests/run.sh"]
        pair = {"first", "second"}
        check(bash + ["--filter", " [pair]"], pair)
        check(["make", "focused", "FILTER=[pair]"], pair)
        for value in ("", " ", "absent"):
            check(bash + ["--filter", value], set(), False)
            check(["make", "focused", f"FILTER={value}"], set(), False)
        check(["make", "verify", "FILTER=[pair]"], pair | {"other"})


if __name__ == "__main__":
    main()
