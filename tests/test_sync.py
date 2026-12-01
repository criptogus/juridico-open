import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

spec=importlib.util.spec_from_file_location('sync',Path(__file__).resolve().parents[1]/'scripts/sync_upstream.py')
sync=importlib.util.module_from_spec(spec);spec.loader.exec_module(sync)
class SyncTests(unittest.TestCase):
 def test_changes_and_divergence(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)
   def git(*args): return subprocess.check_output(['git','-C',td,*args],text=True,stderr=subprocess.DEVNULL).strip()
   git('init','-b','main');git('config','user.name','Test');git('config','user.email','test@example.org')
   (p/'a.md').write_text('a');git('add','.');git('commit','-m','first');old=git('rev-parse','HEAD')
   self.assertEqual(sync.plan_update(p,old,old),{})
   (p/'a.md').unlink();(p/'b.md').write_text('b');git('add','-A');git('commit','-m','next');new=git('rev-parse','HEAD')
   self.assertEqual(sync.plan_update(p,old,new)['changes'],{'added':1,'modified':0,'deleted':1})
   with self.assertRaises(subprocess.CalledProcessError): sync.plan_update(p,new,old)
 def test_missing_repository(self):
  with tempfile.TemporaryDirectory() as td:
   with self.assertRaises(subprocess.CalledProcessError): sync.plan_update(Path(td),'a'*40,'b'*40)
