import json
from pathlib import Path
import tempfile
import unittest
import logger
SID='11111111-1111-1111-1111-111111111111'
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=Path(__file__).parent,prefix='test-fixture-')
        self.root=Path(self.temp.name); self.source=self.root/'sessions'; self.source.mkdir()
        self.out=self.root/'archive'; self.file=self.source/'rollout.jsonl'
        self.config={'source_roots':[str(self.source)],'output_root':str(self.out)}
        self.add([{'timestamp':'2026-12-16T18:29:59Z','type':'session_meta','payload':{'id':SID,'source':'vscode','originator':'codex_vscode'}}])
    def tearDown(self): self.temp.cleanup()
    def add(self,records):
        with self.file.open('a',encoding='utf-8',newline='\n') as f:
            for r in records: f.write(json.dumps(r,ensure_ascii=False)+'\n')
    def event(self,kind,text,time='2026-12-16T18:29:59Z',phase=None):
        return {'timestamp':time,'type':'event_msg','payload':{'type':kind,'message':text,'phase':phase}}
    def records(self):
        return [json.loads(l) for p in (self.out/'originals').glob('*.jsonl') for l in p.read_text(encoding='utf-8').splitlines()]
    def test_exact_duplicates_midnight_incremental_mirror(self):
        text="  original  \r\nprint('తెలుగు 😀')\n\n"
        self.add([self.event('user_message',text),self.event('user_message',text),self.event('agent_message','Reply\n```py\nx=1\n```','2026-12-16T18:30:01Z','final_answer')])
        self.config['mirror_root']=str(self.root/'mirror'); a,code=logger.run(self.config)
        self.assertEqual(code,0); self.assertEqual(a['messages'],3)
        self.assertEqual(self.records()[0]['text_parts'][0],text); self.assertEqual(self.records()[1]['text_parts'][0],text)
        self.assertEqual(self.records()[2]['date_ist'],'2026-12-17')
        b,code=logger.run(self.config); self.assertEqual(b['messages'],3)
        self.assertEqual((self.root/'mirror'/'all-conversations.txt').read_bytes(),(self.out/'all-conversations.txt').read_bytes())
        self.add([self.event('agent_message','Next',phase='commentary')]); c,code=logger.run(self.config); self.assertEqual(c['messages'],4)
    def test_private_system_reasoning_subagent_excluded(self):
        self.add([{'timestamp':'2026-12-16T00:00:00Z','type':'response_item','payload':{'type':'message','role':'developer','content':[{'type':'input_text','text':'SECRET_INTERNAL'}]}},
                  {'timestamp':'2026-12-16T00:00:00Z','type':'response_item','payload':{'type':'reasoning','summary':'SECRET_REASONING'}},
                  self.event('agent_message','SECRET_ANALYSIS',phase='analysis'),self.event('user_message','Keep')])
        child=self.source/'child.jsonl'
        child.write_text(json.dumps({'type':'session_meta','payload':{'id':SID,'source':{'subagent':{'other':'guardian'}}}})+'\n'+json.dumps(self.event('user_message','SECRET_CHILD'))+'\n',encoding='utf-8')
        s,code=logger.run(self.config); self.assertEqual(code,0); self.assertEqual(s['messages'],1)
        self.assertEqual(s['ignored_non_vscode_or_subagent_sessions'],1); self.assertNotIn('SECRET_',(self.out/'all-conversations.txt').read_text())
    def test_legacy_event_over_response_replay_and_tool_record(self):
        text='Exact legacy reply  \n'
        self.add([{'timestamp':'2026-12-16T00:00:00Z','type':'response_item','payload':{'type':'message','role':'assistant','phase':'final_answer','content':[{'type':'output_text','text':'Replay'}]}},
                  {'timestamp':'2026-12-16T00:00:01Z','type':'event_msg','payload':{'type':'item_completed','item':{'type':'AgentMessage','id':'stable','phase':'final_answer','content':[{'type':'text','text':text}]}}},
                  {'timestamp':'2026-12-16T00:00:02Z','type':'response_item','payload':{'type':'function_call','name':'run','arguments':'DO_NOT_EXECUTE'}}])
        s,code=logger.run(self.config); self.assertEqual(code,0); self.assertEqual(s['messages'],1)
        self.assertEqual(self.records()[0]['text_parts'],[text]); self.assertEqual(s['actions'],1)
        self.assertNotIn('Replay',(self.out/'all-conversations.txt').read_text())
    def test_partial_line_retried(self):
        raw=json.dumps(self.event('user_message','Deferred')).encode('utf-8')
        with self.file.open('ab') as f:f.write(raw[:40])
        s,code=logger.run(self.config);self.assertEqual(s['messages'],0)
        with self.file.open('ab') as f:f.write(raw[40:]+b'\n')
        s,code=logger.run(self.config);self.assertEqual(code,0);self.assertEqual(s['messages'],1)
    def test_truncation_keeps_archived_text(self):
        self.add([self.event('user_message','Keep saved')]);logger.run(self.config)
        self.file.write_bytes(b'{"type":"session_meta"}\n')
        s,code=logger.run(self.config);self.assertEqual(code,2);self.assertEqual(s['messages'],1);self.assertTrue(s['warnings'])
    def test_fallback_warns_and_missing_source_retained(self):
        self.add([{'timestamp':'2026-12-16T00:00:00Z','type':'response_item','payload':{'type':'message','role':'assistant','phase':'final_answer','content':[{'type':'output_text','text':'Fallback'}]}}])
        s,code=logger.run(self.config);self.assertEqual(code,2);self.assertEqual(s['messages'],1)
        self.assertTrue(any(w['code']=='response_only_session_fallback' for w in s['warnings']))
        self.file.rename(self.file.with_suffix('.removed'));s,code=logger.run(self.config)
        self.assertEqual(s['messages'],1);self.assertTrue(any(w['code']=='previous_source_missing' for w in s['warnings']))
    def test_mirror_offline_keeps_local(self):
        block=self.root/'not-directory';block.write_text('fixture');self.config['mirror_root']=str(block)
        self.add([self.event('user_message','Local archive')]);s,code=logger.run(self.config)
        self.assertEqual(code,2);self.assertEqual(s['mirror']['status'],'failed_local_archive_retained')
        self.assertIn('Local archive',(self.out/'all-conversations.txt').read_text())
if __name__=='__main__':unittest.main(verbosity=2)
