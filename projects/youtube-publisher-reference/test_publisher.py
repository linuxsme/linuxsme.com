import copy,hashlib,json,sqlite3,tempfile,unittest
from pathlib import Path
import youtube_publisher as y
CHANNEL='UC'+'A'*22
OTHER='UC'+'B'*22
VID='AbCdEfGhI12'
class API:
    def __init__(self,channels=None):self.channels={CHANNEL} if channels is None else channels;self.uploads=0;self.reads=0;self.upload_error=False;self.read_error=False;self.video_id=VID;self.result={'channel_id':CHANNEL,'privacy':'public','upload_status':'processed','processing_status':'succeeded','description':'Publisher reference: post-42'}
    def owned_channels(self):return self.channels
    def upload(self,job):
        self.uploads+=1
        if self.upload_error:raise RuntimeError('simulated transport failure')
        return self.video_id
    def observe(self,video_id):
        self.reads+=1
        if self.read_error:raise RuntimeError('simulated read failure')
        return self.result
class Case(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.media=self.root/'media';self.media.mkdir();self.file=self.media/'sample.mp4';self.file.write_bytes(b'synthetic fixture, NOT a playable MP4')
        digest=hashlib.sha256(self.file.read_bytes()).hexdigest()
        self.raw={'schema_version':1,'job_key':'post-42','source_url':'https://example.com/tutorial/','video_path':str(self.file),'video_sha256':digest,'title':'A reviewed Python upload tutorial','description':'Full guide: https://example.com/tutorial/\nA narrated tutorial with limits.','tags':['Python','YouTube upload'],'visibility':'public','metadata_reviewed':True,'superseded':False,'made_for_kids':False,'contains_synthetic_media':True,'acceptance':{'video_sha256':digest,'duration_seconds':100,'full_decode_passed':True,'source_preservation_passed':True,'narration_coverage_passed':True},'chapters':[]}
        self.store=y.Store(self.root/'state.sqlite3')
    def tearDown(self):self.store.close();self.tmp.cleanup()
    def job(self):return y.validate_job(self.raw,self.media)
    def invalid(self,key,value):
        self.raw[key]=value
        with self.assertRaises((y.Invalid,OSError)):self.job()
    def test_valid_manifest(self):self.assertEqual(self.job()['job_key'],'post-42')
    def test_schema(self):self.invalid('schema_version',2)
    def test_job_key(self):self.invalid('job_key','../bad')
    def test_metadata_unreviewed(self):self.invalid('metadata_reviewed',False)
    def test_metadata_string_true(self):self.invalid('metadata_reviewed','true')
    def test_superseded(self):self.invalid('superseded',True)
    def test_http_source(self):self.invalid('source_url','http://example.com/')
    def test_credential_url(self):self.invalid('source_url','https://u:pw@example.com/')
    def test_title_empty(self):self.invalid('title','')
    def test_title_long(self):self.invalid('title','x'*101)
    def test_title_angle(self):self.invalid('title','<bad>')
    def test_description_long(self):self.invalid('description','x'*5001)
    def test_missing_direct_link(self):self.invalid('description','No article URL')
    def test_late_direct_link(self):self.invalid('description','x'*501+'https://example.com/tutorial/')
    def test_unlisted_not_authorized(self):self.invalid('visibility','unlisted')
    def test_audience_explicit(self):self.invalid('made_for_kids',None)
    def test_synthetic_setting_explicit(self):self.invalid('contains_synthetic_media','false')
    def test_hash_mismatch(self):self.invalid('video_sha256','0'*64)
    def test_bad_hash(self):self.invalid('video_sha256','not-a-hash')
    def test_outside_root(self):
        outside=self.root/'outside.mp4';outside.write_bytes(self.file.read_bytes());self.invalid('video_path',str(outside))
    def test_not_mp4(self):
        other=self.media/'sample.txt';other.write_bytes(self.file.read_bytes());self.invalid('video_path',str(other))
    def test_missing_video(self):self.invalid('video_path',str(self.media/'missing.mp4'))
    def test_acceptance_missing(self):self.invalid('acceptance',{})
    def test_no_full_decode(self):
        self.raw['acceptance']['full_decode_passed']=False
        with self.assertRaises(y.Invalid):self.job()
    def test_no_preservation(self):
        self.raw['acceptance']['source_preservation_passed']=False
        with self.assertRaises(y.Invalid):self.job()
    def test_no_narration(self):
        self.raw['acceptance']['narration_coverage_passed']=False
        with self.assertRaises(y.Invalid):self.job()
    def test_acceptance_hash(self):
        self.raw['acceptance']['video_sha256']='1'*64
        with self.assertRaises(y.Invalid):self.job()
    def test_bad_duration(self):
        self.raw['acceptance']['duration_seconds']=-1
        with self.assertRaises(y.Invalid):self.job()
    def test_nan_duration(self):
        self.raw['acceptance']['duration_seconds']=float('nan')
        with self.assertRaises(y.Invalid):self.job()
    def test_excess_tags(self):self.invalid('tags',['x'*501])
    def test_valid_chapters(self):self.assertTrue(y.chapter_text([{'seconds':0,'title':'Start'},{'seconds':10,'title':'Setup'},{'seconds':30,'title':'Verify'}],100).startswith('00:00'))
    def test_two_chapters(self):
        with self.assertRaises(y.Invalid):y.chapter_text([{'seconds':0,'title':'Start'},{'seconds':20,'title':'Finish'}],100)
    def test_chapters_not_zero(self):
        with self.assertRaises(y.Invalid):y.chapter_text([{'seconds':1,'title':'A'},{'seconds':20,'title':'B'},{'seconds':30,'title':'C'}],100)
    def test_short_chapter(self):
        with self.assertRaises(y.Invalid):y.chapter_text([{'seconds':0,'title':'A'},{'seconds':9,'title':'B'},{'seconds':30,'title':'C'}],100)
    def test_short_final_chapter(self):
        with self.assertRaises(y.Invalid):y.chapter_text([{'seconds':0,'title':'A'},{'seconds':20,'title':'B'},{'seconds':95,'title':'C'}],100)
    def test_chapter_bool(self):
        with self.assertRaises(y.Invalid):y.chapter_text([{'seconds':False,'title':'A'},{'seconds':20,'title':'B'},{'seconds':30,'title':'C'}],100)
    def test_wrong_channel_blocks_upload(self):
        api=API({OTHER})
        with self.assertRaises(y.Invalid):y.run_job(self.store,self.job(),api,CHANNEL)
        self.assertEqual(api.uploads,0)
    def test_ambiguous_channels_block(self):
        api=API({OTHER,CHANNEL})
        with self.assertRaises(y.Invalid):y.run_job(self.store,self.job(),api,CHANNEL)
        self.assertEqual(api.uploads,0)
    def test_public_processed(self):
        api=API();row=y.run_job(self.store,self.job(),api,CHANNEL);self.assertEqual(row['state'],'PUBLIC');self.assertEqual(api.uploads,1)
    def test_no_second_insert(self):
        api=API();y.run_job(self.store,self.job(),api,CHANNEL);y.run_job(self.store,self.job(),api,CHANNEL);self.assertEqual(api.uploads,1)
    def test_processing_pending_verifies_only(self):
        api=API();api.result['processing_status']='processing';self.assertEqual(y.run_job(self.store,self.job(),api,CHANNEL)['state'],'UPLOADED');api.result['processing_status']='succeeded';self.assertEqual(y.run_job(self.store,self.job(),api,CHANNEL)['state'],'PUBLIC');self.assertEqual(api.uploads,1)
    def test_private_readback_is_not_public(self):
        api=API();api.result['privacy']='private';self.assertEqual(y.run_job(self.store,self.job(),api,CHANNEL)['state'],'UPLOADED')
    def test_failed_processing_is_not_reinserted(self):
        api=API();api.result['processing_status']='failed';self.assertEqual(y.run_job(self.store,self.job(),api,CHANNEL)['state'],'FAILED');y.run_job(self.store,self.job(),api,CHANNEL);self.assertEqual(api.uploads,1)
    def test_unknown_transport_no_retry(self):
        api=API();api.upload_error=True
        with self.assertRaises(RuntimeError):y.run_job(self.store,self.job(),api,CHANNEL)
        self.assertEqual(self.store.get('post-42')['state'],'UNKNOWN');api.upload_error=False;y.run_job(self.store,self.job(),api,CHANNEL);self.assertEqual(api.uploads,1)
    def test_stale_starting_no_insert(self):
        job=self.job();self.store.add(job,CHANNEL);self.store.claim(job['job_key']);api=API();self.assertEqual(y.run_job(self.store,job,api,CHANNEL)['state'],'STARTING');self.assertEqual(api.uploads,0)
    def test_readback_failure_keeps_video_id(self):
        api=API();api.read_error=True;row=y.run_job(self.store,self.job(),api,CHANNEL);self.assertEqual(row['state'],'UPLOADED');self.assertEqual(row['video_id'],VID);api.read_error=False;y.run_job(self.store,self.job(),api,CHANNEL);self.assertEqual(api.uploads,1)
    def test_wrong_video_channel_held(self):
        api=API();api.result['channel_id']=OTHER;self.assertEqual(y.run_job(self.store,self.job(),api,CHANNEL)['state'],'HELD')
    def test_invalid_response_id_unknown(self):
        api=API();api.video_id='bad'
        with self.assertRaises(y.Invalid):y.run_job(self.store,self.job(),api,CHANNEL)
        self.assertEqual(self.store.get('post-42')['state'],'UNKNOWN')
    def test_same_key_replacement_rejected(self):
        self.store.add(self.job(),CHANNEL);changed=self.job();changed['video_sha256']='a'*64
        with self.assertRaises(y.Invalid):self.store.add(changed,CHANNEL)
    def test_same_hash_other_key_rejected(self):
        self.store.add(self.job(),CHANNEL);changed=self.job();changed['job_key']='post-43'
        with self.assertRaises(y.Invalid):self.store.add(changed,CHANNEL)
    def test_two_connections_one_claim(self):
        job=self.job();self.store.add(job,CHANNEL);other=y.Store(self.root/'state.sqlite3')
        try:self.assertTrue(self.store.claim('post-42'));self.assertFalse(other.claim('post-42'))
        finally:other.close()
    def test_reconcile_requires_confirmation(self):
        job=self.job();self.store.add(job,CHANNEL);self.store.claim('post-42')
        with self.assertRaises(y.Invalid):y.reconcile(self.store,'post-42',VID,API(),CHANNEL,False)
    def test_reconcile_marker_required(self):
        self.store.add(self.job(),CHANNEL);self.store.claim('post-42');api=API();api.result['description']='other'
        with self.assertRaises(y.Invalid):y.reconcile(self.store,'post-42',VID,api,CHANNEL,True)
    def test_reconcile_does_not_insert(self):
        self.store.add(self.job(),CHANNEL);self.store.claim('post-42');api=API();self.assertEqual(y.reconcile(self.store,'post-42',VID,api,CHANNEL,True)['state'],'UPLOADED');self.assertEqual(api.uploads,0)
    def test_json_size_cap(self):
        path=self.root/'large.json';path.write_text('{} '+'x'*100)
        with self.assertRaises(y.Invalid):y.read_json(path,10)
    def test_json_bad(self):
        path=self.root/'bad.json';path.write_text('{')
        with self.assertRaises(y.Invalid):y.read_json(path)
    def test_json_array(self):
        path=self.root/'array.json';path.write_text('[]')
        with self.assertRaises(y.Invalid):y.read_json(path)
if __name__=='__main__':unittest.main(verbosity=2)
