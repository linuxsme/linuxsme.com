import math, threading, unittest, uuid
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
import cron_inventory as cron
import redact_demo as red
import growth_report as gr
import citation_gate as cg
import cidr_audit as ca
import conflict_register as cr
import cache_lab as cache
import health_probe as hp
import outcome_event as oe
import shutdown_lab as sd

class FixtureTests(unittest.TestCase):
    def test_cron_personal_repeated(self):
        r=cron.inventory('SHELL=/bin/sh\n0 1 * * * echo demo\n0 2 * * * echo demo\n# ignored\n')
        self.assertEqual(r['repeated_commands'],[[2,3]])
        self.assertEqual(r['skipped'][0]['reason'],'environment assignment')
    def test_cron_system(self):
        r=cron.inventory('0 1 * * * root echo demo',system=True)
        self.assertEqual(r['jobs'][0]['user'],'root')
        self.assertEqual(r['jobs'][0]['command'],'echo demo')
    def test_cron_shortcuts(self):
        self.assertEqual(cron.inventory('@daily echo demo')['jobs'][0]['schedule'],'@daily')
        self.assertEqual(cron.inventory('@daily root echo demo',system=True)['jobs'][0]['user'],'root')
    def test_cron_bad(self): self.assertEqual(len(cron.inventory('0 1 invalid')['skipped']),1)
    def test_redact_known(self):
        result=red.redact('Authorization: Bearer demo-secret\npassword=demo-pass\nTOKEN: demo-token')
        for secret in ('demo-secret','demo-pass','demo-token'):self.assertNotIn(secret,result)
        self.assertEqual(result.count('[REDACTED]'),3)
    def test_redact_harmless(self):self.assertEqual(red.redact('service timeout'),'service timeout')
    def test_redact_disclosed_blindspot(self):self.assertIn('missed-secret',red.redact('custom_value=missed-secret'))
    def base(self):
        a={'filesystem':'lab','time':'2026-12-01T00:00:00+00:00','used':100,'capacity':1000}
        return a,{**a,'time':'2026-12-02T00:00:00+00:00','used':200}
    def test_growth_math(self):
        a,b=self.base(); r=gr.growth(a,b)
        self.assertAlmostEqual(r['bytes_per_second'],100/86400)
        self.assertAlmostEqual(r['linear_days_to_full'],8)
    def test_growth_decrease(self):
        a,b=self.base(); b['used']=50
        self.assertIsNone(gr.growth(a,b)['linear_days_to_full'])
    def test_growth_bad(self):
        for key,val in [('filesystem','other'),('capacity',2000),('used',-1),('used',True),('time','2026-11-01T00:00:00+00:00'),('time','2026-12-02T00:00:00')]:
            a,b=self.base();b[key]=val
            with self.subTest(key=key,val=val),self.assertRaises(ValueError):gr.growth(a,b)
    def test_citation_valid(self):
        r=cg.validate_answer({'answer':'demo','citations':['a']},{'a'})
        self.assertTrue(r['review_required'])
    def test_citation_bad(self):
        fixtures=[{'answer':'demo','citations':['x']},{'answer':'demo','citations':['a','a']},{'answer':'demo','citations':[]},{'answer':'demo','citations':[1]},{'answer':'demo','citations':['a'],'action':'run'},{'answer':'x'*2001,'citations':['a']}]
        for fixture in fixtures:
            with self.subTest(fixture=fixture),self.assertRaises(ValueError):cg.validate_answer(fixture,{'a'})
    def test_cidr_valid_overlap(self):
        r=ca.audit_csv('cidr,owner\n192.0.2.0/24,a\n192.0.2.128/25,b\n2001:db8::/64,c\n')
        self.assertEqual(r['overlapping_lines'],[[2,3]])
        self.assertEqual(r['errors'],[])
    def test_cidr_reject_rows(self):
        r=ca.audit_csv('cidr,owner\n192.0.2.1/24,a\n192.0.2.0/24,\n')
        self.assertEqual(len(r['errors']),2)
    def test_cidr_headers(self):
        with self.assertRaises(ValueError):ca.audit_csv('network,owner\n192.0.2.0/24,a')
    def evidence(self):return [{'id':'a','scope':'lab','subject':'api','attribute':'port','value':'8000'},{'id':'b','scope':'lab','subject':'api','attribute':'port','value':'8080'}]
    def test_conflict(self):self.assertEqual(cr.conflict_register(self.evidence(),'lab',{'a','b'})[0]['evidence_ids'],['a','b'])
    def test_conflict_equal(self):
        rows=self.evidence();rows[1]['value']='8000'
        self.assertEqual(cr.conflict_register(rows,'lab',{'a','b'}),[])
    def test_conflict_scope(self):
        with self.assertRaises(ValueError):cr.conflict_register(self.evidence(),'prod',{'a','b'})
        with self.assertRaises(ValueError):cr.conflict_register(self.evidence(),'lab',{'a'})
    def test_event_valid(self):self.assertEqual(set(oe.event(str(uuid.uuid4()),'local-demo','responded',12.5)),{'request_id','model_label','status','duration_ms'})
    def test_event_bad(self):
        for label,status,duration in [('unknown','responded',1),('local-demo','unknown',1),('local-demo','timeout',-1),('local-demo','timeout',math.inf),('local-demo','timeout',True)]:
            with self.subTest(label=label,status=status,duration=duration),self.assertRaises(ValueError):oe.event(str(uuid.uuid4()),label,status,duration)
        with self.assertRaises(ValueError):oe.event('not-uuid','local-demo','timeout',1)
    def test_stop_flag(self):
        sd.stop_requested=False;sd.request_stop(None,None)
        self.assertTrue(sd.stop_requested)
    def test_target_refused(self):
        with self.assertRaises(ValueError):hp.probe('https://example.invalid/',set())

class LoopbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=HTTPServer(('127.0.0.1',0),cache.Handler)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.url=f'http://127.0.0.1:{cls.server.server_port}/'
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.thread.join();cls.server.server_close()
    def test_initial_200(self):
        from urllib.request import urlopen
        with urlopen(self.url) as r:
            self.assertEqual(r.status,200);self.assertEqual(r.read(),cache.BODY)
            self.assertEqual(r.headers['ETag'],cache.ETAG)
            self.assertEqual(r.headers['Cache-Control'],'no-cache')
    def test_matching_304(self):
        from urllib.request import urlopen, Request
        from urllib.error import HTTPError
        with self.assertRaises(HTTPError) as caught:urlopen(Request(self.url,headers={'If-None-Match':cache.ETAG}))
        self.assertEqual(caught.exception.code,304);self.assertEqual(caught.exception.read(),b'');caught.exception.close()
    def test_mismatch_200(self):
        from urllib.request import urlopen, Request
        with urlopen(Request(self.url,headers={'If-None-Match':'"other"'})) as r:self.assertEqual(r.status,200)
    def test_unknown_404(self):self.assertEqual(hp.probe(self.url+'missing',{self.url+'missing'})['status'],404)
    def test_health_200(self):self.assertEqual(hp.probe(self.url,{self.url})['outcome'],'http-200')
    def test_redirect_refused(self):
        class Redirect(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(302);self.send_header('Location','http://127.0.0.1:1/');self.end_headers()
            def log_message(self,*args):pass
        server=HTTPServer(('127.0.0.1',0),Redirect)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        url=f'http://127.0.0.1:{server.server_port}/'
        try:self.assertEqual(hp.probe(url,{url})['status'],302)
        finally:server.shutdown();thread.join();server.server_close()

if __name__=='__main__':unittest.main(verbosity=2)
