import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from kos.store import Store, atom, KosError

class KernelTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.st=Store(self.tmp.name)
    def add(self,id,kind='claim',**kw):
        a=atom(id,kind,id,'A contextual statement',author='test',**kw)
        return self.st.put(a,expected_revision=0)
    def cli(self,*args):
        return subprocess.run([sys.executable,'-m','kos','--root',self.tmp.name,*args],capture_output=True,text=True)
    def work(self,id='W',links=()):
        return self.add(id,'work',links=links,work={'state':'ready','priority':1,'acceptance':['Test passes']})
    def test_revision_and_conflict(self):
        self.add('A'); self.st.revise('A',{'body':'updated'},expected_revision=1,author='test')
        self.assertEqual(self.st.get('A',1)['body'],'A contextual statement')
        with self.assertRaises(KosError): self.st.revise('A',{'body':'lost update'},expected_revision=1,author='test')
        self.assertEqual(self.st.validate(),{'atoms':1,'revisions':2})
    def test_graph_pinned_and_reverse(self):
        self.add('A'); self.add('B',links=[{'type':'contradicts','target':'A','revision':1}]); self.st.revise('A',{'body':'new'},expected_revision=1,author='test')
        self.assertEqual(self.st.context('B')['nodes'][1]['atom']['revision'],1)
        self.add('C',links=[{'type':'supports','target':'A'}]); self.assertIn('C',[n['atom']['id'] for n in self.st.context('A')['nodes']])
    def test_bad_links_and_path(self):
        with self.assertRaises(KosError): self.add('B',links=[{'type':'supports','target':'missing'}])
        with self.assertRaises(KosError): self.add('../x')
        with self.assertRaises(KosError): self.add('X',status='verified')
    def test_search_and_limit(self):
        self.add('A',tags=['Semantic']); self.add('B')
        self.assertEqual([x['id'] for x in self.st.search('SEMANTIC')],['A'])
        self.assertEqual(len(self.st.search('',limit=1)),1)
    def test_dependency(self):
        self.work('W1'); self.work('W2',[{'type':'depends_on','target':'W1'}])
        self.assertEqual(self.cli('start','W2','--expect','1','--author','test').returncode,2)
    def test_work_evidence_loop(self):
        self.work(); self.assertEqual(self.cli('start','W','--expect','1','--author','test').returncode,0)
        failed=self.cli('verify','--author','test','W','--',sys.executable,'-c','raise SystemExit(7)')
        self.assertEqual(failed.returncode,1); f=json.loads(failed.stdout)
        self.assertEqual(f['context']['verification']['exit_code'],7)
        finish=lambda e: self.cli('finish','W','--expect','2','--author','test','--evidence',e,'--review','test review','--feedback','test feedback')
        self.assertEqual(finish(f['id']).returncode,2)
        passed=self.cli('verify','--author','test','W','--',sys.executable,'-c','print("ok")')
        self.assertEqual(passed.returncode,0,passed.stderr); e=json.loads(passed.stdout)
        self.assertEqual(finish(e['id']).returncode,0)
        self.assertEqual(self.st.backlog(),[]); self.assertEqual(self.st.validate()['atoms'],3)
    def test_stale_evidence(self):
        self.work(); self.cli('start','W','--expect','1','--author','test')
        e=json.loads(self.cli('verify','--author','test','W','--',sys.executable,'-c','pass').stdout)
        self.cli('block','W','--expect','2','--author','test','--reason','changed'); self.cli('start','W','--expect','3','--author','test')
        self.assertEqual(self.cli('finish','W','--expect','4','--author','test','--evidence',e['id'],'--review','r','--feedback','f').returncode,2)
    def test_no_direct_completion(self):
        self.work(); a=self.st.get('W'); w={**a['work'],'state':'done','owner':'test','review':'r','feedback':'f'}
        with self.assertRaises(KosError): self.st.revise('W',{'work':w},expected_revision=1,author='test')
    def test_context_limit_cycle(self):
        self.add('A'); self.add('B',links=[{'type':'relates_to','target':'A'}]); self.st.revise('A',{'links':[{'type':'relates_to','target':'B'}]},expected_revision=1,author='test')
        self.assertEqual(len(self.st.context('A',4)['nodes']),2)
        self.assertTrue(self.st.context('A',4,1)['truncated'])

if __name__=='__main__': unittest.main()
