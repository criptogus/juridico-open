import hashlib
import tempfile
import unittest
from pathlib import Path

from juridico_open.core import build_index, read_document, search, verify_reference


class CoreTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.root=Path(self.tmp.name)/'corpus';self.root.mkdir();(self.root/'federal').mkdir();self.db=Path(self.tmp.name)/'index.sqlite'
  (self.root/'federal/lei.md').write_text('---\ntitulo: Norma sintética\ntipo: Lei\nnumero: "1"\nfonte: https://example.org/norma\n---\nArt. 1º Proteção do trabalhador e sociedade.')
 def test_provenance(self):
  d=read_document(self.root,'federal/lei.md','a'*40)
  self.assertEqual(d['sha256'],hashlib.sha256((self.root/'federal/lei.md').read_bytes()).hexdigest())
  self.assertTrue(verify_reference(self.root,d));(self.root/'federal/lei.md').write_text('alterado');self.assertFalse(verify_reference(self.root,d))
 def test_missing_metadata(self):
  (self.root/'constituicao.md').write_text('# Constituição\nDireitos')
  self.assertIsNone(read_document(self.root,'constituicao.md','a'*40)['source_url'])
 def test_invalid_yaml(self):
  (self.root/'federal/bad.md').write_text('---\nx: [\n---\ntext')
  with self.assertRaises(ValueError): read_document(self.root,'federal/bad.md','a'*40)
 def test_unsafe_paths(self):
  (self.root/'link.md').symlink_to(self.root/'federal/lei.md')
  for n in ('../lei.md','link.md','/etc/passwd'):
   with self.assertRaises(ValueError): read_document(self.root,n,'a'*40)
 def test_search(self):
  build_index(self.root,self.db,'a'*40)
  self.assertEqual(len(search(self.db,'proteção')),1)
  self.assertEqual(search(self.db,'" OR *'),[])
  self.assertEqual(search(self.db,'inexistente'),[])
  with self.assertRaises(ValueError): search(self.db,'lei',0)
 def test_atomic_failure(self):
  build_index(self.root,self.db,'a'*40);before=self.db.read_bytes()
  (self.root/'federal/bad.md').write_text('---\nx: [\n---\ntext')
  with self.assertRaises(ValueError): build_index(self.root,self.db,'a'*40)
  self.assertEqual(self.db.read_bytes(),before)
 def test_wrong_revision(self):
  d=read_document(self.root,'federal/lei.md','a'*40)
  self.assertFalse(verify_reference(self.root,d,'b'*40))
if __name__=='__main__': unittest.main()
