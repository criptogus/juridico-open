import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from juridico_open.cli import main


class GitProvenanceTests(unittest.TestCase):
 def test_ignored_and_hidden_modification(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td)/'repo';root.mkdir();db=Path(td)/'index.sqlite'
   def git(*args): return subprocess.check_output(['git','-C',str(root),*args],text=True,stderr=subprocess.DEVNULL).strip()
   git('init','-b','main');git('config','user.name','Test');git('config','user.email','test@example.org')
   (root/'.gitignore').write_text('private.md\n');(root/'constituicao.md').write_text('Official text')
   git('add','.');git('commit','-m','first');(root/'private.md').write_text('secret contaminant')
   with patch('sys.argv',['juridico-open','index','--corpus',str(root),'--output',str(db)]): self.assertEqual(main(),0)
   from juridico_open.core import search
   self.assertEqual(search(db,'contaminant'),[])
   git('update-index','--assume-unchanged','constituicao.md');(root/'constituicao.md').write_text('forged official text')
   with patch('sys.argv',['juridico-open','index','--corpus',str(root),'--output',str(db)]):
    with self.assertRaises(SystemExit) as error: main()
   self.assertEqual(error.exception.code,2)
 def test_missing_index_exit_code(self):
  with tempfile.TemporaryDirectory() as td:
   with patch('sys.argv',['juridico-open','search','--index',str(Path(td)/'missing'),'--query','lei']):
    with self.assertRaises(SystemExit) as error: main()
   self.assertEqual(error.exception.code,2)
