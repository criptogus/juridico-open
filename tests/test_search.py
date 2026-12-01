import tempfile
import unittest
from pathlib import Path

from juridico_open.core import build_index, get_article, search


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "corpus"
        (self.root / "federal").mkdir(parents=True)
        self.db = Path(self.tmp.name) / "index.sqlite"
        (self.root / "federal/lei1.md").write_text(
            "---\n"
            "titulo: Lei 1\n"
            "tipo: Lei Ordinária\n"
            'numero: "1"\n'
            "uf: SP\n"
            'ano: "2002"\n'
            "versao_texto: compilada (texto vigente)\n"
            "revogada: false\n"
            "fonte: https://example.org/lei1\n"
            "---\n"
            "**Art. 1º** Proteção do trabalhador.\n"
            "**Art. 2º** Jornada de oito horas.\n"
        )
        (self.root / "federal/dec2.md").write_text(
            "---\n"
            "titulo: Decreto 2\n"
            "tipo: Decreto\n"
            'numero: "2"\n'
            'ano: "1999"\n'
            "versao_texto: original\n"
            "revogada: true\n"
            "fonte: https://example.org/dec2\n"
            "---\n"
            "**Art. 1º** Proteção aduaneira.\n"
        )
        (self.root / "federal/misto.md").write_text(
            "---\n"
            "titulo: Norma mista\n"
            "tipo: Lei\n"
            'numero: "4"\n'
            "fonte: https://example.org/misto\n"
            "---\n"
            "**Art. 1º** Ver Art. 2º adiante.\n"
        )
        (self.root / "federal/aviso.md").write_text(
            "---\n"
            "titulo: Aviso\n"
            "tipo: Aviso\n"
            'numero: "3"\n'
            "fonte: https://example.org/aviso\n"
            "---\n"
            "# Aviso\n\n"
            "Ementa exclusiva sem dispositivos.\n"
        )
        self.result = build_index(self.root, self.db, "a" * 40)

    def test_build_reports_articles_and_documents(self):
        self.assertEqual(self.result["documents"], 4)
        self.assertEqual(self.result["articles"], 5)
        self.assertEqual(self.result["schema_version"], 3)

    def test_results_point_to_the_article_and_line(self):
        results = search(self.db, "proteção")
        self.assertEqual(len(results), 2)
        by_path = {result["path"]: result for result in results}
        lei = by_path["federal/lei1.md"]
        self.assertEqual(lei["article_number"], "1")
        lines = (self.root / "federal/lei1.md").read_text().splitlines()
        self.assertTrue(lines[lei["line_start"] - 1].startswith("**Art. 1º**"))
        self.assertEqual(lei["line_end"], lei["line_start"])
        self.assertIn("[Proteção]", lei["snippet"])
        self.assertEqual(lei["source_url"], "https://example.org/lei1")

    def test_second_article_has_its_own_line(self):
        (result,) = search(self.db, "jornada")
        self.assertEqual(result["article_number"], "2")
        self.assertEqual(result["line_end"] - result["line_start"], 0)

    def test_metadata_filters(self):
        self.assertEqual(
            [r["path"] for r in search(self.db, "proteção", filters={"tipo": "Decreto"})],
            ["federal/dec2.md"],
        )
        self.assertEqual(
            [r["path"] for r in search(self.db, "proteção", filters={"uf": "SP"})],
            ["federal/lei1.md"],
        )
        self.assertEqual(
            [r["path"] for r in search(self.db, "proteção", filters={"ano": "2002"})],
            ["federal/lei1.md"],
        )
        self.assertEqual(
            [r["path"] for r in search(self.db, "proteção", filters={"versao": "original"})],
            ["federal/dec2.md"],
        )

    def test_revoked_filter_only_excludes_flagged_documents(self):
        results = search(self.db, "proteção", filters={"excluir_revogadas": True})
        self.assertEqual([r["path"] for r in results], ["federal/lei1.md"])

    def test_article_reference_query_prioritizes_the_article(self):
        results = search(self.db, "Art. 2º")
        self.assertEqual(results[0]["path"], "federal/lei1.md")
        self.assertEqual(results[0]["article_number"], "2")
        self.assertEqual(
            [row["article_number"] for row in search(self.db, "Art. 1º")][:3],
            ["1", "1", "1"],
        )

    def test_preamble_stays_searchable_without_article_number(self):
        (result,) = search(self.db, "exclusiva")
        self.assertEqual(result["path"], "federal/aviso.md")
        self.assertIsNone(result["article_number"])
        self.assertIn("[exclusiva]", result["snippet"])

    def test_limit_and_offset_are_checked(self):
        with self.assertRaises(ValueError):
            search(self.db, "lei", 0)
        with self.assertRaises(ValueError):
            search(self.db, "lei", 10, offset=-1)

    def test_literal_operators_are_not_interpreted(self):
        self.assertEqual(search(self.db, '" OR *'), [])
        self.assertEqual(search(self.db, "inexistente"), [])

    def test_get_article_returns_every_occurrence(self):
        rows = get_article(self.db, "federal/lei1.md", "1")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["line_start"], 11)
        self.assertIn("Proteção do trabalhador", rows[0]["article_text"])
        self.assertEqual(get_article(self.db, "federal/lei1.md", "999"), [])
        self.assertEqual(get_article(self.db, "missing.md", "1"), [])
        with self.assertRaises(ValueError):
            get_article(self.db, "federal/lei1.md", "1 OR 2")


if __name__ == "__main__":
    unittest.main()
