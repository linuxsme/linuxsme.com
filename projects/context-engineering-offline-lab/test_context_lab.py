import copy,unittest
from datetime import timedelta
import context_lab as c
class LabTests(unittest.TestCase):
 def setUp(self):self.rows=c.fixtures();self.allowed=c.eligible(self.rows,'lab-a','ubuntu-24.04');self.principal=dict(tenant='lab-a',platform='ubuntu-24.04')
 def test_correct_hit(self):self.assertEqual(c.search(self.allowed,'ssh timeout')[0]['id'],'ssh-check')
 def test_empty(self):self.assertEqual(c.search(self.allowed,''),[])
 def test_unknown(self):self.assertEqual(c.search(self.allowed,'quasar'),[])
 def test_literal_operator(self):self.assertIsInstance(c.search(self.allowed,'ssh" OR NOT *'),list)
 def test_tenant(self):self.assertNotIn('ssh-other',[r['id'] for r in self.allowed])
 def test_platform(self):self.assertNotIn('ssh-rocky',[r['id'] for r in self.allowed])
 def test_stale(self):self.assertNotIn('ssh-old',[r['id'] for r in self.allowed])
 def test_future(self):self.assertEqual(c.eligible([c.doc('f','SSH',updated='2027-01-01')],'lab-a','ubuntu-24.04'),[])
 def test_hash(self):
  self.rows[0]['text']+='tamper'
  with self.assertRaises(ValueError):c.validate(self.rows)
 def test_duplicate(self):
  with self.assertRaises(ValueError):c.validate(self.rows+[self.rows[0]])
 def test_bool_k(self):
  with self.assertRaises(ValueError):c.search(self.allowed,'ssh',True)
 def test_query_length(self):
  with self.assertRaises(ValueError):c.tokens('x'*501)
 def test_dependency(self):self.assertEqual([r['id'] for r in c.close_dependencies(c.search(self.allowed,'timeout',1),self.allowed)],['ssh-pre','ssh-check'])
 def test_missing_dependency(self):
  hits=c.search(self.allowed,'timeout',1)
  with self.assertRaises(ValueError):c.close_dependencies(hits,hits)
 def test_cycle(self):
  rows=copy.deepcopy(self.allowed);rows[0]['needs']=['ssh-check']
  with self.assertRaises(ValueError):c.close_dependencies([rows[1]],rows)
 def test_dependency_budget(self):
  with self.assertRaises(ValueError):c.close_dependencies([self.allowed[1]],self.allowed,1)
 def test_rerank_stable(self):
  hits=c.search(self.allowed,'ssh timeout');self.assertEqual(c.rerank(hits,'ssh timeout'),c.rerank(list(reversed(hits)),'ssh timeout'))
 def test_memory_approval(self):
  with self.assertRaises(ValueError):c.Memory().write('k','a','v',approved=False)
 def test_memory_tenant(self):
  m=c.Memory();m.write('k','a','v',approved=True);self.assertEqual(m.read('b'),[])
 def test_memory_revision(self):
  m=c.Memory();m.write('k','a','v',approved=True);self.assertEqual(m.write('k','a','new',approved=True)['revision'],2);self.assertEqual(m.read('a')[0]['value'],'new')
 def test_memory_expiry(self):
  m=c.Memory();m.write('k','a','v',approved=True,ttl=1);self.assertEqual(m.read('a',c.NOW+timedelta(days=1)),[])
 def test_memory_delete(self):
  m=c.Memory();m.write('k','a','v',approved=True);self.assertTrue(m.delete('a','k',approved=True));self.assertEqual(m.read('a'),[]);self.assertNotIn('value',m.audit[-1])
 def test_delete_approval(self):
  with self.assertRaises(ValueError):c.Memory().delete('a','k',approved=False)
 def test_memory_instruction(self):
  with self.assertRaises(ValueError):c.Memory().write('k','a','v',approved=True,kind='instruction')
 def test_checkpoint(self):
  e=c.events_fixture();s=c.checkpoint(e[:2],2,'lab-a',[2],'prose');self.assertEqual(c.resume(s,e,'lab-a')['recent'][0]['seq'],3)
 def test_checkpoint_user(self):
  with self.assertRaises(ValueError):c.checkpoint(c.events_fixture(),3,'lab-a',[1],'x')
 def test_checkpoint_stale(self):
  with self.assertRaises(ValueError):c.checkpoint(c.events_fixture(),2,'lab-a',[2],'x')
 def test_resume_tamper(self):
  e=c.events_fixture();s=c.checkpoint(e[:2],2,'lab-a',[2],'x');e[0]['text']='changed'
  with self.assertRaises(ValueError):c.resume(s,e,'lab-a')
 def test_fact_tamper(self):
  e=c.events_fixture();s=c.checkpoint(e[:2],2,'lab-a',[2],'x');s['facts'][0]['text']='changed'
  with self.assertRaises(ValueError):c.resume(s,e,'lab-a')
 def test_resume_tenant(self):
  e=c.events_fixture();s=c.checkpoint(e[:2],2,'lab-a',[2],'x')
  with self.assertRaises(ValueError):c.resume(s,e,'lab-b')
 def test_tool_tenant_arg(self):
  with self.assertRaises(ValueError):c.dispatch('runbook_search',{'query':'ssh','tenant':'lab-b'},principal=self.principal,rows=self.rows)
 def test_tool_bool(self):
  with self.assertRaises(ValueError):c.dispatch('runbook_search',{'query':'ssh','k':True},principal=self.principal,rows=self.rows)
 def test_tool_unknown(self):
  with self.assertRaises(ValueError):c.dispatch('restart',{'query':'ssh'},principal=self.principal,rows=self.rows)
 def test_tool_principal(self):
  with self.assertRaises(ValueError):c.dispatch('runbook_search',{'query':'ssh'},principal={'tenant':'lab-b'},rows=self.rows)
 def test_packet_budget(self):self.assertEqual(c.packet('ssh',self.rows,max_chars=1)['decision'],'abstain:budget')
 def test_packet_unknown(self):self.assertEqual(c.quote_answer(c.packet('quasar',self.rows))['citations'],[])
 def test_quotes(self):
  p=c.packet('ssh timeout',self.rows);r=c.quote_answer(p);self.assertEqual(len(r['citations']),len(p['evidence']))
  for x in p['evidence']:self.assertIn(x['text'],r['answer'])
 def test_metrics(self):
  m=c.metrics(['wrong','right'],{'right'},2);self.assertEqual(m['precision_at_k'],.5);self.assertEqual(m['recall_at_k'],1);self.assertEqual(m['mrr_at_k'],.5)
 def test_metric_duplicates(self):
  with self.assertRaises(ValueError):c.metrics(['a','a'],{'a'})
 def test_demos(self):
  for part in range(7,14):self.assertIsInstance(c.demo(part),dict)
if __name__=='__main__':unittest.main(verbosity=2)
