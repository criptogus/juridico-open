import tempfile
import unittest
from pathlib import Path

from juridico_open.core import build_index, get_article, verify_reference


class ArticleTests(unittest.TestCase):
 def test_exact_number_duplicates_and_integrity(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);db=root/'index.sqlite'
   text='# Constituição\n\n**Art. 1º** Primeiro.\nI - Item.\n\n**Art. 10.** Décimo.\n\nArt. 1º-A. Acrescentado.\n\n## ADCT\nArt. 1º Transitório.\n'
   (root/'constituicao.md').write_text(text)
   build_index(root,db,'a'*40)
   rows=get_article(db,'constituicao.md','1')
   self.assertEqual(len(rows),2)
   self.assertEqual(rows[0]['article_number'],'1')
   self.assertIn('I - Item.',rows[0]['article_text'])
   self.assertNotIn('Décimo',rows[0]['article_text'])
   self.assertEqual(rows[0]['line_start'],3)
   self.assertEqual(rows[1]['section'],'ADCT')
   self.assertTrue(verify_reference(root,rows[0]))
   forged=dict(rows[0],article_text='Inventado')
   self.assertFalse(verify_reference(root,forged))
   self.assertEqual(len(get_article(db,'constituicao.md','1-A')),1)
   self.assertEqual(get_article(db,'constituicao.md','999'),[])
   self.assertEqual(get_article(db,'missing.md','1'),[])
   with self.assertRaises(ValueError):get_article(db,'constituicao.md','1 OR 10')

 def test_frontmatter_is_not_article_text(self):
  from juridico_open.articles import extract_articles
  text='---\nementa: |\n  Art. 9999 Não é dispositivo.\n---\n# Norma\nArt. 1º Texto normativo.\n'
  rows=extract_articles(text)
  self.assertEqual([row['article_number'] for row in rows],['1'])
  self.assertEqual(rows[0]['line_start'],6)

 def test_thousands_are_not_article_one(self):
  from juridico_open.articles import extract_articles, normalize_number
  rows=extract_articles('Art. 1.001. Texto mil e um.\nArt. 10.001-A. Acrescentado.\nArt. 1.10. Formato desconhecido.')
  self.assertEqual([r['article_number'] for r in rows],['1001','10001-A'])
  self.assertEqual(normalize_number('1.001'),'1001')
  with self.assertRaises(ValueError):normalize_number('1.10')
