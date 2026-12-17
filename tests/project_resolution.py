"""Public setup and read-only project selection against disposable sibling repos."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/setup-matt-pocock-skills/scripts"


class ProjectResolution(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.api = self.configure("api")

    def cli(self, script, *args, success=True):
        result = subprocess.run([sys.executable, SCRIPTS / script, *args],
                                text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        if not success:
            self.assertNotIn("Traceback", result.stderr)
        return result.stdout

    def configure(self, name, *options):
        root = self.folder / name
        subprocess.run(["git", "init", "-q", root], check=True)
        subprocess.run(["git", "-C", root, "remote", "add", "origin",
                        f"git@github.com:example/{name}.git"], check=True)
        args = ("configure_repository.py", root, "--github-repository", f"example/{name}",
                "--contract-file", ROOT / ".agents/project-contract.md",
                "--instruction-file", "AGENTS.md", *options)
        preview = self.cli(*args)
        token = next(line.split(": ", 1)[1] for line in preview.splitlines()
                     if line.startswith("Setup plan token: "))
        self.assertFalse((root / "AGENTS.md").exists())
        self.cli(*args, "--apply", "--confirmed", "--workspace-confirmed",
                 "--contract-confirmed", "--plan-token", token)
        return root

    def test_standalone(self):
        selected = json.loads(self.cli("resolve_project.py", self.api))
        self.assertEqual(selected["mode"], "standalone")
        self.assertEqual(selected["root"], str(self.api))
        self.assertEqual(selected["repository"], "example/api")

    def home(self):
        return self.configure("home", "--home-project", "api", "../api", "example/api")

    def snapshot(self):
        return {p: p.read_bytes() for p in self.folder.rglob("*")
                if p.is_file() and ".git" not in p.parts}

    def test_home_setup_and_read_only_resolution(self):
        home = self.home()
        self.cli("validate_setup_receipt.py", home)
        before = self.snapshot()
        selected = json.loads(self.cli("resolve_project.py", home, "--target", "api"))
        self.assertEqual(selected["mode"], "home")
        self.assertEqual(selected["root"], str(self.api))
        self.assertEqual(selected["repository"], "example/api")
        self.assertEqual(self.snapshot(), before)

    def test_refuse_ambiguous_or_missing_target(self):
        home = self.home()
        self.cli("resolve_project.py", home, success=False)
        self.cli("resolve_project.py", home, "--target", "unknown", success=False)
        self.cli("resolve_project.py", self.api, "--target", "api", success=False)
        instructions = home / "AGENTS.md"
        content = instructions.read_text()
        pointer = next(line for line in content.splitlines() if "../api" in line)
        instructions.write_text(content.replace(pointer, pointer + "\n" + pointer))
        self.cli("resolve_project.py", home, "--target", "api", success=False)

    def test_refuse_drifted_remote_on_either_side(self):
        home = self.home()
        for root in (self.api, home):
            with self.subTest(repository=root.name):
                git = ["git", "-C", root, "config"]
                subprocess.run([*git, "remote.origin.pushurl", "git@github.com:other/fork.git"],
                               check=True)
                self.cli("resolve_project.py", home, "--target", "api", success=False)
                subprocess.run([*git, "--unset", "remote.origin.pushurl"], check=True)

    def test_pointer_must_agree_with_target_even_when_both_setups_are_valid(self):
        home = self.configure("home", "--home-project", "api", "../api", "example/ui")
        self.cli("resolve_project.py", home, "--target", "api", success=False)

    def test_refuse_missing_target_contract(self):
        home = self.home()
        (self.api / ".agents/project-contract.md").unlink()
        self.cli("resolve_project.py", home, "--target", "api", success=False)


if __name__ == "__main__":
    unittest.main()
