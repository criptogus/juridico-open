import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

from juridico_open.core import build_index, index_info, read_document, search


def blob(raw: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()


class IndexHardeningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "corpus"
        (self.root / "federal").mkdir(parents=True)
        self.db = Path(self.tmp.name) / "index.sqlite"

    def write(self, relative: str, text: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def norm(self, relative="federal/lei.md", **overrides) -> Path:
        fields = {
            "titulo": "Norma sintética",
            "tipo": "Lei",
            "numero": '"1"',
            "fonte": "https://example.org/norma",
            **overrides,
        }
        header = "".join(f"{key}: {value}\n" for key, value in fields.items())
        return self.write(relative, f"---\n{header}---\n**Art. 1º** Proteção.\n")

    def test_crlf_checkout_gets_actionable_error(self):
        lf = b"---\nfonte: https://x\n---\nArt. 1\xc2\xba Texto.\n"
        path = self.root / "federal/lei.md"
        path.write_bytes(lf.replace(b"\n", b"\r\n"))
        with self.assertRaises(ValueError) as ctx:
            read_document(self.root, "federal/lei.md", "a" * 40, blob(lf))
        self.assertIn("autocrlf", str(ctx.exception))

    def test_bom_does_not_hide_frontmatter(self):
        raw = "\ufeff---\nfonte: https://example.org/x\n---\nArt. 1º Texto.".encode()
        path = self.root / "federal/lei.md"
        path.write_bytes(raw)
        doc = read_document(self.root, "federal/lei.md", "a" * 40, blob(raw))
        self.assertEqual(doc["source_url"], "https://example.org/x")

    def test_index_records_schema_and_counts(self):
        self.norm()
        result = build_index(self.root, self.db, "a" * 40)
        info = index_info(self.db)
        self.assertEqual(info["schema_version"], 3)
        self.assertEqual(info["documents"], 1)
        self.assertEqual(info["articles"], 1)
        self.assertEqual(info["commit"], "a" * 40)
        self.assertEqual(result["documents"], 1)
        db = sqlite3.connect(self.db)
        self.addCleanup(db.close)
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)

    def test_auxiliary_and_incomplete_documents_are_counted_as_excluded(self):
        self.norm()
        self.write("federal/candidatos/copia.md", "texto")
        self.write("federal/sem-metadados.md", "texto")
        self.write("README.md", "texto")
        result = build_index(self.root, self.db, "a" * 40)
        self.assertEqual(result["documents"], 1)
        self.assertEqual(result["excluded_documents"], 3)

    def test_allow_audit_includes_candidate_trees(self):
        self.norm()
        self.write(
            "federal/candidatos/copia.md",
            "---\ntitulo: Cópia\ntipo: Lei\nnumero: '9'\nfonte: https://x\n---\nArt. 1º Cópia.\n",
        )
        self.assertEqual(build_index(self.root, self.db, "a" * 40)["documents"], 1)
        self.assertEqual(
            build_index(self.root, self.db, "a" * 40, allow_audit=True)["documents"], 2
        )

    def test_progress_callback_receives_counts(self):
        self.norm()
        seen = []
        build_index(self.root, self.db, "a" * 40, progress=lambda done, **kw: seen.append(done))
        self.assertEqual(seen, [1])

    def test_entries_limit_the_index_and_ignore_non_markdown(self):
        self.norm()
        self.write("federal/anexo.pdf", "não é markdown")
        result = build_index(
            self.root,
            self.db,
            "a" * 40,
            entries=[("federal/lei.md", None), ("federal/anexo.pdf", None)],
        )
        self.assertEqual(result["documents"], 1)

    def test_entries_reject_hidden_modification(self):
        path = self.norm()
        raw = path.read_bytes()
        self.norm(relative="federal/lei.md", titulo="Alterada")
        with self.assertRaises(ValueError):
            build_index(self.root, self.db, "a" * 40, entries=[("federal/lei.md", blob(raw))])

    def test_non_normative_roots_are_not_indexed(self):
        self.write(
            "federal/lei.md",
            "---\ntitulo: Lei\ntipo: Lei\nnumero: '1'\nfonte: https://x\n---\nArt. 1º Texto.\n",
        )
        self.write(
            "outros/lei.md",
            "---\ntitulo: Fora\ntipo: Lei\nnumero: '1'\nfonte: https://x\n---\nArt. 1º Texto.\n",
        )
        self.assertEqual(build_index(self.root, self.db, "a" * 40)["documents"], 1)
        self.assertEqual([row["path"] for row in search(self.db, "Texto")], ["federal/lei.md"])


if __name__ == "__main__":
    unittest.main()
