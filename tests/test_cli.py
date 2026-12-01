import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from juridico_open.cli import main


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "corpus"
        (self.root / "federal").mkdir(parents=True)
        (self.root / "federal/lei.md").write_text(
            "---\n"
            "titulo: Lei 1\n"
            "tipo: Lei Ordinária\n"
            'numero: "1"\n'
            "fonte: https://example.org/lei\n"
            "---\n"
            "**Art. 1º** Proteção do trabalhador.\n"
        )
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.org")
        self.git("add", ".")
        self.git("commit", "-m", "corpus")
        self.db = Path(self.tmp.name) / "index.sqlite"

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.root), *args], text=True, stderr=subprocess.DEVNULL
        ).strip()

    def run_cli(self, *argv):
        out = io.StringIO()
        with patch("sys.argv", ["juridico-open", *argv]), contextlib.redirect_stdout(out):
            code = main()
        return code, out.getvalue()

    def index(self, *extra):
        return self.run_cli("index", "--corpus", str(self.root), "--output", str(self.db), *extra)

    def references(self) -> Path:
        _, out = self.run_cli("search", "--index", str(self.db), "--query", "proteção")
        path = Path(self.tmp.name) / "refs.json"
        path.write_text(out)
        return path

    def test_index_search_article_and_info_roundtrip(self):
        self.assertEqual(self.index()[0], 0)
        code, out = self.run_cli("search", "--index", str(self.db), "--query", "proteção")
        self.assertEqual(code, 0)
        result = json.loads(out)[0]
        self.assertEqual(result["article_number"], "1")
        self.assertEqual(result["path"], "federal/lei.md")
        code, out = self.run_cli(
            "article", "--index", str(self.db), "--path", "federal/lei.md", "--number", "1"
        )
        self.assertEqual(code, 0)
        self.assertIn("Proteção do trabalhador", json.loads(out)[0]["article_text"])
        code, out = self.run_cli("info", "--index", str(self.db))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["documents"], 1)

    def test_search_jsonl_outputs_one_object_per_line(self):
        self.index()
        code, out = self.run_cli(
            "search", "--index", str(self.db), "--query", "proteção", "--jsonl"
        )
        self.assertEqual(code, 0)
        lines = [json.loads(line) for line in out.strip().splitlines()]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["line_start"], 7)

    def test_search_filters_by_metadata(self):
        self.index()
        code, out = self.run_cli(
            "search", "--index", str(self.db), "--query", "proteção", "--tipo", "Decreto"
        )
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), [])

    def test_batch_verify_returns_one_on_failure(self):
        self.index()
        references = json.loads(self.references().read_text())
        broken = dict(references[0], sha256="0" * 64)
        path = Path(self.tmp.name) / "batch.json"
        path.write_text(json.dumps([references[0], broken]))
        code, out = self.run_cli(
            "verify", "--corpus", str(self.root), "--references", str(path)
        )
        self.assertEqual(code, 1)
        body = json.loads(out)
        self.assertFalse(body["verified"])
        self.assertEqual((body["total"], body["ok"]), (2, 1))

    def test_batch_verify_returns_zero_when_all_match(self):
        self.index()
        code, out = self.run_cli(
            "verify", "--corpus", str(self.root), "--references", str(self.references())
        )
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["verified"])

    def test_skills_command_lists_and_copies(self):
        code, out = self.run_cli("skills")
        self.assertEqual(code, 0)
        names = {item["name"] for item in json.loads(out)}
        self.assertIn("trabalhista", names)
        destination = Path(self.tmp.name) / "skills"
        code, out = self.run_cli("skills", "--copy", str(destination))
        self.assertEqual(code, 0)
        self.assertTrue((destination / "trabalhista" / "SKILL.md").is_file())

    def test_skip_worktree_entries_are_ignored(self):
        self.git("update-index", "--skip-worktree", "federal/lei.md")
        code, out = self.index()
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["documents"], 0)

    def test_missing_index_exits_2(self):
        with self.assertRaises(SystemExit) as error:
            self.run_cli(
                "search", "--index", str(Path(self.tmp.name) / "nope"), "--query", "lei"
            )
        self.assertEqual(error.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
