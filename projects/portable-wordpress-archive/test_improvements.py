"""Offline tests for growth, stale/failure reporting, retention and 599 items."""
import datetime as dt
import json
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import patch
import archive_common as common
import archive_monitor as monitor

NOW=dt.datetime(2026,12,16,22,0,tzinfo=common.IST)

def snapshot(root, bid='2026-12-16-165418-58b27a', when=NOW-dt.timedelta(hours=5), posts=100):
    folder=root/'builds'/bid
    site=folder/'site';site.mkdir(parents=True)
    (site/'index.html').write_text('<h1>Safe archive</h1>',encoding='utf-8')
    (site/'file-manifest.json').write_text(json.dumps([{'path':'index.html','bytes':21}]))
    z=folder/('linuxsme-static-'+bid+'.zip');z.write_bytes(b'fixture')
    value=dict(status='success',build_id=bid,created_ist=when.isoformat(),site=str(site),counts={'posts':{'total':posts},'pages':{'total':9},'categories':{'total':6}},zip=dict(path=str(z),bytes=z.stat().st_size,sha256='0'*64))
    common.save_json(folder/'result.json',value)
    return value

class Improvements(unittest.TestCase):
    def setUp(self):
        disk=patch.object(monitor.shutil,'disk_usage',return_value=type('Disk',(),{'free':16*monitor.GIB})())
        disk.start();self.addCleanup(disk.stop)
    def test_599_posts_and_pages_no_truncation(self):
        for kind in ('posts','pages'):
            calls=[]
            def api(endpoint):
                q=urllib.parse.parse_qs(urllib.parse.urlsplit(endpoint).query)
                page=int(q['page'][0]);calls.append(page)
                return ([{'id':i} for i in range((page-1)*100+1,min(page*100,599)+1)],{'X-WP-Total':'599','X-WP-TotalPages':'6'})
            with patch.object(common,'api_json',side_effect=api):rows,meta=common.enumerate_api(kind)
            self.assertEqual([r['id'] for r in rows],list(range(1,600)))
            self.assertEqual(calls,list(range(1,7)))
    def test_repeated_navigation_resolves_each_target_once(self):
        import archive_verify as verify
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/'index.html').write_text('<h1 id="top">Home</h1>')
            for n in range(25):
                (root/f'page{n}.html').write_text('<a href="index.html#top">Home</a>'*20)
            with patch.object(verify,'within',wraps=verify.within) as bounded:
                r=verify.validate(root)
            self.assertTrue(r['passed'])
            self.assertEqual(r['local_references_checked'],500)
            self.assertEqual(r['unique_local_targets_checked'],1)
            self.assertEqual(bounded.call_count,0)
    def test_cached_validation_still_refuses_parent_escape(self):
        from archive_verify import validate
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'site';root.mkdir()
            (root/'index.html').write_text('<a href="../outside.html">Escape</a>')
            with self.assertRaisesRegex(ValueError,'outside intended'):validate(root)
    def test_reparse_point_refused_before_cached_resolution(self):
        import archive_verify as verify
        class Entry:
            name='unsafe-junction'
            def stat(self,follow_symlinks=False):return type('Info',(),{'st_file_attributes':0x400})()
            def is_symlink(self):return False
        class Scan:
            def __enter__(self):return iter([Entry()])
            def __exit__(self,*args):return False
        with patch.object(verify.os,'scandir',return_value=Scan()):
            with self.assertRaisesRegex(ValueError,'reparse point'):verify.regular_site_files(Path('.'))
    def test_read_only_validation_does_not_modify_snapshot(self):
        from archive_verify import validate
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'index.html').write_text('<h1>Offline</h1>')
            before={p.name:p.read_bytes() for p in root.iterdir()}
            self.assertTrue(validate(root,write_report=False)['passed'])
            self.assertEqual(before,{p.name:p.read_bytes() for p in root.iterdir()})
    def test_small_copy_closes_source_before_destination(self):
        from contextlib import contextmanager
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'source';target=Path(d)/'target';source.write_bytes(b'COPY'*100)
            original=Path.open;state={'source_active':False,'destination_seen':False}
            @contextmanager
            def guarded(path,*args,**kwargs):
                is_source=path==source
                if '.copy-' in path.name:
                    self.assertFalse(state['source_active']);state['destination_seen']=True
                if is_source:state['source_active']=True
                try:
                    with original(path,*args,**kwargs) as stream:yield stream
                finally:
                    if is_source:state['source_active']=False
            with patch.object(Path,'open',guarded):common.copy_file(source,target)
            self.assertTrue(state['destination_seen']);self.assertEqual(source.read_bytes(),target.read_bytes())
    def test_copy_input_size_mismatch_keeps_destination(self):
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'source';target=Path(d)/'target';source.write_bytes(b'NEW');target.write_bytes(b'OLD')
            original=Path.stat
            def fake(path,*args,**kwargs):
                if path==source:return type('Info',(),{'st_size':4})()
                return original(path,*args,**kwargs)
            with patch.object(Path,'stat',fake):
                with self.assertRaisesRegex(ValueError,'Source changed'):common.copy_file(source,target)
            self.assertEqual(target.read_bytes(),b'OLD')
    def test_large_copy_spools_and_preserves_exact_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'source';target=Path(d)/'target';source.write_bytes(b'EXACT BYTES'*100)
            stages=[];original=common.tempfile.SpooledTemporaryFile
            def staged(*args,**kwargs):
                item=original(*args,**kwargs);stages.append(item);return item
            with patch.object(common,'COPY_MEMORY_LIMIT',8),patch.object(common.tempfile,'SpooledTemporaryFile',side_effect=staged):common.copy_file(source,target)
            self.assertTrue(stages[0]._rolled);self.assertTrue(stages[0].closed)
            self.assertEqual(source.read_bytes(),target.read_bytes())
    def test_weekly_boundary(self):
        sunday=dt.datetime(2026,12,20,9,0,tzinfo=common.IST)
        self.assertEqual(monitor.sunday_due(sunday),sunday)
        self.assertEqual(monitor.sunday_due(sunday-dt.timedelta(seconds=1)),sunday-dt.timedelta(days=7))
    def test_health_healthy(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);v=snapshot(root);common.save_json(root/'latest-success.json',v)
            r=monitor.collect_health({'output_root':d},NOW)
            self.assertEqual(r['state'],'healthy')
            self.assertFalse(r['retention']['deletion_enabled'])
    def test_grace_then_overdue(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);common.save_json(root/'latest-success.json',snapshot(root))
            cfg={'output_root':d};start=dt.datetime(2026,12,20,10,0,tzinfo=common.IST)
            self.assertEqual(monitor.collect_health(cfg,start)['state'],'due')
            self.assertIn('stale_snapshot',[x['code'] for x in monitor.collect_health(cfg,start+dt.timedelta(days=1))['alerts']])
    def test_failed_build_visible_latest_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);common.save_json(root/'latest-success.json',snapshot(root));before=(root/'latest-success.json').read_bytes()
            common.save_json(root/'last-run.json',{'status':'failed','at_ist':NOW.isoformat(),'error':'simulated failure'})
            r=monitor.collect_health({'output_root':d},NOW)
            self.assertIn('last_build_failed',[x['code'] for x in r['alerts']])
            self.assertEqual((root/'latest-success.json').read_bytes(),before)
    def test_failed_wrapper_visible(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);common.save_json(root/'latest-success.json',snapshot(root))
            r=monitor.collect_health({'output_root':d},NOW,{'exit_code':1})
            self.assertEqual(r['state'],'error')
    def test_missing_snapshot_and_zip_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            self.assertEqual(monitor.collect_health({'output_root':d},NOW)['state'],'error')
            v=snapshot(root);common.save_json(root/'latest-success.json',v);Path(v['zip']['path']).write_bytes(b'bad')
            self.assertEqual(monitor.collect_health({'output_root':d},NOW)['state'],'error')
    def test_snapshot_path_escape_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);v=snapshot(root);v['site']=str(root.parent/'elsewhere');common.save_json(root/'latest-success.json',v)
            with self.assertRaises(ValueError):monitor.accepted_snapshot(root)
    def test_retention_preview_keeps_latest_monthly_yearly(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            latest='2026-01-01-120000-aaaaaa'
            snapshot(root,latest,dt.datetime(2026,1,1,12,tzinfo=common.IST))
            for day in range(1,13):snapshot(root,f'2026-12-{day:02}-120000-{day:06x}',dt.datetime(2026,12,day,12,tzinfo=common.IST))
            old='2025-02-01-120000-bbbbbb';snapshot(root,old,dt.datetime(2025,2,1,12,tzinfo=common.IST))
            before={str(p):p.read_bytes() for p in root.rglob('*') if p.is_file()}
            r=monitor.retention_preview(root,{},latest,NOW)
            rows={x['build_id']:x for x in r['builds']}
            self.assertEqual(rows[latest]['action'],'keep')
            self.assertEqual(rows[old]['action'],'keep')
            self.assertGreater(r['review_only_bytes'],0)
            self.assertFalse(r['deletion_enabled'])
            self.assertEqual(before,{str(p):p.read_bytes() for p in root.rglob('*') if p.is_file()})
    def test_retention_delete_mode_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):monitor.retention_preview(d,{'retention':{'mode':'delete'}},None,NOW)
    def test_space_preflight_low_and_growth(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);v=snapshot(root);common.save_json(root/'latest-success.json',v)
            with patch.object(monitor.shutil,'disk_usage',return_value=type('Disk',(),{'free':1})()):
                with self.assertRaisesRegex(ValueError,'No archives were deleted'):monitor.storage_preflight(root,{'posts':{'total':599}})
            with patch.object(monitor.shutil,'disk_usage',return_value=type('Disk',(),{'free':100*monitor.GIB})()):
                r=monitor.storage_preflight(root,{'posts':{'total':599},'pages':{'total':9}})
                self.assertGreater(r['content_growth_factor'],5)
                self.assertTrue(r['passed'])
    def test_early_space_warning_is_not_healthy(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);common.save_json(root/'latest-success.json',snapshot(root))
            with patch.object(monitor.shutil,'disk_usage',return_value=type('Disk',(),{'free':int(2.5*monitor.GIB)})()):
                r=monitor.collect_health({'output_root':d},NOW)
            self.assertEqual(r['state'],'warning')
            self.assertIn('limited_storage_headroom',[x['code'] for x in r['alerts']])
    def test_slow_build_warning(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);v=snapshot(root);v['growth']={'elapsed_seconds':7500};common.save_json(root/'latest-success.json',v)
            self.assertIn('slow_build',[x['code'] for x in monitor.collect_health({'output_root':d},NOW)['alerts']])
    def test_dashboard_escapes_error_and_live_stale_logic(self):
        from bs4 import BeautifulSoup
        r=dict(state='error',checked_ist=NOW.isoformat(),alerts=[dict(code='bad',severity='error',message='</script><img src=x onerror=bad()>')],monitoring=monitor.limits({}),latest_snapshot=None,retention=None)
        doc=monitor.dashboard_html(r)
        soup=BeautifulSoup(doc,'html.parser')
        self.assertFalse(soup.find('img'))
        self.assertEqual(json.loads(soup.find(id='health-data').string)['alerts'],r['alerts'])
        self.assertIn('Date.now()',doc)
    def test_shared_reports_do_not_modify_zip_or_latest_json(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);v=snapshot(root);common.save_json(root/'latest-success.json',v)
            before=Path(v['zip']['path']).read_bytes();record=(root/'latest-success.json').read_bytes()
            monitor.publish_health({'output_root':d},root/'local')
            self.assertTrue((root/'HEALTH.html').exists())
            self.assertTrue((root/'retention-preview.json').exists())
            self.assertEqual(Path(v['zip']['path']).read_bytes(),before)
            self.assertEqual((root/'latest-success.json').read_bytes(),record)
    def test_share_outage_still_writes_local_health(self):
        with tempfile.TemporaryDirectory() as d:
            local=Path(d)/'local'
            r=monitor.publish_health({'output_root':str(Path(d)/'missing')},local)
            self.assertEqual(r['state'],'error')
            self.assertTrue((local/'archive-health.html').is_file())
    def test_config_error_wrapper_writes_local_warning(self):
        import run_task
        with tempfile.TemporaryDirectory() as d:
            fake=Path(d)/'run_task.py'
            with patch.object(run_task,'__file__',str(fake)):
                self.assertEqual(run_task.main(),1)
            self.assertTrue((Path(d)/'archive-health.html').exists())

if __name__=='__main__':unittest.main(verbosity=2)