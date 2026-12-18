from pathlib import Path
import tempfile
import unittest
import zipfile

from tools import package


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in package.REQUIRED:
            self.write(name, f"Fixture for {name}.\n")
        tech = package.TECHNIQUE
        self.write(package.SHADER, f"technique {tech} {{}}\n")
        self.write(package.PRESET, f"Techniques={tech}@{tech}.fx\nTechniqueSorting={tech}@{tech}.fx\n")

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())

    def test_deterministic_text_only(self):
        self.write("not-authorized.dll", "does not ship")
        first = package.build(self.root, self.root / "first")
        readme = self.root / "README.md"
        readme.write_bytes(readme.read_bytes().replace(b"\n", b"\r\n"))
        second = package.build(self.root, self.root / "second")
        self.assertEqual(first.read_bytes(), second.read_bytes())
        self.assertEqual(first.with_suffix(".zip.sha256").read_bytes(),
                         second.with_suffix(".zip.sha256").read_bytes())
        with zipfile.ZipFile(first) as zip_file:
            self.assertEqual(sorted(package.REQUIRED), zip_file.namelist())

    def test_preset_technique_guard(self):
        self.write(package.PRESET, "Techniques=Wrong@Wrong.fx\n")
        with self.assertRaisesRegex(ValueError, "preset"):
            package.build(self.root, self.root / "dist")

    def test_release_notes_required(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            package.build(self.root, self.root / "dist", "v0.1.0")
        notes = "docs/releases/v0.1.0.md"
        self.write(notes, "Specific release notes describing changes and tests. " * 3)
        file = package.build(self.root, self.root / "dist", "v0.1.0")
        with zipfile.ZipFile(file) as zip_file:
            self.assertIn(notes, zip_file.namelist())

    def test_tag_is_not_a_path(self):
        with self.assertRaisesRegex(ValueError, "invalid version tag"):
            package.build(self.root, self.root / "dist", "../../outside")

    def test_symlink_rejected(self):
        file = self.root / "README.md"
        file.unlink()
        try:
            file.symlink_to(self.root / "INSTALL.md")
        except OSError:
            self.skipTest("symlinks are unavailable on this system")
        with self.assertRaisesRegex(ValueError, "symlink"):
            package.build(self.root, self.root / "dist")


if __name__ == "__main__":
    unittest.main()
