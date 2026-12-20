import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SIDEBARS = Path(__file__).resolve().parents[1]
HEADER = "// Built from cmux-agent-chats/sidebars/src by build.sh. Edit there, not here."
OUTPUTS = {
    "chats-inbox.js",
    "chats-projects.js",
    "chats-compact.js",
    "chat-details.js",
    "chats-details.js",
}


class BuildTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=SIDEBARS)
        self.addCleanup(temp.cleanup)
        self.install_dir = Path(temp.name) / "test install"

    def build(self, *args, check=True):
        return subprocess.run(
            [SIDEBARS / "build.sh", "--no-reload", *args],
            env={**os.environ, "CMUX_SIDEBARS_DIR": str(self.install_dir)},
            capture_output=True,
            text=True,
            check=check,
        )

    def test_install_and_check_javascript(self):
        self.build()
        self.assertEqual({p.name for p in self.install_dir.iterdir()}, OUTPUTS)
        node = shutil.which("node")
        for name in sorted(OUTPUTS):
            with self.subTest(name=name):
                path = self.install_dir / name
                self.assertTrue(path.is_file())
                self.assertTrue(path.read_text().startswith(HEADER + "\n"))
                if node:
                    checked = subprocess.run([node, "--check", path], capture_output=True, text=True)
                    self.assertEqual(checked.returncode, 0, checked.stderr)
        if not node:
            print("node is missing, skipping JavaScript syntax checks.")

    def test_refuses_foreign_file_unless_forced(self):
        self.install_dir.mkdir()
        foreign = self.install_dir / "chats-projects.js"
        foreign.write_text("// User's own sidebar\n")
        result = self.build(check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(str(foreign), result.stderr)
        self.assertIn("--force", result.stderr)
        self.assertEqual(foreign.read_text(), "// User's own sidebar\n")
        self.assertEqual(list(self.install_dir.iterdir()), [foreign])
        self.build("--force")
        self.assertTrue(foreign.read_text().startswith(HEADER + "\n"))

    def test_uninstall_leaves_foreign_files(self):
        self.build()
        foreign = self.install_dir / "chat-details.js"
        unrelated = self.install_dir / "other.js"
        foreign.write_text("// User's own sidebar\n")
        unrelated.write_text("// Another sidebar\n")
        self.build("--uninstall")
        self.assertEqual(set(self.install_dir.iterdir()), {foreign, unrelated})
        self.assertEqual(foreign.read_text(), "// User's own sidebar\n")
        self.assertEqual(unrelated.read_text(), "// Another sidebar\n")

    def test_dry_run_leaves_install_dir_untouched(self):
        result = self.build("--dry-run")
        self.assertEqual(
            set(result.stdout.splitlines()),
            {f"Would write {self.install_dir / name}" for name in OUTPUTS},
        )
        self.assertFalse(self.install_dir.exists())
