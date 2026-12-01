import runpy
import sysconfig
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from juridico_open import __version__
from juridico_open.cli import _skills_root

ROOT = Path(__file__).resolve().parents[1]


def manifest():
    return runpy.run_path(str(ROOT / "scripts" / "skills_manifest.py"))


class PackagingTests(unittest.TestCase):
    def test_version_matches_package(self):
        data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(data["project"]["version"], __version__)

    def test_metadata_points_at_the_repository(self):
        data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(data["project"]["readme"], "README.md")
        self.assertEqual(
            data["project"]["urls"]["Repository"],
            "https://github.com/criptogus/juridico-open",
        )

    def test_every_skill_is_installed_under_share(self):
        entries = dict(manifest()["skills_data_files"](ROOT / "skills"))
        names = {path.parent.name for path in (ROOT / "skills").glob("*/SKILL.md")}
        self.assertEqual(
            set(entries), {f"share/juridico-open/skills/{name}" for name in names}
        )
        for sources in entries.values():
            self.assertEqual([Path(source).name for source in sources], ["SKILL.md"])
            self.assertTrue((ROOT / sources[0]).is_file())

    def test_skills_root_falls_back_to_installed_share(self):
        with tempfile.TemporaryDirectory() as tmp:
            installed = Path(tmp) / "share" / "juridico-open" / "skills" / "trabalhista"
            installed.mkdir(parents=True)
            (installed / "SKILL.md").write_text("---\nname: trabalhista\n---\ncorpo\n")
            with patch.object(sysconfig, "get_path", return_value=tmp):
                self.assertEqual(_skills_root(Path(tmp) / "checkout"), installed.parent)

    def test_skills_root_reports_missing_installation(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(sysconfig, "get_path", return_value=tmp):
                with self.assertRaises(ValueError):
                    _skills_root(Path(tmp) / "checkout")


if __name__ == "__main__":
    unittest.main()
